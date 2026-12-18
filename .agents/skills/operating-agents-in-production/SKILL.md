---
name: operating-agents-in-production
description: >-
  Guides AgentOps and the last mile to production: team roles, evaluation-gated
  3-phase CI/CD pipelines, Terraform/Agent Starter Pack, full-stack versioning
  and safe rollouts (canary, blue-green, A/B, feature flags), 3-pillar
  observability (logs, OTel traces, dual SRE/Quality dashboards, PII scrubbing,
  tail-based sampling), Observe-Act-Evolve levers (stateless scaling, Pub/Sub
  async, idempotent retries, cost controls, circuit breakers), and GCP
  hosting/SLAs. Use when planning deployment, CI/CD, observability, scaling, or
  incident evolution. Do NOT use for eval rubrics (use
  evaluating-agent-quality), IAM/Policy Servers/sandboxes (use
  securing-agents), architecture/MCP/A2A (use designing-agent-architecture), or
  sessions/memory ETL (use managing-sessions-and-memory).
---

# Operating Agents in Production

Roughly **80% of productionizing effort** goes into infrastructure, CI/CD, observability, resilience, and validation rather than core agent intelligence. Because agents are stateful, autonomously interactive, and follow dynamic cost/latency trajectories, bridge the "last mile" using three pillars: **Automated Evaluation Gates**, **Automated CI/CD**, and **Comprehensive Observability**.

## When to use

- Designing CI/CD pipelines, IaC (Terraform / Agent Starter Pack), and evaluation-gated promotion from PR to production.
- Choosing safe rollout strategies (canary, blue-green, A/B, feature flags) and full-stack versioning.
- Configuring 3-pillar observability (structured logging, OpenTelemetry tracing, dual SRE vs. Quality dashboards, dynamic sampling, PII scrubbing).
- Engineering production scale, latency, cost controls, async offloading, retries, idempotent tools, and circuit breakers.
- Selecting GCP hosting platforms (Agent Engine / Agent Runtime, Cloud Run, GKE), SLAs, and Provisioned Throughput.

## When NOT to use

- Designing evaluation rubrics, golden datasets, LLM/Agent-as-Judge, or `pass^k` metrics — use `evaluating-agent-quality`.
- Implementing SPIFFE IAM, gVisor sandboxes, Policy Servers, or Model Armor — use `securing-agents`.
- Designing agent topologies, model routing, or MCP/A2A protocols — use `designing-agent-architecture`.
- Designing session compaction or long-term memory extraction/retrieval — use `managing-sessions-and-memory`.
- Structuring coding-agent SDLC workflows or PR review culture — use `engineering-agentic-sdlc`.

## 1. Establish Clear Ownership (People & Process)

Every operational function must be explicitly owned (even when small teams wear multiple hats):
- **Cloud Platform / SRE:** Cloud infra, least-privilege IAM, Secret Manager, operational SLOs, and cost alerts.
- **Data Engineering:** Ingestion, preparation, and quality of grounding/RAG pipelines.
- **AI / Prompt Engineers & Domain Experts:** Prompts, tool/RAG integration, golden datasets, and quality rubrics.
- **MLOps Engineers:** Standardized CI/CD pipelines, IaC, evaluation harnesses, and telemetry infrastructure.
- **ML Governance / Product Owners:** Quality gate thresholds, compliance/auditability, and production promotion sign-off.

*Accelerate setup with GCP's **Agent Starter Pack (ASP)** for pre-built Terraform IaC, Cloud Build CI/CD, GitOps workflows, Agent Platform eval hooks, and Cloud Observability.*

## 2. Evaluation-Gated 3-Phase "Shift-Left" CI/CD Pipeline

Treat an agent release as a **composite artifact** (code + prompts + model endpoints + tool schemas + memory configs + eval datasets). No version reaches users without passing behavioral evaluation (reasoning + tool trajectory + guardrail compliance).

| Phase | Trigger | Required Gates & Verification |
| :--- | :--- | :--- |
| **Phase 1: Pre-Merge (CI)** (`pr_checks.yaml`) | Pull Request | Unit tests (`pytest`), lint, SAST/SCA dependency scan, **and automated agent quality eval suite** (or attached local pre-PR eval comparison report for early-stage teams) |
| **Phase 2: Post-Merge Staging (CD)** (`staging.yaml`) | Merge to `main` | Deploy to production-replica staging via Terraform; run load tests, remote service integration tests, and **internal dogfooding** |
| **Phase 3: Gated Prod Promotion** (`deploy-to-prod.yaml`) | Manual approval | **Human-in-the-loop sign-off** (Product Owner); promote the **exact validated staging artifact** (zero rebuild drift) |

- **Secrets & IaC hygiene:** Define identical environments in Terraform; inject all tool/API credentials at runtime from **Secret Manager** (never commit keys).

## 3. Full-Stack Versioning & Safe Progressive Rollouts

Never perform 100% big-bang cutovers. Build a reliable **"Production Undo Button"** by versioning **code, prompts, model versions, tool schemas, memory structures, and eval datasets together** under **GitOps** (every release = git commit; rollback = `git revert`):

- **Canary:** Route **1%** of live traffic initially; monitor error rates, tool anomalies, and injection probes before ramping.
- **Blue-Green:** Run two identical environments; switch traffic instantaneously with instant zero-downtime rollback.
- **A/B Testing:** Compare candidate vs. baseline on real business KPIs alongside full golden-dataset metrics, latency, and token cost.
- **Feature Flags:** Decouple deployment from release; expose capabilities selectively and double as instant **tool kill switches (circuit breakers)**.

## 4. Three-Pillar Observability ("Seeing Inside the Agent's Mind")

Monitoring checks *"Is it running?"*; Observability answers *"Is it thinking effectively?"*. Instrument agents as **evaluatable-by-design from line 1**:

1. **Pillar 1 — Structured Logging ("The Agent's Diary"):** Emit timestamped JSON events (Cloud Logging / Log Analytics) capturing prompts, reasoning steps, tool inputs/outputs/errors, and state changes. **Always log intent *before* an action and outcome *after*** to distinguish failed attempts from deliberate non-action.
2. **Pillar 2 — OpenTelemetry Tracing ("Following Footsteps"):** Propagate `trace_id` end-to-end across user request, model calls, RAG, tools, and remote A2A hops into **Google Cloud Trace** / **Unified Trace Viewer**. Standardize spans around `agent.session` (full task), `agent.think` (reasoning cycle), and `agent.tool` (arguments, duration, errors), capturing attributes (`prompt_id`, `latency_ms`, `token_count`, `user_id`).
3. **Pillar 3 — Metrics & Dual Dashboards (Never Conflate Uptime with Quality):**
   - **Operational Dashboard (SRE/DevOps — System Metrics):** P50/P99 latency, error rate, token consumption, API cost per run, task completion rate, tool usage frequency (e.g., alert on `P99 > 3s for 5m`).
   - **Quality Dashboard (Product/AgentOps — Second-Order Quality Metrics):** Factual correctness, trajectory adherence, safety, helpfulness, and hallucination rate via **Online Monitors** (e.g., alert on `Helpfulness dropped 10% in 24h` — catches silent degradation when SRE metrics are green).

### Mandatory Production Telemetry Guardrails
- **Upstream PII Scrubbing:** Strip PII directly inside the logging/tracing pipeline *before* long-term storage (or at the Agent Gateway).
- **Dynamic Tail-Based Sampling:** Use `DEBUG` in dev and `INFO` in prod. Avoid 100% trace storage overhead by evaluating completed traces post-run: retain **100% of errors, high-cost, and excessive self-repair traces** while sampling routine successes (e.g., **10%**).

## 5. The Production Loop: Observe -> Act -> Evolve

### Act: Real-Time Operational Control
- **Decouple logic from state for scale:** Run stateless agent containers horizontally (**Agent Engine / Agent Runtime** or **Cloud Run**); offload long-running work asynchronously via **Pub/Sub**; externalize state to **Agent Runtime Sessions & Memory Bank** (supports multi-day pauses up to 7 days) or **AlloyDB / Cloud SQL**.
- **Latency & cost levers:** Parallelize independent tool/sub-agent calls, aggressively cache stable lookups, shorten prompts, batch requests, and route routine subtasks to smaller/faster models. Monitor token spend continuously to catch **Denial of Wallet (DoW)** or runaway retry spikes.
- **Reliability & safe retries:** Pair automatic retries with **exponential backoff** and **idempotent ("safe-to-retry") tools** so retries never trigger duplicate side effects.
- **Incident containment:** Trip a **circuit breaker** (feature flag disabling a compromised/failing tool, or stateful quarantine) immediately -> route suspicious traffic to HITL triage -> patch via CI/CD.

### Evolve: Closing the Loop in Hours, Not Months
1. **Analyze production telemetry** for recurring errors, high-cost trajectories, or novel attack vectors.
2. **Convert every failure into a permanent regression case** augmenting the golden eval dataset.
3. **Refine prompts, tools, or guardrails** and promote through the exact same automated CI/CD + canary pipeline (target <48h insight-to-fix turnaround).

## 6. Hosting Platforms & Capacity Planning

- **Managed Agent Platform (Vertex AI Agent Engine / Gemini Enterprise Agent Platform):** Best default for production — sub-second cold starts, managed Sessions & Memory Bank, multi-day execution, native Agent Evaluation/Simulation, and Unified Trace Viewer.
- **Self-Managed Containers (Cloud Run / GKE):** Use when requiring full stack control inside existing DevOps pipelines (scale-to-zero on Cloud Run for spiky traffic; GKE for strict 99.9%+ SLAs or custom GPU/network topologies).
- **Capacity & SLAs:** Use scale-to-zero for irregular workloads; reserve **Provisioned Throughput** for latency-sensitive, mission-critical production paths.

## Production Readiness Checklist

- [ ] Roles (Platform/SRE, MLOps, AI/Domain, Governance) and business KPIs/SLAs are explicitly assigned.
- [ ] 3-phase shift-left CI/CD pipeline runs unit tests, security scans, and behavioral eval gates before staging and HITL-approved exact-artifact prod promotion.
- [ ] All composite artifacts (code, prompts, models, tools, memory configs, eval sets) are versioned together under GitOps + Terraform IaC + Secret Manager.
- [ ] Progressive rollout (canary/blue-green/feature flags) and tool circuit breakers are wired for instant rollback.
- [ ] Structured intent+outcome logs, OTel traces (`agent.session`/`think`/`tool`), upstream PII scrubbing, dynamic error-biased sampling, and dual SRE + Quality dashboards with alerts are live.
- [ ] Stateless compute, externalized state, async Pub/Sub offloading, exponential backoff + idempotent tools, and token-spend alerts are verified under load.
- [ ] Production failure-to-golden-dataset workflow closes the Observe -> Act -> Evolve loop.

## Deep References

Read only the specific section needed from the canonical docs:
- People/roles, 3-phase CI/CD, ASP/Terraform, safe rollouts & full-stack versioning: [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L57-L131)
- Production Observe / Act / Evolve levers (scaling, Pub/Sub, idempotency, circuit breakers, <48h evolution): [prototype-to-production.md](../../../docs/best-practices/prototype-to-production.md#L155-L256)
- 3 Pillars of Observability (structured Logging Snippet 1, OTel Tracing, System vs. Quality Metrics, Dual Dashboards, PII scrubbing, dynamic sampling): [agent-quality.md](../../../docs/best-practices/agent-quality.md#L325-L521)
- OTel spans (`agent.session`/`think`/`tool`), Dynamic Tail-Based Sampling & DoW auditing: [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L192-L214) and [vibe-coding-agent-security-and-evaluation.md](../../../docs/best-practices/vibe-coding-agent-security-and-evaluation.md#L296-L302)
- GCP hosting platforms (Agent Platform, Cloud Run, GKE), SLAs & Provisioned Throughput: [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L248-L289) and [introduction-to-agents.md](../../../docs/best-practices/introduction-to-agents.md#L383-L431)
- CapEx vs. OpEx token economics & model routing: [the-new-sdlc-with-vibe-coding.md](../../../docs/best-practices/the-new-sdlc-with-vibe-coding.md#L376-L415)
