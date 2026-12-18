---
name: designing-agent-architecture
description: >-
  Guides structural architecture decisions for AI agents: scoping autonomy
  levels (0-4), choosing single-agent-with-skills vs. multi-agent and graph
  delegation, routing models, building MCP tool servers/clients, implementing
  A2A interoperability vs. MCP, and deciding when to build Tool/Agent
  Registries. Use when designing a new agent, choosing orchestration topologies,
  or defining MCP/A2A/registry contracts. Do NOT use for session compaction or
  long-term memory ETL (use managing-sessions-and-memory), IAM/sandboxes/Policy
  Server (use securing-agents), eval rubrics (use evaluating-agent-quality),
  CI/CD or OTel ops (use operating-agents-in-production), authoring SKILL.md
  files (use authoring-agent-skills), or coding-agent SDLC workflows (use
  engineering-agentic-sdlc).
---

# Designing Agent Architecture

Use this skill when making structural design choices for an AI agent before writing implementation code. Every choice below trades off autonomy, reliability, latency, and token cost.

## When to use

- Scoping a new agent's autonomy level (0–4) and delegation boundaries.
- Deciding between a single general-purpose agent with Skills, local sub-agents, graph-based delegation, or remote multi-agent A2A topologies.
- Selecting models and designing multi-model routing (frontier vs. fast/cheap).
- Designing tool contracts, MCP servers/clients, and A2A Agent Cards.
- Deciding whether to introduce a Tool Registry or Agent Registry at scale.

## When NOT to use

- Designing session state, long-context compaction, RAG vs. Memory Managers, or memory extraction/retrieval — use `managing-sessions-and-memory`.
- Hardening authentication, sandboxes, Policy Servers, ADK safety plugins, or Model Armor — use `securing-agents`.
- Designing eval datasets, LLM/Agent-as-Judge rubrics, or trajectory scoring — use `evaluating-agent-quality`.
- Planning CI/CD pipelines, safe rollouts, observability dashboards, or scaling/resilience — use `operating-agents-in-production`.
- Authoring or reviewing `SKILL.md` packages — use `authoring-agent-skills`.
- Configuring developer coding-agent workflows, BDD specs, or `AGENTS.md` harnesses — use `engineering-agentic-sdlc`.

## 1. Scope the Autonomy Level First

Classify the target system before selecting frameworks or patterns so complexity matches the problem:

| Level | Archetype | Core Capability | When Appropriate |
| :--- | :--- | :--- | :--- |
| **Level 0** | Core Reasoning System | Pre-trained LM only; no tools or live state | Static synthesis/explanation with zero real-time needs |
| **Level 1** | Connected Problem-Solver | LM + external tools (Search, RAG, APIs, NL2SQL) | Single-step grounding or live lookup |
| **Level 2** | Strategic Problem-Solver | Multi-step planning + active context engineering across steps | Multi-part goals where each step refines the next query/action |
| **Level 3** | Collaborative Multi-Agent | Team of specialist agents delegating tasks to each other | Complex workflows with distinct capability/security boundaries |
| **Level 4** | Self-Evolving System | Identifies capability gaps and dynamically creates tools/agents | Frontier/offline evolution with strict evaluation gates |

**Core operational loop (5 steps):** *Get the Mission -> Scan the Scene -> Think It Through -> Take Action -> Observe and Iterate*.

## 2. Single Agent with Skills vs. Multi-Agent

**Default to a single agent with modular Skills** rather than multi-agent by default. Many workflows that previously required a router plus specialist sub-agents are simpler, cheaper, and easier to evaluate as one runtime loading on-demand Skills.

**Choose multi-agent only when you have at least one genuine boundary:**
- True parallel execution across independent subtasks.
- Distinct security postures, permissions, or isolated external systems per role.
- Different abstraction layers (hierarchical supervisor/worker decomposition).
- Adversarial check-and-balance separation (generator vs. critic).
- Heterogeneous models, frameworks, or cross-team service contracts.

### Proven Orchestration Patterns

| Pattern | Mechanism | Best For |
| :--- | :--- | :--- |
| **Sequential** | Output of one step/agent feeds directly into the next | Linear, predictable assembly-line pipelines |
| **Coordinator** | Manager analyzes request, routes to specialists, aggregates results | Dynamic, non-linear multi-domain requests |
| **Graph-Based Sub-Agent Delegation** | Explicit ADK graph edges constrain transitions rather than loose prompt-chaining | Enforcing deterministic compliance/governance steps while confining generative planning to safe boundaries |
| **Iterative Refinement** | Generator creates artifact; Critic scores against rubric in a loop | Quality-critical synthesis and code/doc generation |
| **Human-in-the-Loop (HITL)** | Deliberate pause via confirmation/input tool before execution | Irreversible, high-stakes, or ambiguous actions |
| **DAG + File Message Bus** | Directed acyclic graph passing structured schema URIs/pointers rather than raw prompt history | High-reliability multi-agent workflows avoiding context bloat and cycles |
| **Capability Profiles** | Swappable, versioned bundles of skills, tools, instructions, and model params with full teardown/rebuild between roles | Role-based agents preventing cross-role context contamination |

**State rule:** Never use the LLM context window as a database or message bus between nodes. Pass structured references/URIs via session state or a file/message bus, and separate short-term sessions from long-term memory (see `managing-sessions-and-memory`).

## 3. Model Selection & Routing

- **Evaluate on your domain, not generic leaderboards:** Test candidate models on your actual codebase/documents for **reasoning** and **tool use** reliability, then cross-reference latency and cost.
- **Route by task complexity ("team of specialists"):** Use frontier reasoning models (e.g., Gemini Pro) for initial planning, architecture, and complex multi-step synthesis; route high-volume classification, extraction, summarization, and guard checks to fast, low-cost models (e.g., Gemini Flash / Flash-Lite or open models like Gemma).
- **Multimodal trade-off:** Prefer natively multimodal models (e.g., Gemini Live API) for streamlined audio/video/image loops; decompose into specialized perception APIs (Vision, Speech-to-Text -> text LM) only when you need independent component control.
- **Build for model churn:** Keep orchestration framework-open (e.g., Google ADK) and backed by automated evals so model upgrades are routine CI validations, not rewrites.

## 4. Tool & MCP Integration Architecture

- **Information retrieval (grounding):** Use RAG over vector stores/knowledge graphs for shared, static factual knowledge; NL2SQL for structured analytical queries. Use a Memory Manager (not RAG) for dynamic per-user personalization (see `managing-sessions-and-memory`).
- **Standardize tool plumbing on MCP:** Build one Model Context Protocol (MCP) server per database, API, or internal service so every MCP-compatible agent framework reuses the same integration without rewriting adapters.
- **Tool & MCP Interface engineering rules:**
  - Use **specific, intent-revealing tool names** (e.g., `create_critical_bug` instead of `update_jira`) and **comprehensive human-readable docstrings** explaining the tool's purpose and every parameter.
  - Enforce **strict input AND output JSON/Pydantic schemas** (`inputSchema` via `@server.list_tools()` / typed function signatures) to validate arguments and constrain LLM outputs.
  - Implement **guided error handling**: return structured error payloads containing descriptive recovery instructions back to the LLM instead of crashing with unhandled exceptions.
  - Enforce deterministic safety checks directly inside tool handlers / `@server.call_tool()` (e.g., reject non-`SELECT` statements in read-only SQL tools; always use parameterized `?` queries for writes to block SQL injection).
  - Design tools to be **idempotent ("safe-to-retry")** whenever possible so exponential-backoff retries cannot cause duplicate side effects (e.g., double billing).
- **Skills + MCP compose:** Use **MCP** for reach (external system connectivity) and **Skills** for procedural know-how (when and how to invoke those tools).
- **Hybrid control ("Shift Intelligence Left"):** Enforce deterministic business rules in code/workflows rather than probabilistic prompt compliance; isolate dynamic code execution in an ephemeral sandbox (see `securing-agents`).

## 5. Interoperability: A2A vs. MCP, UI & Commerce

### A2A vs. MCP Layered Boundary
Treat **MCP** and **A2A (Agent2Agent, Linux Foundation)** as complementary layers — *agents are not tools*:
- **MCP ("Do this specific thing"):** Stateless/structured tool & resource calls with explicit schemas (DB queries, calculators, scanners, REST APIs).
- **A2A ("Achieve this complex goal"):** Stateful, conversational, multi-turn goal delegation between autonomous agents that reason, plan, and invoke their own MCP tools.

### Implementing A2A (ADK Pattern)
- **Discovery via Agent Cards:** Publish a standardized JSON Agent Card at `/.well-known/agent-card.json` declaring `name`, `version`, `description`, `url`, `capabilities`, `securitySchemes` (e.g., OAuth 2.0), `defaultInputModes`/`defaultOutputModes`, and `skills` (`id`, `name`, `description`, `tags`).
- **Expose & consume cleanly:** Wrap an ADK `Agent` with `to_a2a(root_agent, port=...)` (or `A2aAgent(agent_executor_builder=...)` on Agent Engine) and consume remote peers via `RemoteA2aAgent(name=..., description=..., agent_card=".../agent-card.json")`, composing local `Agent` and `RemoteA2aAgent` instances together in `sub_agents=[...]`.
- **When to use A2A vs. local sub-agents:** Use **A2A** for formal cross-team, cross-framework, or cross-cloud integrations requiring a durable service contract; prefer lightweight **local sub-agents** for tightly coupled tasks inside one application.
- **Two mandatory production prerequisites for A2A:** (1) **Distributed tracing** propagating a single `trace_id` across every cross-agent hop, and (2) **Durable state management** tracking transactional progress across multi-agent tasks.

### Human UI & Commerce Protocols
- **Agent-to-Human UI -> A2UI / AG-UI / MCP-UI:** Emit structured UI components (forms, visualizations) or bidirectional multimodal streams (Gemini Live API) when workflows need rich user input.
- **Agentic Commerce -> AP2 / x402:** Use cryptographically signed user mandates (AP2) for non-repudiable delegated transactions and HTTP 402 (x402) for machine-to-machine micropayments.

## 6. Registry Architectures: When & How to Build Them

Registries carry maintenance overhead — **do not prematurely overbuild** when manual configuration works (e.g., ~50 tools). Introduce registries at enterprise scale (hundreds to ~5,000 tools across teams):

- **Tool Registry (MCP-based):** Primarily solves **human discovery & security governance** (preventing duplicate tools, auditing access). Support three agent access patterns: *generalist* (full catalog), *specialist* (curated subset for higher accuracy/speed), and *dynamic* (runtime registry lookup).
- **Agent Registry (A2A Agent Cards):** Build when multiple teams must discover and reuse specialized agents without tight coupling (e.g., Gemini Enterprise Agent Platform's native **Agent Registry** paired with cryptographic **Agent Identity**).

## Architecture Review Checklist

Before starting implementation, verify:
- [ ] Target autonomy level (0–4) is explicitly scoped and justified.
- [ ] Single-agent-with-skills vs. local sub-agents vs. graph delegation vs. remote A2A is justified by concrete boundaries.
- [ ] Model routing separates complex reasoning from high-volume/low-complexity tasks.
- [ ] Tool contracts use MCP/OpenAPI with deterministic in-handler validation, idempotent semantics, and HITL gates for irreversible actions.
- [ ] A2A boundaries expose `/.well-known/agent-card.json` and enforce distributed trace propagation + durable state.
- [ ] Registry adoption matches organizational scale (no premature registry sprawl; centralized catalog once discovery/auditing bottlenecks emerge).
- [ ] Session/memory boundaries are designed separately via `managing-sessions-and-memory`.

## Deep References

Read only the specific section needed from the canonical docs:
- Autonomy taxonomy (Levels 0–4) & 5-step loop: [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L64-L173)
- Model, Tools, Orchestration, Multi-Agent patterns: [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L174-L247)
- Interoperability (A2UI, Gemini Live, A2A, AP2, x402): [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L290-L319)
- Graph-based sub-agent delegation for compliance boundaries: [agent-quality.md](../../../docs/best-practices/agent-quality.md#L86-L104)
- Single-agent-with-skills vs. multi-agent tradeoff: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L142-L172)
- DAG orchestration, Capability Profiles, & canonical node taxonomy: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L403-L459)
- MCP server & client Python implementation patterns: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L127-L242)
- A2A implementation (`AgentCard`, `to_a2a`, `RemoteA2aAgent`), A2A vs. MCP, & Registry decision framework: [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L258-L412)
