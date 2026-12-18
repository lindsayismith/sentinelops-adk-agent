# GCP Agent Assessment — Project Guidelines

This repository hosts a **strictly synthetic/toy public GCP ADK agent** built to satisfy both our best-practice whitepaper canon and the **95-point AI in 5 Days Assessment Agent rubric** ([specs/assignment-rubric.md](specs/assignment-rubric.md)).

## Assignment Goal & Target Rubric (95 Points)

Every architectural decision, implementation PR, and review in this repository must actively work toward **95/95** across all 5 scored categories (19 criteria × 5 pts) defined in [specs/assignment-rubric.md](specs/assignment-rubric.md):

1. **Tool & Interface Design (20 pts):** Comprehensive tool docstrings, specific descriptive naming, strict input/output JSON schemas, and guided error returns with recovery instructions.
2. **Context & Memory (20 pts):** Clear constitution system instructions, history compaction (e.g., ADK compaction / Memory Bank / context caching), persistent session/retrieval state, and non-blocking async memory generation/consolidation.
3. **Orchestration & Logic (20 pts):** Proven ADK multi-agent patterns (e.g., Coordinator, Sequential, Critic — *explicitly required by the rubric instead of a monolithic single agent*), strategic model routing (e.g., Pro for planning, Flash for fast subtasks), ADK/GCP guardrails & policy plugins (including self-eval), and explicit code-level Human-in-the-Loop confirmation hooks for high-stakes actions.
4. **Observability & Tracing (20 pts):** Structured JSON logging (no bare `print()`), explicit pre-action *intent* vs. post-action *outcome* logging, OpenTelemetry distributed tracing end-to-end, and active pre-persistence PII redaction in logging and memory pipelines.
5. **Infrastructure & CI/CD (15 pts):** Automated golden-dataset evaluation suite (`adk eval` / `pytest` + CI), Terraform IaC + documented Agent CLI / Agent Starter Pack usage, and Secret Manager / ADC secret injection.

**Public Submission Constraint:** The final GitHub repository must be **public** and a **cloneable root project** (not a subfolder), containing **strictly synthetic/toy code and data** — zero Google-internal code, data, internal URLs, internal emails, customer info, or API keys.

## Source of Truth & Progressive-Disclosure Map

To avoid context bloat and context rot, best practices are layered across three tiers rather than loaded into every conversation:

- **Always-On Static Context (`AGENTS.md`):** Only non-negotiable baseline invariants and the routing index below. Keep well below the 24 KB rule limit.
- **On-Demand Domain Skills (`.agents/skills/`):** Concise checklists and procedures loaded automatically only when a task matches their domain. Only lightweight `name` + `description` metadata sits in every context.
- **Canonical Reference Docs (`docs/best-practices/`):** Full Markdown conversions of the source whitepapers. Never loaded automatically; read specific sections/line ranges only when deep rationale, tables, code snippets, or case studies are needed.
- **Task-Specific Specs & Scoped Rules:** Feature specifications and BDD scenarios live in version-controlled `specs/`; component-specific rules live in subdirectory `AGENTS.md` files (e.g., `agent/AGENTS.md`, `infra/AGENTS.md`, `evals/AGENTS.md`) as those directories are created.

## Non-Negotiable Baseline Invariants

1. **Target the 95-Point Assessment Rubric & Best Practices:** Consult [specs/assignment-rubric.md](specs/assignment-rubric.md) and load the relevant skill(s) in `.agents/skills/` before designing, implementing, reviewing, or deploying changes. Verify that every change contributes clear, inspectable code evidence toward the 19 rubric criteria, and call out any conflict between a requested change and either the rubric or best practices before proceeding.
2. **Public Repo & Synthetic-Only Content:** Because the assessment submission is public, never introduce Google-internal code, internal URLs, internal emails, customer/production data, or real credentials anywhere in the repository.
3. **Spec Before Code (No YOLO Mode):** Draft and confirm version-controlled specifications (architecture, schemas, BDD scenarios, pinned dependency/model versions) before generating multi-file production code, and ship changes in small, reviewable batches.
4. **No Committed Secrets or Unredacted PII:** Never hardcode or commit API keys, service account JSON keys, OAuth tokens, `.env` files, or project-specific credentials. Use Application Default Credentials (ADC), Secret Manager, or environment variables; redact/sanitize PII (`[[VARIABLE]]` placeholders, pre-persistence redaction) before logging, storing in sessions/memory, or committing test fixtures.
5. **Safe GCP Operations:** Default to read-only inspection and dry-runs (`terraform plan`, `--dry-run`, etc.). Never run mutating GCP commands (deployments, IAM policy changes, resource creation/deletion, billing changes) without explicit user approval.
6. **Tests + Evals Are the Contract:** For any production agent or skill behavior, verify deterministic logic with unit tests and non-deterministic behavior (triggers, full tool trajectories, output quality, `pass^k`) with automated evaluations before treating a change as ready. Never edit tests and implementation simultaneously to force green builds.
7. **Deterministic Guardrails & Sandboxing Over Prompt-Only Rules:** Enforce security boundaries, action caps, HITL confirmation stops, and invariant checks in code, tool logic, Policy Servers, ADK callbacks/plugins, or hooks — never rely solely on system prompt text for safety or authorization. Run untrusted or dynamically generated code in ephemeral sandboxes with least-privilege, short-lived credentials (zero ambient authority).
8. **Keep Context Lean:** Do not paste bulk documentation or narrow task workflows into `AGENTS.md`. Route task designs into `specs/`, specialized procedures into `.agents/skills/<skill-name>/`, and bulk material into `docs/best-practices/` or skill `references/`.

## Tech Stack & Verification

- **Agent Framework / Runtime:** Google ADK for Python (`google-adk==2.16.1`, Python `3.11–3.13`), `DatabaseSessionService` (SQLite locally / Cloud SQL PostgreSQL in GCP), `EventsCompactionConfig`, `ResumabilityConfig`
- **Model Routing:** Strategic 3-tier `ModelRouter` (`gemini-4-carbon` Planner/Critic, `gemini-3.8-flash` Coordinator/Tools/Executor, `gemini-3.5-flash-lite` Compaction/Memory/Semantic Policy)
- **Infrastructure as Code:** Terraform (`>=1.9.0`, `hashicorp/google ~> 6.0`) in [`terraform/`](terraform/) + Docker + Google Agents CLI (`google-agents-cli`) / Agent Starter Pack workflow
- **Lint / Format:** `ruff check sentinelops tests evals` (enforces `T201` zero bare `print()` in library code)
- **Unit / Integration Tests:** `pytest tests/` (`pytest>=8.3`, `pytest-asyncio`)
- **Agent Evaluations:** `pytest evals/ -m "not live_eval"` (ADK Golden EvalSet schema + `pass^3` trajectory replay) and `adk eval sentinelops evals/golden_evalset.evalset.json --config_file_path evals/eval_config.json`

## Best-Practice Index

Load the matching skill first; consult the linked canonical doc(s) only when deep detail is required.

| Domain | Skill (On-Demand) | Canonical Source Doc(s) |
| :--- | :--- | :--- |
| Agent Architecture, Models, Tools, MCP/A2A Protocols & Registries | [designing-agent-architecture](.agents/skills/designing-agent-architecture/SKILL.md) | [introduction-to-agents.md](docs/best-practices/introduction-to-agents.md), [agent-skills.md](docs/best-practices/agent-skills.md), [prototype-to-production.md](docs/best-practices/prototype-to-production.md), [spec-driven-production-grade-development.md](docs/best-practices/spec-driven-production-grade-development.md), [agent-quality.md](docs/best-practices/agent-quality.md) |
| Runtime Context Engineering, Sessions, Compaction & Long-Term Memory | [managing-sessions-and-memory](.agents/skills/managing-sessions-and-memory/SKILL.md) | [context-engineering-sessions-memory.md](docs/best-practices/context-engineering-sessions-memory.md) |
| Agent Security, 7-Pillar Defense, SPIFFE IAM, Sandboxes, Policy Server, Read/Draft/Act & SecOps | [securing-agents](.agents/skills/securing-agents/SKILL.md) | [introduction-to-agents.md](docs/best-practices/introduction-to-agents.md), [vibe-coding-agent-security-and-evaluation.md](docs/best-practices/vibe-coding-agent-security-and-evaluation.md), [spec-driven-production-grade-development.md](docs/best-practices/spec-driven-production-grade-development.md), [prototype-to-production.md](docs/best-practices/prototype-to-production.md), [agent-quality.md](docs/best-practices/agent-quality.md), [agent-skills.md](docs/best-practices/agent-skills.md) |
| Agent Quality & Evals (EDD, 4 Pillars, Outside-In/Inside-Out, Judges, `pass^k`, Vibe-Coding Eval) | [evaluating-agent-quality](.agents/skills/evaluating-agent-quality/SKILL.md) | [agent-quality.md](docs/best-practices/agent-quality.md), [vibe-coding-agent-security-and-evaluation.md](docs/best-practices/vibe-coding-agent-security-and-evaluation.md), [agent-skills.md](docs/best-practices/agent-skills.md), [context-engineering-sessions-memory.md](docs/best-practices/context-engineering-sessions-memory.md) |
| Production AgentOps, CI/CD Gates, Safe Rollouts, 3-Pillar Observability, Scaling & SLAs | [operating-agents-in-production](.agents/skills/operating-agents-in-production/SKILL.md) | [prototype-to-production.md](docs/best-practices/prototype-to-production.md), [agent-quality.md](docs/best-practices/agent-quality.md), [introduction-to-agents.md](docs/best-practices/introduction-to-agents.md), [vibe-coding-agent-security-and-evaluation.md](docs/best-practices/vibe-coding-agent-security-and-evaluation.md), [the-new-sdlc-with-vibe-coding.md](docs/best-practices/the-new-sdlc-with-vibe-coding.md) |
| Authoring, Composing & Reviewing Agent Skills (`SKILL.md`) | [authoring-agent-skills](.agents/skills/authoring-agent-skills/SKILL.md) | [agent-skills.md](docs/best-practices/agent-skills.md), [spec-driven-production-grade-development.md](docs/best-practices/spec-driven-production-grade-development.md) |
| Agentic SDLC, Spec-Driven/BDD Dev, Harnesses, High-Velocity Code Review & Token Economics | [engineering-agentic-sdlc](.agents/skills/engineering-agentic-sdlc/SKILL.md) | [the-new-sdlc-with-vibe-coding.md](docs/best-practices/the-new-sdlc-with-vibe-coding.md), [spec-driven-production-grade-development.md](docs/best-practices/spec-driven-production-grade-development.md), [vibe-coding-agent-security-and-evaluation.md](docs/best-practices/vibe-coding-agent-security-and-evaluation.md) |
