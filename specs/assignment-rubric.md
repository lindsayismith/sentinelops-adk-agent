# AI in 5 Days — Assessment Assignment & 95-Point Rubric

Distilled requirements and grading rubric for the **AI in 5 Days Assessment Agent** project. Every architectural choice, code module, evaluation suite, and Terraform configuration in this repository is designed to satisfy both the 8 canonical best-practice whitepapers and all **19 criteria (95 points)** in the AgentOps Code Review Matrix below.

> [!CAUTION]
> **Public Submission & Synthetic-Only Security Rule:** Submissions (the public GitHub repository and optional public YouTube walkthrough) are **public**. Do **NOT** use real Google-internal, production, or customer agents, code, data, internal URLs, internal email addresses, or credentials/API keys. Build a **strictly synthetic/toy example** suitable for a public repository.

## 1. Assignment Overview & Submission Requirements

- **Goal:** Formulate a concrete problem and solution, build a production-structured synthetic AI agent using **Google ADK** (`ADK-Python`, `ADK-Go`, or `ADK-Java`), and submit it for automated review by the Agent Assessor (the same core components are required for L300).
- **Resubmissions:** Allowed as many times as needed to iterate on automated feedback.
- **Repository Requirements:**
  - Must be a **public GitHub repository**.
  - Must be a **cloneable root project** (not nested inside a subfolder of another repo).
- **Optional Video Walkthrough:** A short, public **English** YouTube video demonstrating working code, architecture, and problem/solution (include URL in submission).
- **Eligible Tracks:**
  - *Agents for Good* — education, healthcare, or sustainability.
  - *Enterprise Agents* — business workflows, data analysis, or customer support automation.
  - *Concierge Agents* — personal automation (meal planning, shopping, travel, etc.).
  - *Freestyle Track* — open category for creative/unique agents.

## 2. AgentOps Code Review Matrix (95 Points Total)

Every criterion is worth **5 points** and is graded directly on **code evidence** in the repository.

### Category 1: Tool & Interface Design (20 pts)

| # | Criterion | Pts | Required Code Evidence | Primary Skill |
| :--- | :--- | :---: | :--- | :--- |
| 1.1 | **Comprehensive Tool Docstrings** | 5 | Every tool function includes clear, human-readable descriptions of its purpose and all parameters. | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |
| 1.2 | **Descriptive Naming** | 5 | Tool names are highly specific and intent-revealing (e.g., `create_critical_bug` instead of `update_jira`). | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |
| 1.3 | **Explicit JSON Schemas** | 5 | Strict input **and** output schemas (e.g., Pydantic models / typed JSON schemas) validate tool arguments and constrain LLM I/O. | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |
| 1.4 | **Guided Error Handling** | 5 | Tool error returns provide structured, descriptive recovery instructions back to the LLM instead of raising unhandled crashes. | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |

### Category 2: Context & Memory (20 pts)

| # | Criterion | Pts | Required Code Evidence | Primary Skill |
| :--- | :--- | :---: | :--- | :--- |
| 2.1 | **Robust System Instructions** | 5 | A clear "constitution" defined in the system prompt specifying persona, domain knowledge, boundaries, and behavioral constraints. | [managing-sessions-and-memory](../.agents/skills/managing-sessions-and-memory/SKILL.md) |
| 2.2 | **History Compaction** | 5 | Explicit context-bloat management (token truncation, sliding windows, or summarization) via ADK compaction (`EventsCompactionConfig` / `ContextFilterPlugin`), Memory Bank, or GCP context caching. | [managing-sessions-and-memory](../.agents/skills/managing-sessions-and-memory/SKILL.md) |
| 2.3 | **Persistent Session State** | 5 | Connects to a persistent backend (e.g., persistent ADK `SessionService` backed by a DB, vector store, or Vertex AI Search) to manage conversational history and retrieval across turns. | [managing-sessions-and-memory](../.agents/skills/managing-sessions-and-memory/SKILL.md) |
| 2.4 | **Async Memory Operations** | 5 | Expensive memory extraction and consolidation run as non-blocking background / `async` tasks so user turns are never blocked. | [managing-sessions-and-memory](../.agents/skills/managing-sessions-and-memory/SKILL.md) |

### Category 3: Orchestration & Logic (20 pts)

| # | Criterion | Pts | Required Code Evidence | Primary Skill |
| :--- | :--- | :---: | :--- | :--- |
| 3.1 | **Multi-Agent Patterns** | 5 | Complex tasks use proven ADK multi-agent patterns (e.g., Coordinator, Sequential, Iterative Refinement / Critic) rather than a single monolithic agent. | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |
| 3.2 | **Strategic Model Routing** | 5 | Routes specific agents/requests to the right model tier (e.g., Gemini Pro for complex planning/reasoning, Gemini Flash for fast/routine tasks). | [designing-agent-architecture](../.agents/skills/designing-agent-architecture/SKILL.md) |
| 3.3 | **Guardrails & Policy Plugins** | 5 | Security and evaluation guardrails (e.g., ADK `Plugin` / callbacks, Policy Server checks, Model Armor, or self-eval critic) implemented via GCP/ADK/agentic primitives. | [securing-agents](../.agents/skills/securing-agents/SKILL.md) |
| 3.4 | **Human-in-the-Loop Hooks** | 5 | High-stakes or mutating actions include explicit code-level stops requiring human confirmation before execution. | [securing-agents](../.agents/skills/securing-agents/SKILL.md) |

> [!NOTE]
> **Reconciling General Best Practices with Criterion 3.1:** While general guidance defaults to a single agent with Skills for simple tasks, this assessment explicitly scores **Multi-Agent Patterns (5 pts)** and **Strategic Model Routing (5 pts)**. Choose a synthetic problem with genuine specialization, adversarial review, or distinct risk boundaries so a Coordinator / Sequential / Critic ADK topology is both architecturally justified and rubric-compliant.

### Category 4: Observability & Tracing (20 pts)

| # | Criterion | Pts | Required Code Evidence | Primary Skill |
| :--- | :--- | :---: | :--- | :--- |
| 4.1 | **Structured JSON Logging** | 5 | Uses structured JSON logging libraries with rich metadata fields (never bare `print()` statements). | [operating-agents-in-production](../.agents/skills/operating-agents-in-production/SKILL.md) |
| 4.2 | **Intent vs. Outcome Capture** | 5 | Logs explicitly capture both the agent's *intended* action before execution and the *actual* outcome after execution. | [operating-agents-in-production](../.agents/skills/operating-agents-in-production/SKILL.md) |
| 4.3 | **Distributed Tracing** | 5 | OpenTelemetry (or equivalent) links spans and propagates trace context end-to-end from user query through LLM/tool/sub-agent calls to final answer. | [operating-agents-in-production](../.agents/skills/operating-agents-in-production/SKILL.md) |
| 4.4 | **PII Redaction** | 5 | Active scrubbing redacts sensitive PII in both logging and memory pipelines *before* persistence (e.g., Google Cloud Sensitive Data Protection / Model Armor / deterministic scrubber middleware). | [securing-agents](../.agents/skills/securing-agents/SKILL.md) & [managing-sessions-and-memory](../.agents/skills/managing-sessions-and-memory/SKILL.md) |

### Category 5: Infrastructure & CI/CD (15 pts)

| # | Criterion | Pts | Required Code Evidence | Primary Skill |
| :--- | :--- | :---: | :--- | :--- |
| 5.1 | **Automated Evaluation Suites** | 5 | Repository contains an automated evaluation harness (e.g., golden dataset + `adk eval` / `pytest` + CI workflow) measuring behavioral regressions. | [evaluating-agent-quality](../.agents/skills/evaluating-agent-quality/SKILL.md) |
| 5.2 | **Infrastructure as Code** | 5 | Includes IaC configurations (e.g., Terraform) to programmatically provision cloud resources, plus documented usage of Agent CLI / Agent Starter Pack workflows. | [operating-agents-in-production](../.agents/skills/operating-agents-in-production/SKILL.md) & [engineering-agentic-sdlc](../.agents/skills/engineering-agentic-sdlc/SKILL.md) |
| 5.3 | **Secure Secret Management** | 5 | Zero hardcoded API keys or credentials; all tools and clients inject secrets securely (e.g., Google Cloud Secret Manager / ADC). | [securing-agents](../.agents/skills/securing-agents/SKILL.md) & [operating-agents-in-production](../.agents/skills/operating-agents-in-production/SKILL.md) |

## 3. Rubric Evidence Self-Audit Checklist

Track concrete file paths as each requirement is implemented (target: **19/19 criteria = 95/95**):

- [x] **1.1** Comprehensive tool docstrings (purpose + all params) — `sentinelops/tools/{diagnostics,remediation,memory}.py`
- [x] **1.2** Specific, intent-revealing tool names — 9 tools exported in `sentinelops/tools/__init__.py`
- [x] **1.3** Strict input & output JSON/Pydantic schemas on tools/agents — `sentinelops/schemas/{tools,agents}.py`
- [x] **1.4** Guided, structured recovery messages on tool errors — `ToolErrorResponse` across all 9 tools
- [x] **2.1** Clear "constitution" system instructions (persona, domain, constraints) — `sentinelops/prompts/constitutions.py`
- [x] **2.2** Active history compaction (`EventsCompactionConfig`, sliding window, or context caching) — `EventsCompactionConfig` + `LlmEventSummarizer` in `sentinelops/agent.py`
- [x] **2.3** Persistent session/retrieval backend (DB, vector store, or Vertex AI Search) — `DatabaseSessionService` (`sessions.db` / Cloud SQL), `RunbookVectorStore` (`runbooks.db`), `SyntheticOpsStore` (`ops_state.db`)
- [x] **2.4** Non-blocking async/background memory extraction & consolidation — `AsyncMemoryManager.schedule_consolidation` (`asyncio.create_task`) in `sentinelops/storage/memory_manager.py`
- [x] **3.1** Proven ADK multi-agent pattern (Coordinator / Sequential / Critic) — `sentinelops_coordinator` + 4-stage `SequentialAgent` in `sentinelops/agent.py`
- [x] **3.2** Strategic model routing (Pro for planning/reasoning, Flash for fast tasks) — 3-tier `ModelRouter` in `sentinelops/config/models.py`
- [x] **3.3** Guardrails & policy plugins (ADK `Plugin`/callbacks, Model Armor, self-eval) — `SentinelGuardrailsPlugin`, Hybrid `PolicyServer` (`policies.yaml`), and `policy_and_safety_critic`
- [x] **3.4** Explicit code-level Human-in-the-Loop confirmation hooks on high-stakes actions — `tool_context.request_confirmation` + `ResumabilityConfig(is_resumable=True)` in `sentinelops/tools/remediation.py` & `sentinelops/cli.py`
- [x] **4.1** Structured JSON logging library (zero bare `print()` logging) — `StructuredJsonFormatter` in `sentinelops/observability/logging.py` + Ruff `T201`
- [x] **4.2** Explicit pre-action *intent* and post-action *outcome* log records — `tool_intent` (`before_tool_callback`) & `tool_outcome` (`after_tool_callback`) in `sentinelops/security/plugin.py`
- [x] **4.3** OpenTelemetry distributed tracing end-to-end across query -> tools -> answer — `sentinelops/observability/tracing.py`
- [x] **4.4** Active pre-persistence PII redaction across both logging and memory pipelines — `PIIScrubber` (+ Cloud DLP adapter) in `sentinelops/security/pii.py`, `logging.py`, `memory_manager.py`, `plugin.py`
- [x] **5.1** Automated golden-dataset evaluation suite (`adk eval` / `pytest`) + CI workflow — `evals/golden_evalset.evalset.json`, `evals/test_golden_evals.py`, `.github/workflows/ci.yml`
- [x] **5.2** Terraform IaC provisioning + Agent CLI / Agent Starter Pack workflow documented — `terraform/*.tf`, `Dockerfile`, `README.md`
- [x] **5.3** Secret Manager / ADC injection with zero hardcoded credentials — `SecretManagerProvider` in `sentinelops/config/secrets.py` + `terraform/main.tf`
- [x] **Public Safety Check:** Strictly synthetic domain; zero internal code, internal URLs, internal emails, real customer data, or secrets before making repo public

## 4. Official Public Resources

- **ADK Documentation:** https://google.github.io/adk-docs/
- **ADK SDKs:** [ADK-Python](https://github.com/google/adk-python) | [ADK-Go](https://github.com/google/adk-go) | [ADK-Java](https://github.com/google/adk-java) | [ADK Samples](https://github.com/google/adk-samples)
- **Agent Starter Pack:** https://github.com/GoogleCloudPlatform/agent-starter-pack
- **A2A Protocol:** [A2A Docs](https://a2a-protocol.org/latest/) | [A2A-Python](https://github.com/a2aproject/a2a-python)
- **Vertex AI Agent Engine:** https://docs.cloud.google.com/agent-builder/agent-engine/overview
- **Community:** https://www.reddit.com/r/agentdevelopmentkit/
