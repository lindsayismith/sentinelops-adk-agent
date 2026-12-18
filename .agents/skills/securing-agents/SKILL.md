---
name: securing-agents
description: >-
  Applies defense-in-depth security and governance to AI agents and vibe-coded
  systems: the 7-Pillar security architecture, SPIFFE Agent Identity, ABAC/JIT
  token downscoping, ephemeral gVisor sandboxes and egress controls, Hybrid
  Policy Servers and context sanitization, ADK SafetyPlugin and Model Armor,
  Vibe Diff + hardware MFA, Read/Draft/Act tiers, Red/Blue/Green SecOps triad
  and AgBOM, supply-chain defense, and EU AI Act governance. Use when designing
  agent IAM, sandboxes, guardrails, prompt-injection defenses, Policy Servers,
  or fleet governance. Do NOT use for core agent topology/MCP/A2A (use
  designing-agent-architecture), session/memory ETL design (use
  managing-sessions-and-memory), quality evals (use evaluating-agent-quality),
  CI/CD rollouts or SRE ops (use operating-agents-in-production), or SKILL.md
  authoring (use authoring-agent-skills).
---

# Securing Agents

Every capability granted to an agent expands its blast radius for **rogue actions**, **sensitive data disclosure**, **repository/memory poisoning**, and **Denial of Wallet (DoW)**. Shift from static Identity-as-a-Perimeter to **Continuous Effective Trust** and **Context-as-a-Perimeter**: assume the model can be manipulated and enforce an external, tamper-proof safety harness around it.

## When to use

- Designing agent AuthN (SPIFFE Agent Identity) and AuthZ (ABAC, JIT token downscoping, contextual authorization).
- Hardening execution environments (ephemeral gVisor sandboxes, non-interactive egress, dev Docker sandboxes).
- Implementing deterministic guardrails, Hybrid Policy Servers, `[[VARIABLE]]` context sanitization, ADK `SafetyPlugin`, or Model Armor.
- Designing high-stakes approval flows (Vibe Diff + hardware MFA) and Read/Draft/Act governance tiers.
- Operating Red/Blue/Green agentic SecOps, Runtime AgBOMs, stateful circuit breakers, and EU AI Act / supply-chain governance.

## When NOT to use

- Choosing agent autonomy levels, orchestration topologies, model routing, or MCP/A2A architecture — use `designing-agent-architecture`.
- Designing session compaction, RAG vs. Memory Managers, or memory extraction/retrieval — use `managing-sessions-and-memory`.
- Building offline eval suites, LLM/Agent-as-Judge rubrics, or trajectory scoring — use `evaluating-agent-quality`.
- Configuring CI/CD pipelines, canary rollouts, or operational SRE dashboards — use `operating-agents-in-production`.
- Structuring `SKILL.md` frontmatter and progressive disclosure — use `authoring-agent-skills`.

## 1. The 7-Pillar Agent Security Architecture

Design agent security across all seven layers rather than patching one chokepoint:

| Pillar | Primary Threat | Required Controls |
| :--- | :--- | :--- |
| **1. Infrastructure & Networking** | Container escape, indirect injection via web egress | Ephemeral kernel-level sandboxes (**gVisor**) with full state reset; **non-interactive egress** via offline caches or pre-sanitized crawlers (domain allowlists alone fail) |
| **2. Data** | Context leaks, **Cross-Tenant Vector Poisoning** | **CMEK** at rest, **mTLS** in transit, least-privilege data scoping, **strict tenant partitioning in Vector DBs**, pre-persistence PII redaction |
| **3. Model** | Semantic hijacking of instructions/rules | Treat system prompts, templates, and rule files as **cryptographically attested source artifacts** |
| **4. Application & Runtime** | MCP spoofing, client-side leaks, wide-open backends | Runtime LLM firewalls, deterministic lifecycle hooks (`before_tool_callback`), **Centralized Agent Gateway** enforcing **Contextual Authorization**, IDE Advisory Linters + unyielding CI/CD **SAST/SCA** |
| **5. Identity & Access (IAM)** | Confused Deputy, ambient privilege escalation | Unique cryptographic **SPIFFE Agent Identity**; **ABAC + JIT token downscoping** across `Intent × User × Time`; deny-by-default file-tree allowlists |
| **6. Observability & SecOps** | Silent drift, repo poisoning, Denial of Wallet | **Red/Blue/Green SecOps triad**, **Runtime AgBOM**, OpenTelemetry vibe-trajectory auditing, **VCS checkpoints + stateful circuit breakers** |
| **7. Governance** | Unattributed actions, compliance violations | **EU AI Act** Algorithmic Impact Assessments (high-risk agents), immutable dual-attribution audit trails (agent + approving human), **Logic Reviews** & **Risk-Stratified Attestation** |

## 2. Distinct Identity, Zero Ambient Authority & High-Stakes Elicitation

Treat agents as a **third class of principal** distinct from humans (OAuth/SSO) and deterministic service accounts (Cloud IAM):
- **Prevent the Confused Deputy:** Authenticate with a dedicated identity explicitly tagged as **agentic** (e.g., SPIFFE ID). Never inherit a developer's ambient admin credentials or share one long-lived service account across agents.
- **Zero Ambient Authority & JIT Downscoping:** Dynamically generated scripts/skills must receive fresh, ephemeral, hyper-restricted credentials scoped solely to the exact target resources and expiring immediately on task completion. Enforce **deny-by-default file-tree allowlists** blocking secrets, build scripts, and production manifests.
- **Five AuthZ Surfaces:** Enforce least-privilege policies separately across (1) the agent itself, (2) its tools/APIs, (3) peer internal agents, (4) shareable context/data, and (5) remote A2A/MCP services.
- **High-Stakes Action Controls (Beat Confirmation Fatigue):** For production DB edits, IAM changes, or financial transfers, replace one-click approve buttons with structured elicitation combining:
  1. **Cryptographic Hardware MFA** (physical security key touch), AND
  2. **The "Vibe Diff":** An **Evaluator Quorum** intercepts the tool call and translates generated code/actions back into a plain-English summary mapping original fuzzy intent to proposed execution steps before consent.

## 3. Hybrid Guardrails, Policy Server & Context Sanitization

Layer **deterministic code chokepoints** with **reasoning-based defenses** outside the main agent prompt (three-layer pre-production defense: *System Instruction Constitution -> Hard-Stop Guardrails/Filtering/HITL -> Continuous RAI/Red-Teaming*):

1. **Deterministic in-tool & callback guardrails (mandatory baseline):**
   - Enforce hard parameter bounds, schema checks, read-only SQL guards, and allowlists inside every tool handler.
   - Package reusable ADK guardrails as testable **`Plugin`s** (e.g., `SafetyPlugin`) rather than ad-hoc functions: `before_model_callback` (prompt-injection classifier), `before_tool_callback` (session-aware argument/policy check), and `after_model_callback` (output PII scanner).
2. **Hybrid Policy Server (Decoupled Governance Layer):** Intercept every external tool call across two sequential gates before execution:
   - **Structural Gate (Deterministic YAML):** Fast binary validation of environment `blocked_tools`, role `allowed_tools`, and `allowed_domains`.
   - **Semantic Gate (Secondary Evaluator LLM):** Evaluates tool arguments and intent against natural-language Markdown policies (e.g., blocking unmasked PII while permitting masked or synthetic identifiers). Return actionable `Policy Violation` feedback on denial so the agent self-corrects safely.
3. **Context Hygiene & Prompt Sanitization (`[[VARIABLE]]` Middleware):** Prevent context hallucination (agents reusing stray URLs/emails in context) and PII leaks by using double-bracket placeholders (`[[COMMENTER_EMAIL]]`, `[[DEFAULT_PRESENTATION_ID]]`) in prompts and test suites, resolved only at tool-execution time via `resolve_context()` middleware (`override_state` -> validated `os.environ` -> leave unresolved).
4. **Runtime AI-Securing-AI & Network Isolation:** Deploy **Model Armor** (at the Agent Gateway) or fast specialized guard models (Gemini Flash-Lite / Gemma) to screen inputs, RAG chunks, tool results, and outputs for prompt injection, tool poisoning, jailbreaks, and PII leakage. Protect proprietary data with **VPC Service Controls** and verify enterprise exclusion from base-model training.

## 4. Vibe-Coded App Pitfalls, Sandboxing & Supply-Chain Hygiene

- **Two predictable vibe-coded app flaws to audit relentlessly:** (1) *Over-trusting the browser* (API keys, password checks, or authorization flags leaked into frontend code), and (2) *Wide-open backends* (missing default-deny auth or row-level DB security exposing private user data/staging).
- **Shift-left without friction bypass:** Use **Developer Advisory Linters** in the IDE paired with **unyielding CI/CD SAST/SCA gates** before production.
- **Sandboxing in dev & runtime:** Run untrusted agent code in isolated ephemeral containers (**gVisor** in production; Antigravity **Terminal Sandboxing** or `.gemini/sandbox.Dockerfile` with `export GEMINI_SANDBOX=docker` locally) with zero raw host filesystem access.
- **Slopsquatting & Dependency Defense:** LLMs hallucinate package names that attackers register with malware. Pull exclusively from vetted internal enterprise registries, enforce strict cryptographic version pinning, and gate CI/CD via automated **SBOM verification, digital signatures, and Binary Authorization**.
- **Third-Party Skill & MCP Trust Tiers:**

| Source Category | Default Trust | Required Operational Control |
| :--- | :--- | :--- |
| **First-party vendor** (`google/skills`, `google/agents-cli`) | Trust by default | Pin exact version/commit |
| **Organization-curated** (internal repos) | Trust within org | PR review + owner approval |
| **Community / marketplace** | **Untrusted by default** | Full audit of all `SKILL.md` text & scripts + CI secret/injection scan; pin aggressively |

## 5. Read / Draft / Act Governance Ladder

Gate every skill and tool capability by irreversibility:

| Tier | Allowed Capability | Required Review & Graduation Gate |
| :--- | :--- | :--- |
| **Read-Only** | Fetch, query, summarize; zero state mutation | Domain team approval; LLM-as-Judge eval + ≥90% trigger accuracy |
| **Draft-Only** | Produce content/plans for human review; cannot send/commit | Domain team + format owner; golden dataset (20+ cases) + human approval |
| **Action-Allowed** | Execute state-changing or irreversible operations | Domain + security/compliance + executive sign-off; full adversarial red-teaming, `IN_ORDER`/`EXACT` trajectory validation, sustained `pass^k`, zero rollbacks |

**Rule:** Every newly authored or agent-drafted skill starts at Read-Only/Draft-Only and earns promotion only through these gates.

## 6. Agentic SecOps (Red / Blue / Green Triad) & Incident Response

- **Red Team (Agent Attacker):** Run virtual red-teaming agents injecting **"Adversarial Vibes"** (roleplay jailbreaks, hidden payloads buried in RAG/forum snippets, zero-width Unicode/homoglyph repo poisoning) to test distraction and unsafe generation.
- **Blue Team (Agent Defender):** Replace static UEBA with **Agent Behavioural Analytics (ABA)** continuously inspecting a live **Runtime Agent Bill of Materials (AgBOM)** (active tools, models, data sources) and tracking **Intent Drift** with dynamic **Trust Decay** against an Agent Trust Score.
- **Green Team (Agent Fixer) & Stateful Circuit Breakers:** Always create a **version control checkpoint** before codebase edits. Never hard-kill a compromised container mid-thought (risks corrupting external APIs); trip a **stateful circuit breaker / Stateful Quarantine** (or feature-flag tool kill switch) to roll back cleanly, revoke specific tool access, preserve forensic memory, and auto-refactor insecure code.
- **Production Security Feedback Loop (`Observe -> Act -> Evolve`):** Detect novel attack -> contain via circuit breaker & route to HITL triage -> permanently add the attack vector to the golden eval suite, patch filter/prompt/policy, and ship via full CI/CD.

## Security Review Checklist

Before granting production credentials or deploying an agent:
- [ ] User, service account, and cryptographic SPIFFE agent identities are separated; generated code uses ephemeral JIT downscoped tokens and deny-by-default file allowlists.
- [ ] Dynamic code/tool execution runs in ephemeral kernel-isolated sandboxes (gVisor/Docker) with non-interactive egress governance.
- [ ] Every mutating tool enforces deterministic checks (Policy Server structural/semantic gates, ADK `SafetyPlugin`, in-tool bounds) outside the prompt; prompts/tests use `[[VARIABLE]]` sanitization.
- [ ] High-stakes actions require Hardware MFA + plain-English "Vibe Diff" review; every tool/skill meets its Read/Draft/Act gate.
- [ ] Model Armor / guard screening protects inputs, RAG chunks, memories, and outputs; Vector DBs enforce strict tenant partitioning + CMEK/mTLS + VPC-SC.
- [ ] Dependencies, MCP servers, and external skills are sourced from vetted registries, audited, cryptographically pinned, and verified via SBOM/SAST/SCA in CI/CD.
- [ ] Runtime AgBOM monitoring, VCS checkpoints, stateful circuit breakers, and immutable dual-attribution audit logs are active.

## Deep References

Read only the specific section needed from the canonical docs:
- Single-agent identity, policies, ADK callbacks, Model Armor & enterprise Gateway/Registry/VPC-SC: [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L320-L382)
- 7-Pillar Architecture, gVisor/egress, slopsquatting, Vibe Diff/MFA, Red/Blue/Green triad, AgBOM & stateful circuit breakers: [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L39-L228)
- Dev sandboxing, Hybrid Policy Server (`policies.yaml` + `PolicyService`), & `[[VARIABLE]]` context sanitization: [spec-driven-production-grade-development.md](../../../docs/best-practices/spec-driven-production-grade-development.md#L353-L645)
- 3-Layer Pre-Production Security, Circuit Breaker Playbook & Evolving Security Loop: [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L133-L153), [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L194-L202), and [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L237-L252)
- Reusable ADK `SafetyPlugin` (`before_model_callback` / `after_model_callback`) & RAI evaluation: [agent-quality.md](../../../docs/best-practices/agent-quality.md#L294-L315)
- Read/Draft/Act governance ladder & third-party skill supply-chain trust tiers: [agent-skills.md](../../../docs/best-practices/agent-skills.md#L275-L299) and [agent-skills.md](../../../docs/best-practices/agent-skills.md#L460-L480)
