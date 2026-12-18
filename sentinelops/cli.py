"""Interactive terminal CLI for SentinelOps with native ADK HITL confirmation prompts."""

from __future__ import annotations

import asyncio
import sys
import uuid
from typing import Any

from google.adk.flows.llm_flows.functions import REQUEST_CONFIRMATION_FUNCTION_CALL_NAME
from google.genai import types

from sentinelops.agent import create_persistent_runner
from sentinelops.config.settings import get_settings
from sentinelops.observability.tracing import start_agent_span
from sentinelops.tools.context import get_tool_runtime


def build_confirmation_content(
    *,
    confirmation_call_id: str,
    confirmed: bool,
    approver: str = "terminal-operator",
    ticket_id: str = "",
) -> types.Content:
    """Build the standard ADK ``adk_request_confirmation`` FunctionResponse payload."""
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=confirmation_call_id,
                    name=REQUEST_CONFIRMATION_FUNCTION_CALL_NAME,
                    response={
                        "confirmed": confirmed,
                        "payload": {
                            "approver": approver,
                            "ticket_id": ticket_id,
                        },
                    },
                )
            )
        ],
    )


def extract_confirmation_requests(event: Any) -> list[dict[str, Any]]:
    """Inspect an ADK event for pending ``adk_request_confirmation`` calls."""
    content = getattr(event, "content", None)
    parts = getattr(content, "parts", None) or []
    found: list[dict[str, Any]] = []
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc is not None and getattr(fc, "name", None) == REQUEST_CONFIRMATION_FUNCTION_CALL_NAME:
            args = dict(getattr(fc, "args", None) or {})
            found.append(
                {
                    "id": getattr(fc, "id", ""),
                    "original_call": args.get("originalFunctionCall", {}),
                    "tool_confirmation": args.get("toolConfirmation", {}),
                    "invocation_id": getattr(event, "invocation_id", None),
                }
            )
    return found


async def _run_interactive_loop() -> None:
    settings = get_settings()
    runner, _session_service, _adk_app = create_persistent_runner(settings)
    user_id = "oncall-operator"
    session_id = f"cli-{uuid.uuid4().hex[:8]}"

    print("SentinelOps CLI (type 'exit' or 'quit' to stop)")
    print(f"Session: {session_id} | DB: {settings.resolved_session_db_url}\n")

    try:
        while True:
            try:
                user_input = input("oncall> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting SentinelOps CLI.")
                break

            if not user_input:
                continue
            if user_input.lower() in {"exit", "quit"}:
                break

            next_message: types.Content | None = types.Content(
                role="user",
                parts=[types.Part(text=user_input)],
            )
            resume_invocation_id: str | None = None

            with start_agent_span(
                "agent.session",
                attributes={"session.id": session_id, "user.id": user_id},
            ):
                while next_message is not None:
                    pending_confirmations: list[dict[str, Any]] = []
                    run_kwargs: dict[str, Any] = {
                        "user_id": user_id,
                        "session_id": session_id,
                        "new_message": next_message,
                    }
                    if resume_invocation_id:
                        run_kwargs["invocation_id"] = resume_invocation_id

                    async for event in runner.run_async(**run_kwargs):
                        pending_confirmations.extend(extract_confirmation_requests(event))
                        content = getattr(event, "content", None)
                        if content and getattr(content, "parts", None):
                            for part in content.parts:
                                if getattr(part, "text", None):
                                    author = getattr(event, "author", "sentinelops")
                                    print(f"\n[{author}] {part.text}")

                    if not pending_confirmations:
                        next_message = None
                        break

                    req = pending_confirmations[0]
                    hint = req["tool_confirmation"].get("hint") or "Approve high-stakes action?"
                    orig = req["original_call"]
                    print("\n" + "=" * 64)
                    print("[HITL CONFIRMATION REQUIRED]")
                    print(f"Tool:   {orig.get('name')}({orig.get('args')})")
                    print(f"Impact: {hint}")
                    print("=" * 64)
                    answer = input("Approve execution? [y/N]: ").strip().lower()
                    approved = answer in {"y", "yes"}
                    approver = input("Approver name [oncall-operator]: ").strip() or user_id
                    next_message = build_confirmation_content(
                        confirmation_call_id=req["id"],
                        confirmed=approved,
                        approver=approver,
                    )
                    resume_invocation_id = req.get("invocation_id")
    finally:
        await get_tool_runtime(settings).memory_manager.flush()


def main() -> None:
    """Entry point for the ``sentinelops`` console script."""
    try:
        asyncio.run(_run_interactive_loop())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
