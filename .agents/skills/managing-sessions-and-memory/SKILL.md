---
name: managing-sessions-and-memory
description: >-
  Guides runtime context engineering, session state management, long-context
  compaction, and long-term memory architectures for stateful AI agents:
  per-turn context assembly, multi-agent session sharing, RAG vs. Memory
  Managers, LLM extraction/consolidation/provenance pipelines, blended
  retrieval, prompt placement, procedural memory, and production memory
  reliability/privacy. Use when designing sessions, context compaction,
  personalization, Memory Bank/Mem0/Zep, or cross-session persistence. Do NOT
  use for agent topologies or MCP/A2A protocols (use
  designing-agent-architecture), general IAM/Policy Server/sandboxing (use
  securing-agents), coding-agent static AGENTS.md harnesses (use
  engineering-agentic-sdlc), or end-to-end eval/CI-CD pipelines (use
  evaluating-agent-quality / operating-agents-in-production).
---

# Managing Sessions and Memory

LLMs are stateless; **Context Engineering** dynamically curates each turn's payload (*mise en place*) so the model gets **no more and no less** than the right signal, preventing **context rot** (attention degradation as noisy history grows). Separate the **Session** (single-conversation temporary *workbench*) from **Memory** (distilled, consolidated cross-session *filing cabinet*).

## When to use

- Designing per-turn context assembly, session persistence, or multi-agent history sharing.
- Solving long-conversation token bloat, cost, latency, or context rot via compaction.
- Deciding between RAG and a Memory Manager (or combining both).
- Implementing memory extraction, consolidation, provenance/trust, blended retrieval, or prompt injection placement.
- Scaling memory pipelines asynchronously with transactional consistency, privacy controls, and poisoning defenses.

## When NOT to use

- Choosing autonomy levels, multi-agent orchestration, model routing, or MCP/A2A protocols — use `designing-agent-architecture`.
- Implementing enterprise IAM, gVisor sandboxes, Model Armor gateways, or Policy Servers — use `securing-agents`.
- Designing repository-level static context (`AGENTS.md`, `specs/`, coding-agent harnesses) — use `engineering-agentic-sdlc`.
- Authoring static portable `SKILL.md` files — use `authoring-agent-skills`.

## 1. Per-Turn Context Assembly Loop

Assemble every LLM call from three payload categories:
1. **Reasoning guidance:** System instructions, tool schemas, and dynamic task-relevant few-shot examples.
2. **Evidential & factual data:** Long-term memory, external RAG chunks, tool/sub-agent outputs, and artifacts.
3. **Immediate conversation:** Recent session events, working state/scratchpad, and current user prompt.

Execute on a **4-step operational loop**: (1) **Fetch Context** (memories, RAG, recent events) -> (2) **Prepare Context** (blocking hot-path assembly) -> (3) **Invoke LLM & Tools** -> (4) **Upload Context asynchronously in the background** (persist turn + trigger extraction/consolidation *never* blocking user latency).

## 2. Sessions, Multi-Agent History & Long-Context Compaction

### Session Architecture & Interoperability
- **Anatomy:** Separate append-only chronological **Events** (user input, model response, tool call/output) from mutable working **State** (scratchpad, e.g., cart items). Never use in-memory stores in production; persist to durable storage (Agent Engine Sessions, Spanner, Redis).
- **Multi-agent history patterns:** Always distinguish unabridged *Session History* from curated per-turn *LLM Context*:
  - **Shared Unified History:** All agents read/write one chronological log (best for tightly coupled sequential/collaborative flows; filter or tag author labels per sub-agent call).
  - **Separate Black-Box Histories:** Private internal logs per agent; exchange only explicit outputs via **Agent-as-a-Tool** or **A2A** (best for decoupled specialists).
- **Cross-framework interoperability:** Raw session objects (`Event` in ADK vs. `Message` in LangGraph) do not translate cleanly across frameworks. Share distilled, **framework-agnostic Memory** (canonical strings/JSON summaries, entities, facts) as the universal cognitive layer instead of brittle session translators.

### Long-Context Compaction (Beat Context Rot)
Unbounded histories hit API limits, inflate cost/latency, and degrade reasoning. Choose a compaction strategy and trigger:

| Strategy | Mechanism | Best For |
| :--- | :--- | :--- |
| **Keep Last N Turns** | Sliding window over recent invocations (`ContextFilterPlugin`) without deleting stored log | Low-cost, deterministic pruning when old turns rarely matter |
| **Token-Based Truncation** | Count backward from newest turn up to a fixed token ceiling (e.g., 4,000 tokens) | Strict latency/cost budgets with variable-length turns |
| **Recursive Summarization** | Periodically summarize older events with an LLM and prefix to recent verbatim turns (`EventsCompactionConfig`) | Long multi-day tasks needing continuity across earlier decisions |

- **Compaction triggers:** Count-based (turns/tokens — usually sufficient), time-based (15–30m idle), or event-based (sub-goal completion).
- **Operational rules:** Run recursive summarization **asynchronously in the background**, **persist** the summary (never recompute on every turn), and **track compacted event IDs** so verbose originals are never re-sent. Drop bulky stale tool outputs before sending payloads across the hot path.
- **Session lifecycle & privacy:** Enforce per-user ACL isolation, **pre-persistence PII redaction** (e.g., Model Armor), deterministic append ordering, and explicit **TTL/archival policies** (Agent Runtime supports multi-day pauses up to 7 days for HITL/webhooks).

## 3. RAG vs. Memory Managers & Memory Taxonomy

**Mental model:** RAG is the *research librarian* (shared, static, authoritative world facts); a Memory Manager is the *personal assistant* (isolated, dynamic, inferred user truth). Most production agents need **both**.

| Dimension | RAG Engine | Memory Manager (Memory Bank, Mem0, Zep) |
| :--- | :--- | :--- |
| **Data & Isolation** | Static external docs/wikis; generally shared read-only | User–agent dialogue; strictly isolated per user |
| **Write Pattern** | Offline admin batch chunking & indexing | Event-driven (turn/session) or Memory-as-a-Tool |
| **Preparation** | Chunk -> embed -> index | LLM **Extraction + Consolidation** (dedup/conflict resolution) |
| **Read Pattern** | Retrieved as-a-tool on demand | Proactive (every turn) OR reactive (Memory-as-a-Tool) |

### Classify Every Memory Across 5 Design Axes
1. **Knowledge type:** **Declarative** ("knowing what" — semantic/episodic facts; always *descriptive, not predictive*) vs. **Procedural** ("knowing how" — reusable runtime playbooks extracted from successful trajectories, offering fast online adaptation vs. slow weight-mutating fine-tuning).
2. **Organization pattern:** **Collections** (searchable pool of atomic facts), **Structured User Profile** (fast key/value contact card), or **Rolling Summary** (single evolving master narrative).
3. **Storage architecture:** **Vector DB** (unstructured atomic facts), **Knowledge Graph** (entity-relationship triples), or **Hybrid** (KG nodes enriched with vector embeddings).
4. **Scope:** **User-level** (cross-session personalization), **Session-level** (distilled single-session compaction), or **Application-level / Global** (shared playbooks — **must be rigorously anonymized** before cross-user sharing).
5. **Multimodal strategy:** Default to **multimodal source -> searchable text insights** rather than storing/indexing raw binary media directly.

## 4. Memory ETL: Extraction, Consolidation & Provenance

Never treat a Memory Manager as a passive vector DB — without active curation it degrades into noisy, contradictory logs. Run a **4-stage async ETL**: `Ingestion -> Extraction & Filtering -> Consolidation -> Storage`.

- **Targeted extraction (not blind summarization):** Define what counts as meaningful using (1) JSON output schemas, (2) explicit managed/custom topic definitions, and (3) few-shot dialogue-to-memory examples. Include a **rolling summary** in the extraction prompt so you don't reprocess verbose transcripts.
- **Active consolidation:** Retrieve semantically similar existing memories and prompt the LLM to `CREATE`, `UPDATE` (merge/refine), or `DELETE / INVALIDATE` to resolve duplication, conflicts, evolution, and forgetting. Deduplicate event IDs so triggers never reprocess the same turn twice.
- **Provenance & source trust hierarchy:** Track source type, timestamps, and many-to-many lineage:
  1. **Bootstrapped CRM/internal records (High Trust):** Use to solve cold-start.
  2. **Explicit user input/forms (High Trust):** High precision, misses implicit preferences.
  3. **Implicit conversational extraction (Lower Trust):** Needs corroboration over time.
  4. **Raw tool outputs (Do NOT persist as long-term memory):** Brittle and rapidly stale — use short-term caching instead.
- **Confidence, pruning & revocation:** Boost confidence on corroboration; decay with age/contradiction; proactively prune via TTL + low confidence. Inject confidence scores internally into the prompt (never expose raw scores to end users). When a user revokes one source, **regenerate affected memories from remaining valid sources** rather than deleting everything blindly.
- **Triggering & async rule:** Choose trigger cadence (*every turn* = freshest/costliest; *every N turns* = balanced; *session end* = cheapest; *Memory-as-a-Tool* = agent-controlled). **Always run generation asynchronously (`wait_for_completion=False`)** — never block user turns.

## 5. Memory Retrieval & Inference Placement

- **Blended 3-dimension scoring (required over pure vector similarity):** Rank candidates by **Relevance** (embedding similarity) + **Recency** (timestamp) + **Importance** (generation-time score). Add query rewriting, top-K LLM reranking, or caching only where accuracy warrants latency. *Highest-leverage optimization: fix extraction/consolidation quality before tuning retrieval.*
- **Proactive vs. Reactive retrieval timing:**
  - *Proactive (`PreloadMemoryTool` / `before_model_callback`):* Guarantees availability every turn; cache within a turn to avoid duplicate reads.
  - *Reactive / Memory-as-a-Tool (`LoadMemoryTool`):* Saves latency when memory isn't needed, but adds an extra LLM roundtrip when called. **Mitigate blind spots** by listing available memory categories explicitly in the tool docstring.
- **Recommended hybrid prompt placement:**
  - Place **stable global user profile** in **System Instructions** (clean dialogue, high authority; watch for over-influence; incompatible with Memory-as-a-Tool and non-text media).
  - Inject **transient episodic memories** via **Conversation History / Memory-as-a-Tool** (supports multimodal + reactive loading; guard against **dialogue injection** and match first-person POV if placed under `user` role).

## 6. Memory Evaluation & Production Reliability / Privacy

- **Evaluate all 3 layers:** (1) **Generation Quality** (Precision, Recall, F1 against golden set), (2) **Retrieval Performance** (`Recall@K` + strict hot-path latency budget, e.g., **<200ms**), and (3) **End-to-End Task Success** (LLM-as-Judge) + async throughput under load.
- **Decoupled production architecture:** Agent sends a direct non-blocking API call -> Memory Manager buffers in an internal managed queue (optionally debouncing on inactivity) -> async ETL writes to durable store -> agent reads directly on hot path.
- **Concurrency, resilience & multi-region:** Guard consolidation against lost updates via **transactional DB operations or optimistic locking**; retry transient LLM errors with **exponential backoff** and route persistent failures to a **Dead-Letter Queue (DLQ)**; rely on **database-native multi-region replication** (never client-side replication, which breaks transactional consolidation consistency).
- **Five mandatory memory privacy/security controls:** (1) Strict per-user/tenant ACL isolation, (2) programmatic user opt-out and full deletion APIs, (3) pre-storage PII redaction, (4) **memory poisoning screening** (e.g., Model Armor) before persistence, and (5) **rigorous anonymization** before sharing application-level or procedural memories across users.

## Sessions & Memory Checklist

- [ ] Session persistence uses a durable store with strict user ACLs, pre-persistence PII redaction, and TTL policies.
- [ ] Long-context compaction strategy (Last-N, token budget, or async persisted recursive summarization) is configured with compacted-event tracking.
- [ ] RAG (shared static facts) and Memory Manager (isolated user state) are cleanly separated; raw tool outputs are cached short-term, not saved to long-term memory.
- [ ] Memory generation runs asynchronously off the hot path with explicit extraction schemas, active consolidation, and event deduplication.
- [ ] Retrieval blends Relevance + Recency + Importance within a strict hot-path latency budget (<200ms), using hybrid System-Instruction (profile) + History/Tool (episodic) placement.
- [ ] Memory store enforces transactional consistency, exponential backoff + DLQ, poisoning screening, user deletion/opt-out, and cross-user anonymization for global memories.

## Deep References

Read only the specific section needed from the canonical doc:
- Context Engineering payload taxonomy & 4-step operational loop: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L45-L87)
- Sessions anatomy, framework variance, multi-agent histories & production rules: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L89-L209)
- Long-context compaction strategies, triggers & ADK code snippets: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L211-L276)
- Memory 5-layer stack, Table 1 (RAG vs. Memory Managers) & 7-dimension taxonomy: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L278-L438)
- Extraction, consolidation, provenance/lineage & triggering (`Memory-as-a-Tool`): [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L440-L711)
- Blended retrieval, proactive vs. reactive timing & prompt placement tradeoffs: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L713-L865)
- Procedural memory, 3-layer memory evaluation & production reliability/privacy: [context-engineering-sessions-memory.md](../../../docs/best-practices/context-engineering-sessions-memory.md#L867-L931)
