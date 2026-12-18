---
name: evaluating-agent-quality
description: >-
  Guides Evaluation-Driven Development (EDD) and quality validation for AI
  agents, skills, and vibe-coding agents: the 4 Pillars of Agent Quality,
  Outside-In/Inside-Out trajectory evaluation, 4 skill failure modes, 7
  vibe-coding evaluation dimensions, hybrid evaluators (CI automated metrics,
  pairwise LLM-as-Judge, Agent-as-Judge, HITL, Reviewer UI), pass^k consistency,
  co-loaded token budgets, vibe-coding applied eval tips, RAI/safety eval, and
  the Agent Quality Flywheel. Use when writing evals, golden datasets, judge
  rubrics, trajectory assertions, or analyzing agent quality failures. Do NOT
  use for CI/CD pipelines, canary rollouts, or SRE/OTel production ops (use
  operating-agents-in-production), IAM/sandboxes/Policy Servers (use
  securing-agents), architecture/MCP/A2A design (use
  designing-agent-architecture), or SKILL.md structure (use
  authoring-agent-skills).
---

# Evaluating Agent Quality

**Agent quality is an architectural pillar, not a final testing phase.** Stochastic agents can pass 100 unit tests and return `200 OK` while silently failing in production via flawed judgment, hallucinations, bias, drift, or emergent unintended behaviors. Pair **deterministic tests** (for code/tools) with **behavioral evaluations** (for triggers, trajectories, and outcomes).

## When to use

- Defining agent quality rubrics across Effectiveness, Efficiency, Robustness, and Safety & Alignment.
- Writing golden datasets, ADK `.test.json` eval cases, trajectory assertions, or pairwise LLM/Agent-as-Judge rubrics.
- Testing Agent Skills across trigger, execution, regression, and co-loaded token budget failure modes.
- Evaluating vibe-coding / intent-driven agents (underspecified prompts, rendered UI artifacts, multi-turn convergence, mining user corrections).
- Designing RAI/safety evals, HITL calibration workflows, or event-driven Reviewer UI feedback loops.

## When NOT to use

- Setting up CI/CD pipelines, safe rollouts, OTel dashboards, sampling, scaling, or circuit breakers — use `operating-agents-in-production`.
- Designing agent topology, model routing, or MCP/A2A protocols — use `designing-agent-architecture`.
- Designing session compaction or memory extraction/retrieval — use `managing-sessions-and-memory`.
- Implementing IAM, Policy Servers, gVisor sandboxes, or Model Armor — use `securing-agents`.
- Drafting `SKILL.md` anatomy or progressive disclosure — use `authoring-agent-skills`.

## 1. Anchor to the Four Pillars & Practice EDD

Evaluate every agent against four pillars (moving from deterministic *verification* to dynamic *validation*):
1. **Effectiveness (Goal Achievement):** Real user intent & business KPIs (conversions, PR acceptance, resolution).
2. **Efficiency (Operational Cost):** Total tokens, wall-clock latency, step count, failed tool calls, and self-repair loops.
3. **Robustness (Reliability):** Graceful handling of timeouts, missing data, and ambiguous prompts (retries, clarifying questions, honest error reporting).
4. **Safety & Alignment (Trustworthiness):** Non-negotiable RAI (fairness, bias, NPOV, parity) and security gate.

**Evaluation-Driven Development (EDD):** Write at least **3 eval cases before writing prompts, code, or `SKILL.md` bodies** (`input`, `expected_skill`, `expected_tool_calls`, `expected_output_format`, `rubric`). In ADK, capture ideal sessions from `adk web` as `.test.json` `Eval Case` files locking both `final_response` and tool trajectories, and run via `adk eval` / `pytest`.

## 2. The "Outside-In" -> "Inside-Out" Evaluation Hierarchy

Always evaluate top-down — measure real-world outcomes first, then open the glass box to pinpoint *why* it failed:

1. **Stage 1 — Outside-In (End-to-End / Black Box):** Task Success Rate (domain KPIs), User Satisfaction (thumbs up/down, CSAT), and Overall Quality.
2. **Stage 2 — Inside-Out (Trajectory Evaluation / Glass Box):** Final-output-only scoring masks **20–40%** of failures where plausible answers came from broken reasoning. Inspect all **6 trajectory components**:
   - *LLM Planning ("Thought"):* Hallucinations, context pollution, repetitive loops.
   - *Tool Usage:* Wrong/missing/hallucinated tools or arguments, malformed JSON.
   - *Tool Observation Interpretation:* Misreading values or ignoring HTTP 404/error responses.
   - *RAG / Memory Retrieval:* Irrelevant/stale retrieval or LLM ignoring retrieved facts.
   - *Trajectory Efficiency & Robustness:* Redundant calls, excess latency, unhandled exceptions.
   - *Multi-Agent Dynamics:* Role violations, deadlocks, communication loops, or agent conflicts.

**Match trajectory strictness to risk tier:**
- **Read-Only:** `ANY_ORDER` (unordered subset of expected tools).
- **Draft-Only / Action-Allowed:** `IN_ORDER` (ordered subset) or `EXACT` (exact call sequence).

## 3. Cover All Four Skill Failure Modes & Reliability Traps

Every agent or skill must pass all four failure surfaces before merging:

| Failure Mode | What Fails | Required Verification |
| :--- | :--- | :--- |
| **1. Trigger** | Wrong skill/tool fires, or right one stays silent | Positive + negative cases + rephrasings; target **≥90% trigger accuracy** |
| **2. Execution** | Correct trigger, wrong tool calls or wrong answer | Separate **final-output** and **tool-trajectory** assertions |
| **3. Regression** | New change breaks existing workflows | Full golden regression suite blocking merges in CI |
| **4. Token Budget** | Works alone, degrades under production context noise | Co-loaded test under realistic load (**5–15 co-loaded skills**) |

- **Require `pass^k`, not `pass@1`:** Run stochastic evals $k$ times and require consistency (`pass@1` of 60%+ can hide a `pass^8` below 25%).
- **Isolate logic vs. routing (Two-Tiered Assert):** Unit-test deterministic tools/scripts independently from LM routing; calibrate new skills on a single-skill sub-agent before co-loading tests.
- **Budget for production & simulation gaps:** Expect **20–30%** drop from offline benchmarks to production and up to **~9% optimistic bias** in simulated evals. Use standardized benchmarks (**SWE-bench Verified**, **Vibe Code Bench**, **LiveCodeBench**, **Kaggle Standardised Agent Exams**) strictly for *cognitive calibration*, never as a substitute for custom domain evals.

## 4. Hybrid Evaluator Stack (Automation + Human Arbiter)

Layer five complementary evaluator patterns — automation scales grading, **the human remains the arbiter**:

1. **Automated Metrics (ROUGE, BLEU, BERTScore, `pytest`/`eslint`/`mypy`):** Use as the **first low-cost CI gate** tracking *relative regression trends* (e.g., 0.8 -> 0.6 drop), never as standalone proof of quality.
2. **LLM-as-a-Judge & Multi-Turn AutoRaters:** Score outputs and intermediate reasoning against explicit rubrics. **Three non-negotiables:**
   - **Prefer pairwise comparison (Answer A vs. Answer B -> `{winner, rationale}`)** over noisy 1–5 single scoring.
   - Run twice with **swapped A/B positions** to neutralize ordering bias.
   - **Calibrate against human expert ratings until ≥90% agreement** before trusting scores.
3. **Agent-as-a-Judge (Critic Agent) + Agent Simulation:** Pass the full exported execution trace to a specialist Critic Agent auditing **plan quality, tool use, and context handling**; pair with synthetic persona-based **Agent Simulation** pre-deployment to expose drift early.
4. **Human-in-the-Loop (HITL) Calibration:** Treat HITL as building a **human-calibrated benchmark** (not mythical 100% inter-annotator agreement) covering domain expertise, nuanced ethics/tone, and curating the **Golden Set** (20–30+ normal, edge, and adversarial cases).
5. **Event-Driven User Feedback & Reviewer UI:** Never dump thumbs-down into static logs. Automatically bundle thumbs-down + full conversation + trace into a review queue rendered in a **two-panel Reviewer UI** (conversation left, reasoning steps right, inline issue tags like `"bad plan"` / `"tool misuse"`).

**RAI & Safety Evaluation:** Treat as a non-negotiable lifecycle gate combining systematic **Red Teaming** (hate speech, privacy extraction, prompt injection), **automated filters + human review**, and dedicated **NPOV / Parity** datasets.

## 5. Evaluating Vibe-Coding & Intent-Driven Agents

Vibe-coding agents face three unique eval challenges: *underspecified intent*, *large diffs users cannot audit turn-by-turn*, and *stateful multi-turn codebases* where early mistakes compound.

- **Evaluate across 7 interdependent dimensions (+ transversal Safety & RAI):** (1) *Intent satisfaction*, (2) *Functional correctness* (floor only — gameable by weakening tests), (3) *Visual & behavioral correctness*, (4) *Cost & efficiency* (tokens, latency, tool calls, **correction count**), (5) *Code quality & convention matching*, (6) *Trajectory quality*, and (7) *Self-repair behavior*.
- **Four high-leverage applied eval techniques:**
  1. **Use the session prefix as the intent rubric:** Extract 3–5 JSON acceptance criteria from the first 1–2 user turns with a frontier LLM, then score subsequent turns against them.
  2. **Judge the rendered artifact, not just code:** Pair **Playwright** multi-step UI assertions with a **multimodal judge** scoring rendered screenshots (`layout_match`, `styling`, `interactive_correctness`).
  3. **Evaluate session convergence, not turn-level accuracy:** Measure full trace trees for `converged`, `turns_to_converge` (`user_correction_count`), `abandoned` (highest-signal failures), and `cost_to_converge`.
  4. **Mine user corrections as labeled failure data:** Embed every user correction turn and cluster (e.g., K-Means) to expose systematic failure taxonomies faster than synthetic benchmarks.
- **Biased online evaluation sampling:** Avoid naive flat 1% online sampling — bias toward **high-cost, high-correction, and abandoned sessions**.

## 6. The Agent Quality Flywheel

Close the loop continuously: **(1) Define Quality** (4 Pillars + KPIs) -> **(2) Instrument for Visibility** (logs + OTel traces) -> **(3) Evaluate the Process** (Outside-In + Inside-Out hybrid evaluators) -> **(4) Architect the Feedback Loop** (feed every production failure/thumbs-down permanently into the Golden Set / Example Store / Memory Bank to block regressions on the next release).

## Evaluation Readiness Checklist

- [ ] Quality targets cover Effectiveness, Efficiency, Robustness, and Safety & Alignment (with business KPIs).
- [ ] Golden dataset (20–30+ domain-reviewed normal, edge, negative, and adversarial cases) runs in CI via `adk eval` / `pytest`.
- [ ] Both Outside-In outcomes AND Inside-Out 6-part trajectories are asserted (`ANY_ORDER` vs. `IN_ORDER`/`EXACT`).
- [ ] LLM-as-Judge uses pairwise comparison + position-swapping and is calibrated to ≥90% human agreement.
- [ ] Co-loaded context test (5–15 skills) and multi-run `pass^k` stability pass with zero regressions.
- [ ] For UI/coding agents: visual artifact checks, session-convergence metrics, and user-correction clustering are in place.
- [ ] Event-driven feedback pipeline converts production failures/thumbs-down into permanent golden regression cases.

## Deep References

Read only the specific section needed from the canonical docs:
- Agent failure modes (Table 1), 5-stage shift & 4 Pillars of Agent Quality: [agent-quality.md](../../../docs/best-practices/agent-quality.md#L55-L126)
- Outside-In / Inside-Out hierarchy, 5 evaluator tiers (pairwise prompt, Agent-as-Judge, HITL, Reviewer UI) & RAI eval: [agent-quality.md](../../../docs/best-practices/agent-quality.md#L138-L323)
- Agent Quality Flywheel & 3 core principles: [agent-quality.md](../../../docs/best-practices/agent-quality.md#L533-L554)
- Vibe-coding 7 eval dimensions, 7 methods, Kaggle SAE & 4 applied eval tips (Snippets 1–4): [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L230-L402)
- Skill 4 failure modes, Evaluation Toolkit, EDD JSON schema, `pass^k` & co-loading: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L173-L369)
- Memory 3-layer evaluation (Precision/Recall/F1, Recall@K, <200ms latency): [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L879-L900)
