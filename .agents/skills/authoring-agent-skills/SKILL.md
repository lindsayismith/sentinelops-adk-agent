---
name: authoring-agent-skills
description: >-
  Guides designing, structuring, writing, composing, and reviewing portable
  Agent Skills (SKILL.md, scripts/, references/, assets/) using progressive
  disclosure so agents gain specialist workflows without context rot. Use when
  creating a new skill, refactoring bloated prompts or AGENTS.md into skills,
  auditing a skill for smells, composing skills into workflows, or harvesting
  skills from agent traces. Do NOT use for runtime agent topology/MCP/A2A (use
  designing-agent-architecture), runtime sessions/memory ETL (use
  managing-sessions-and-memory), agent IAM/guardrails (use securing-agents),
  eval rubrics (use evaluating-agent-quality), production CI/CD/ops (use
  operating-agents-in-production), or general SDLC harness setup (use
  engineering-agentic-sdlc).
---

# Authoring Agent Skills

Agent Skills provide portable, version-controlled **procedural memory** — encoding *how* to execute specialized workflows step-by-step while keeping always-on context minimal through three-level progressive disclosure. (For dynamic runtime procedural playbooks learned online across sessions, see `managing-sessions-and-memory`.)

**Mental model:** *System prompt = instinct. `AGENTS.md` = project README. `specs/` = feature blueprint. Tools/MCP = hands. RAG = library. Skills = the runbook an experienced colleague hands you on day one.*

## When to use

- Creating a new skill from domain expertise (Path A) or crystallizing a successful agent trace (Path B).
- Refactoring long `AGENTS.md` sections or bloated system prompts into on-demand skills.
- Reviewing a `SKILL.md` for trigger sharpness, token budget hygiene, formatting efficiency, or skill smells.
- Designing skill composition (DAG nodes, Capability Profiles) or meta-skill improvement loops.

## When NOT to use

- Designing target agent orchestration, models, or MCP/A2A architecture — use `designing-agent-architecture`.
- Designing runtime session compaction or long-term memory pipelines — use `managing-sessions-and-memory`.
- Setting up security policies, Policy Servers, sandboxes, or Read/Draft/Act approvals — use `securing-agents`.
- Designing eval rubrics, golden datasets, or `pass^k` suites — use `evaluating-agent-quality`.
- Planning production CI/CD, rollouts, or observability dashboards — use `operating-agents-in-production`.
- Configuring overall project harnesses, BDD specs, hooks, or coding-agent SDLC workflows — use `engineering-agentic-sdlc`.

## 1. Progressive Disclosure & Folder Anatomy

Load context strictly across three tiers so an agent can carry dozens of skills while only paying active context for the one triggered:
1. **Level 1 — Metadata (always loaded, ~30–80 tokens/skill):** `name` and `description` in YAML frontmatter.
2. **Level 2 — `SKILL.md` body (loaded only on trigger):** Concise procedure, decision rules, examples, and pointers. Keep well below **5,000 words** (aim for crisp, scannable checklists).
3. **Level 3 — Bundled resources (loaded on demand / executed out-of-context):**

```text
<skill-name>/
├── SKILL.md          # Required: YAML frontmatter + concise procedural instructions
├── scripts/          # Optional: deterministic executable code (runs without polluting context)
├── references/       # Optional: deep manuals, edge cases, specs loaded only when needed
└── assets/           # Optional: output templates, schemas, starter configs
```

**Boundary across context layers:**
- Put **project-wide invariants, build commands, and a short routing catalog** in `AGENTS.md` (always loaded).
- Put **feature/task-specific designs and BDD scenarios** in version-controlled `specs/` (read per task).
- Put **reusable, task-specific workflows** in Skills (`.agents/skills/`, loaded on trigger).
- Put **external system connectivity** in MCP servers; have the Skill instruct *when and how* to invoke those MCP tools.

## 2. Naming & Description (The Routing Interface)

The `description` field is the **only** text the model sees when deciding whether to activate a skill. Spend disproportionate effort here.

### Naming Rules
- Use lowercase `kebab-case` for `name` (e.g., `processing-pdfs`), preferring the **gerund form** (`managing-databases`, `authoring-agent-skills`).
- Avoid generic names (`helper`, `utils`, `tools`, `data`), vendor prefixes (`claude-*`, `gemini-*`, `anthropic-*`), and opaque internal jargon.

### Description Formula
Include all three parts within ~50–70 words (≤200 chars for tight API caps; ≤1024 chars in YAML):
1. **What it does** — one concrete, verb-led sentence.
2. **When to use** — front-loaded trigger keywords and user intents ("Use when...").
3. **When NOT to use** — explicit anti-triggers naming adjacent skills to prevent over-triggering ("Do NOT use for...").

*Example frontmatter:*
```yaml
---
name: cafe-preparation
description: >-
  Calculates daily ingredient needs and generates prep sheets for cafe operations.
  Use when estimating daily quantities, converting drinks to ingredients, or
  generating shopping lists. Do NOT use for shift scheduling or accounting.
---
```

## 3. The Five Rules & Six Quality Principles

### Five Rules
1. **One skill, one job:** If you cannot summarize the skill in one sentence without an unrelated "and", split it.
2. **Descriptions are an interface:** Treat routing precision like an API contract; target ≥90% trigger accuracy.
3. **Skills are dependencies:** Version, PR-review, pin, and test them like code libraries.
4. **Right team owns the right skill:** Domain experts own domain skills so AI/platform teams aren't a bottleneck.
5. **Keep runtimes interchangeable:** Avoid vendor-locked prompt hacks; follow the open `agentskills.io` format (`.agents/skills/`).

### Six Quality Principles
1. **Run the task yourself first:** Real failure traces beat speculative instructions.
2. **Explain *why*, not just *what*:** Models generalize far better when they understand rationale. If you catch yourself writing `"ALWAYS"` or `"NEVER"` in all-caps, you are accumulating **Context Debt** — explain the reason or enforce it deterministically in code/hooks.
3. **Every line must earn its place (tokenization is a physical constraint):** Include gotchas, exact commands, business logic, and anti-patterns; delete generic advice and repetitive boilerplate. For structured configs/schemas with **nesting depth > 3**, prefer **YAML** over deeply nested Markdown or JSON.
4. **Make instructions verifiable:** If the agent cannot check whether it satisfied a rule, rewrite it concretely.
5. **Shift intelligence left into `scripts/`:** Move deterministic parsing, math, validation, and formatting out of prose and into unit-tested scripts.
6. **Move bulk details to `references/`:** When `SKILL.md` starts growing long, push the next detailed section into `references/` and link to it.

## 4. Safe Authoring & Meta-Skill Workflows

- **Manual-first cold start:** Start with 1–3 high-frequency workflows narrated by experienced practitioners. Write 3 eval cases (2 positive, 1 negative) *before* drafting `SKILL.md`. Resist auto-generating dozens of skills on day one.
- **Trace harvesting & self-improving skills:** Only enable meta-skills (trace harvesting, description tuning, library evolution) *after* your eval suite is solid. Every agent-drafted skill or edit enters at the **draft tier** and requires human diff review to catch test-case overfitting or cross-skill regressions.
- **Composition:** For multi-skill workflows, map skills cleanly to canonical node roles (*Generator*, *Reviewer & Gate*, *Pipeline*, *Inversion & Recovery*, *Domain Context Wrapper*), pass state via structured file/schema pointers rather than raw prompt text, and group role-specific skill sets into swappable **Capability Profiles**.

## 5. Skill Smells Audit (Revise Immediately If Spotted)

- Body approaches or exceeds **5,000 words** (split into two skills or move detail to `references/`).
- **Two different domain teams** could plausibly own it (split along ownership boundaries).
- You **cannot write 3 concrete test cases** (too vague or too broad).
- It **references no files, tools, or scripts** and applies to every turn (belongs as a short invariant in `AGENTS.md` instead).
- Growing **"Edge Cases"** section (each major edge case likely belongs in its own skill or `references/`).
- Description opens with **"A helpful skill for..."** (rewrite with specific verb, trigger cues, inputs/outputs, and anti-triggers).

## 6. Skill Deployment Checklist

Before merging a skill to the shared library:
- [ ] Frontmatter validates cleanly (valid YAML, kebab-case `name`, no generic/vendor names).
- [ ] `description` clearly states **what + when + when-not** and has been reviewed by someone other than the author.
- [ ] `SKILL.md` is concise, verifiable, token-lean, and free of Context Debt (no caps-lock imperatives replacing code constraints).
- [ ] Any bundled `scripts/` have passing unit tests in CI.
- [ ] Eval coverage passes all 4 gates: Trigger (≥90% pos/neg), Execution, Regression (zero library drops), and Co-loaded Token Budget (5–15 skills).
- [ ] Security scan is clean (no committed secrets, no hardcoded user paths, no untrusted dependencies).

## Deep References

Read only the specific section needed from the canonical docs:
- Skill anatomy, progressive disclosure, Path A/B, & Skill vs. MCP/`AGENTS.md`: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L33-L141)
- Context overflow research (Lost in the Middle, Context Rot) & token math: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L344-L369)
- Meta-skills, trace harvesting, & self-improving guardrails: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L370-L402)
- Composing skills (DAGs, Capability Profiles, Shift Intelligence Left): [agent-skills.md](../../../docs/best-practices/agent-skills.md#L403-L459)
- Complete printable cheatsheet & minimal `SKILL.md` template: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L490-L646)
- Retail vertical skills library case study & ownership model: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L647-L733)
- Hybrid Markdown + YAML formatting (>3 depth), tokenization constraints & 4-layer instruction placement: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L44-L94)
