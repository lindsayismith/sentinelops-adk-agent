---
name: engineering-agentic-sdlc
description: >-
  Applies disciplined Agentic Engineering across the SDLC: vibe-to-agentic
  rigor calibration, Spec-Driven and BDD/Gherkin development (Markdown + YAML),
  4-layer instruction placement, 5 prompt execution modes, Conductor vs.
  Orchestrator, high-velocity PR reviews and 3-tier repo-watching agents, dev
  sandboxing, sustainability, CapEx/OpEx economics, and Agents CLI. Use when
  setting up harnesses, writing specs, reviewing AI PRs, or scaffolding ADK
  agents. Do NOT use for runtime architecture/MCP/A2A (use
  designing-agent-architecture), sessions/memory (use
  managing-sessions-and-memory), IAM/Policy Server (use securing-agents), evals
  (use evaluating-agent-quality), prod ops (use
  operating-agents-in-production), or SKILL.md authoring (use
  authoring-agent-skills).
---

# Engineering Agentic SDLC

**Core principle:** *"Vibe Coding" is not "Vibe In Production." Structure scales, vibes don't.* Generation is solved; **specification, verification, judgment, and direction** are the real bottleneck (avoid the *Illusion of Speed*). Treat every coding agent as `Agent = Model + Harness` — most failures stem from vague specs, missing tools, absent guardrails, or noisy context.

## When to use

- Calibrating verification rigor across prototype, feature, and production branches.
- Authoring version-controlled specifications (SDD, BDD/Gherkin, hybrid Markdown + YAML) before generating code.
- Designing repository context layers (`AGENTS.md`, `GEMINI.md`, `specs/`, skills, hooks, dev sandboxes).
- Selecting the right prompt execution mode (Architect, Builder, Forensic Bug Fixer, Author, Librarian) or switching between Conductor and Orchestrator modes.
- Scaling team PR reviews, deploying continuous repo-watching agents (Tiers 1–3), mitigating the 80% problem, and preventing approval fatigue.
- Scaffolding and iterating on GCP ADK agents using `google-agents-cli`.

## When NOT to use

- Designing target runtime agent topology, model routing, or MCP/A2A contracts — use `designing-agent-architecture`.
- Designing runtime session compaction or long-term memory pipelines — use `managing-sessions-and-memory`.
- Hardening production IAM, gVisor sandboxes, Policy Servers, or Model Armor — use `securing-agents`.
- Building full evaluation rubrics, golden datasets, or judge pipelines — use `evaluating-agent-quality`.
- Configuring production CI/CD rollouts, OTel dashboards, or SRE scaling — use `operating-agents-in-production`.
- Authoring individual `SKILL.md` files — use `authoring-agent-skills`.

## 1. Match Rigor to Stakes (The Spectrum)

Calibrate workflow discipline explicitly by task risk so prototypes never silently ship to production:

| Dimension | Vibe Coding (Disposable / Exploration) | Structured AI-Assisted (Established Features) | Agentic Engineering (Production Systems) |
| :--- | :--- | :--- | :--- |
| **Intent spec** | Casual prompts | Detailed prompts + examples/constraints | Versioned specs (`specs/`), BDD scenarios, architecture/rule files |
| **Verification** | "Does it seem to work?" | Manual testing + spot-checking | Automated tests + CI/CD gates + evals / LM judges |
| **Review depth** | Minimal | Critical paths | Comprehensive architectural, security & edge-case review |
| **Error handling** | Paste stack traces back | Human diagnoses root cause; AI fixes | Agents self-diagnose within bounds; humans own architecture |

**Non-negotiable distinction:** Without BOTH deterministic **tests** (for code) and **evals** (for non-deterministic trajectories/quality), the workflow is still vibe coding regardless of prompt length.

## 2. Spec-Driven Development (SDD) & Format Optimization

Treat **code as disposable** and **specifications as the durable architectural North Star**. Giving an agent a "vibe" instead of a blueprint forces guessing and causes Rogue Agent incidents.

- **Four mandatory components of a production spec (in version-controlled `specs/`):**
  1. **Full Technical Design:** Decomposed requirements, DB schemas, and explicit API contracts.
  2. **Visual Aids & Pinned Dependencies:** Architecture diagrams + exact library/model **version numbers** (counters training cutoffs).
  3. **Background ("Why" behind "What"):** Helps the agent anticipate downstream integration needs.
  4. **Behavior-Driven Scenarios (BDD / Gherkin):** Declarative `Scenario / Given / When / Then` blocks covering expected ("good"), failure ("wrong"), and explicit edge cases.
- **Hybrid Markdown + Conditional YAML (for Gemini):** Generic unoptimized Markdown can lose up to **40%** performance on complex structured specs. Keep narrative and headers in crisp **Markdown**, and switch to **YAML** whenever nested configuration/schema depth exceeds **3 levels** (YAML achieves **51.9%** accuracy vs. **43.1%** JSON and **33.8%** XML).
- **Tokenization is a physical constraint:** Keep `/specs` lean, flat, and non-repetitive — excess indentation and boilerplate tax attention and latency on every edit/test loop. Have peers review design docs (e.g., Google Docs -> export Markdown to `specs/`) *before* code generation.

## 3. Engineer the 4-Layer Context & Development Harness

Never dump 100-page specs into chat. Distribute instructions across **4 scoped layers** covering all 6 context types (*Instructions, Knowledge, Memory, Examples, Tools, Guardrails*):

1. **Chat Interface (Ephemeral / Session-scoped):** High-level orchestration referencing checked-in specs (e.g., `"Review specs/payment_retry.md and write failing tests for Scenario 3"`).
2. **Spec Folder (`specs/<feature>.md` — Task-scoped, version-controlled):** Technical designs, BDD scenarios, API contracts, and YAML schemas indexed on demand.
3. **Agent Skills (`.agents/skills/<name>/SKILL.md` — Reusable workflows):** Trigger-based procedures loaded progressively (see `authoring-agent-skills`).
4. **System / Rule Files (Always-on static context — keep minimal, ~10–50 lines to start):** Hierarchical concatenation from global profile (`~/.gemini/GEMINI.md`) -> cross-tool repo foundation (`AGENTS.md` / `.agents/AGENTS.md`) -> project CLI config (`.gemini/GEMINI.md`). Add a rule only when an agent repeats an avoidable mistake.

**Development Harness & Dev Sandboxing:**
- Run coding agents inside isolated **sandboxes** (enable Antigravity **Terminal Sandboxing**, or team `.gemini/sandbox.Dockerfile` with `export GEMINI_SANDBOX=docker` + least-privilege credentials).
- Provide fast runnable test/lint/eval commands so the harness feeds real failures back into the agent's `think -> act -> observe` loop, paired with deterministic **hooks** (secret scans, linters, safe CLI gates) for rules the agent must never violate.

## 4. Match Execution Mode, Prompt Pattern & Conductor/Orchestrator Role

- **Conductor mode (IDE / interactive):** Use for tricky logic, debugging, unfamiliar codebases, or architectural exploration.
- **Orchestrator mode (async / Factory Model):** Use for well-specified features, bug fixes, migrations, and test generation; requires **Specification, Decomposition, Evaluation, and System Design**.

| Mode / Persona | Concrete Prompting & Control Rules |
| :--- | :--- |
| **Project Generation (Architect)** | **No YOLO Mode** — instruct agent *not* to code immediately; require proposed folder structure, tech stack, and pinned library/model versions for human sign-off first. Scaffold tests, docs, and logging from day 1. |
| **Feature Generation (Builder)** | Require adherence to existing style, naming, and error-handling idioms; mandate manual Diff review on multi-file edits. |
| **Bug Fixing (Forensic Specialist)** | Use **Evidence Prompting** (exact error logs, `gcloud logging read`, `gh` diffs, request trace) instead of vague symptoms. Require a **failing unit test or `curl` reproducer first**, keep it permanently, and constrain edits strictly to root cause (no opportunistic refactors). Use sandboxed built-in browser E2E checks for UI bugs. |
| **Documentation (Author)** | Enforce structured docstrings (**Google Style** Python / **JSDoc** TS) and encode `README`/`CHANGELOG` updates into Agent Skills so docs never drift. |
| **Data Engineering (Librarian)** | Always require the agent to print the exact SQL query or CLI command behind any analytical output. |

## 5. High-Velocity Code Reviews, the 80% Problem & Continuous Review Agents

AI generates ~80% fast; the remaining **20%** (edge cases, subtle business assumptions, error handling, security boundaries) causes the costliest bugs. Legacy PR processes break under AI velocity via merge conflicts, Russian-doll PR chains, and stale context.

### Team PR Practices & Anti-80%-Problem Checklist
- **Small batches & test-integrity lock:** Restrict changes to **small batch sizes** and **block simultaneous edits to tests and implementation code** in TDD loops so tests remain an objective baseline.
- **High-velocity workflow norms:** Require AI-generated **PR summaries + risk assessments**; offload style to linters/IDE Advisory Linters + unyielding CI/CD SAST/SCA gates; use **Conditional LGTM** (auto-merge on green suite); **partition ownership** (API vs. UX) with a designated sync owner; maintain a **no-blame culture** fixing process gaps.
- **Human production PR audit checklist:**
  - [ ] **Dependencies are real:** Zero hallucinated or slopsquatted packages.
  - [ ] **Business logic matches spec:** No silent unasked assumptions.
  - [ ] **Realistic failure paths:** Timeouts, partial failures, malformed inputs, and auth/RLS boundaries handled.
  - [ ] **Architectural fit:** Matches existing patterns without spaghetti abstractions or dead code.
  - [ ] **Test integrity:** Tests assert real behavior (not mocked tautologies) and actually ran.

### 3-Tier Continuous Repo-Watching Agents
Pick the **lowest tier** that catches what matters based on criteria specificity, cross-run memory need, and blast radius:
- **Tier 1 — Managed** (e.g., Gemini Code Assist on GitHub): Zero infra, generic criteria; misses strict house style or compliance rules.
- **Tier 2 — Hybrid (default starting point):** CI workflow (e.g., GitHub Action) running non-interactive CLI with committed review skills (`code-check.md`, `compliance-check.md`) outputting structured *Critical / Warnings / Best Practices / Quick Win / LGTM*.
- **Tier 3 — Custom (high scale / high blast radius):** ADK agent on Vertex AI Agent Engine with durable Sessions/Memory Bank and a **Policy Server** in front of every tool call. On massive codebases (100M+ lines), use **Graph-Native Code Understanding** (e.g., Spanner Graph combining GQL traversal + ANN vector + full-text search) feeding a 5-stage ADK pipeline: `Search -> Story -> Impact -> Task-breakdown -> Coding`.

## 6. Team Sustainability, Token Economics & GCP Agents CLI

- **Prevent approval fatigue (45% higher burnout risk for heavy AI users):** Institute **Digital Quiet Hours** (no evening/weekend approval pings) and weekly **Agent Insight Sessions** to share winning harness patterns.
- **CapEx vs. OpEx economics:** Invest upfront CapEx in specs, schemas, tests, concise `AGENTS.md`, and modular skills to slash retry OpEx; route frontier models to specs/architecture/hard code and fast models to routine test/review passes. Version all harness artifacts (`AGENTS.md`, skills, hooks, evals, MCP configs) in Git with named owners.
- **GCP ADK workflow (`google-agents-cli`):** Run `uv google-agents-cli setup` (or `uvx google-agents-cli setup`) to install lifecycle skills, then use `agents-cli scaffold` / `create`, `agents-cli playground`, `agents-cli eval run`, and `agents-cli deploy` to keep spec-driven scaffolding, eval gates, and Cloud Run / Agent Engine deployment in one unified loop.

## Deep References

Read only the specific section needed from the canonical docs:
- Vibe coding to Agentic Engineering spectrum & tests vs. evals: [the-new-sdlc-with-vibe-coding.md](../../../docs/best-practices/the-new-sdlc-with-vibe-coding.md#L78-L100)
- Six context types, Factory Model & Harness Engineering (`Agent = Model + Harness`): [the-new-sdlc-with-vibe-coding.md](../../../docs/best-practices/the-new-sdlc-with-vibe-coding.md#L101-L283)
- Conductor vs. Orchestrator, the 80% problem & CapEx/OpEx adoption playbooks: [the-new-sdlc-with-vibe-coding.md](../../../docs/best-practices/the-new-sdlc-with-vibe-coding.md#L284-L444)
- Spec-Driven Development (Markdown+YAML >3 depth, BDD/Gherkin), 4-layer instructions & 5 prompt modes: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L32-L125)
- High-velocity PR reviews, `code-check.md`, 3-tier repo-watching agents, Graph-Native code understanding & Sustainability: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L244-L351)
- Dev sandboxing, TDD coverage & `google-agents-cli` operational loop: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L371-L391) and [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L647-L657)
- Small batch sizes & IDE Advisory Linters vs. CI/CD SAST/SCA gates: [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L111-L115) and [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L180-L190)
