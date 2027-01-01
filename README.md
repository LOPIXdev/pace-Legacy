<p align="center">
  <img src="https://github.com/user-attachments/assets/6e206448-042c-4373-9c51-67670dcc96d2" width="180" alt="Historical PACE Telegram bot profile (@paceacademicbot)" />
</p>

# PACE — Engineering the Workflow, Not Just the Tool

> **The workflow was the goal. The bot was one implementation.**

PACE is a historical, AI-assisted academic-assistant prototype built to connect an existing **Notion** workspace with a lightweight conversational interface in **Telegram**. It explored structured document retrieval, local context caching, semantic intent routing, a deterministic Python GPA calculator, and human-approved document updates.

Unlike the other seven projects in this portfolio—which were recovered as offline functional demos—PACE follows a distinct two-part engineering story: a **deliberate migration** of the active academic workflow to ChatGPT on **20 September 2026**, followed months later by a **history-preserving Git sanitization and runtime security hardening operation (`45 + 2 = 47` commits)**.

<p align="center">
  <img src="https://github.com/user-attachments/assets/7bc07070-a192-4ae3-928d-3605e1289bbc" width="230" alt="Historical PACE Telegram reading the live academic calendar from Notion (September 15, 2026)" />
  <img src="https://github.com/user-attachments/assets/d7b7cea9-bc26-482a-b56c-b326b5d286c2" width="230" alt="Historical PACE /refresh and 03:00 logical study day handling (September 17, 2026)" />
</p>
<p align="center">
  <sub><em>Historical Telegram tests (September 2026): live Notion academic calendar retrieval (left) and <code>/refresh</code> cache invalidation with <code>03:00</code> logical study day handling — showing Wednesday just after 00:00 on September 17 (right).</em></sub>
</p>

---

## 1. Why I Built It & The Three Realities of PACE

I already maintained my courses, plans, and notes inside Notion. Rather than creating a second academic database, I wanted a low-friction orchestration layer that could answer natural-language questions in Turkish, keep follow-up context, run numerical scenarios, and draft written analyses—using a self-hosted Python bot deployed on an **Oracle ARM Ubuntu VPS** (`22.04.5 LTS`, `aarch64`).

To read this repository accurately, three distinct phases must stay separate:

| Reality | Timeline | What It Actually Is |
|---|---|---|
| **Historical Bot Prototype** | `13–17 Sep 2026` | Python, Telegram polling, DeepSeek (`deepseek-chat` via OpenAI-compatible SDK), direct Notion HTTP (`httpx`), Markdown cache (`45` surviving dev commits across `~47h 23m` UTC window). |
| **Workflow Migration (`PACE-G`)** | `20 Sep 2026+` | Strategic decision to move functional goals directly to ChatGPT + Notion instead of maintaining custom bot infrastructure (tracked separately). |
| **Security & Preservation Lineage** | `Nov–Dec 2026` | `S0–S4` history-preserving sanitization + `SP1.0–SP1.3` runtime hardening (`45` mapped historical commits + `2` security commits = **`47` commits**, private candidate with `33/33` mocked security tests). |

> *Note: PACE is **not** a trained RAG model or vector-database pipeline. It performs structured Notion API retrieval and passes serialized Markdown context to an LLM.*

---

## 2. Architecture & Real Code Scale

While the archived `V1.538` snapshot contained **`6,580` blob paths**, **`6,484` of them (~98.54%)** were a tracked `venv/` environment. The actual first-party core consisted of **6 Python modules totaling ~61 KB (`61,090` bytes)**.

```mermaid
flowchart TD
  User[Telegram Owner] --> Auth{Owner & Private-Chat Gate}
  Auth -->|Rejected| Drop[No-op / Reject]
  Auth -->|Allowed| Intent[Semantic Intent Route]
  Intent -->|Read| Notion[Notion HTTP Retrieval & Cache]
  Intent -->|Math| Calc[Python GPA Calculator]
  Intent -->|Write| Draft[Immutable Draft + Preview]
  Draft --> Approve{Exact Draft ID Approval}
  Approve -->|Approved once| Append[Notion Append Attempt]
  Approve -->|Cancel / Expired| NoWrite[No Write]
  Notion --> Reply[Response Assembly]
  Calc --> Reply
  Append --> Reply
  Reply --> User
```

### Core Engineering Areas

* **Direct HTTP Retrieval:** Evolved from the synchronous Notion SDK → async SDK → direct **`httpx`** recursive block traversal and Markdown serialization (`headings`, `lists`, `to-do`, `tables`, `nested toggles`, `child_page`).
* **Six Distinct "Memory" Stores:** Separated `user_memory.md` (static context), local Markdown course caches (no TTL), in-memory `page_cache` (`900 s` TTL), discovered page catalog (`3,600 s` TTL), `chat_histories` (last 10 message objects), `active_courses`, and `pending_notion_writes`.
* **Route Grammar:** Model proposes structured route strings (`ID:`, `SEARCH:`, `FETCH_BLOCK:`, `NO_SEARCH`, `APPEND_PAGE:`, `CALCULATE_GPA`); Python executes the corresponding operation.
* **Domain Time Semantics:** Fixed `UTC+3` **`03:00` logical study day** cutoff so late-night planning stays tied to the previous study day *(distinct from C-LOPAI/SHAPER `04:00` and FORCER `05:00`; not an automated closing cron)*.
* **Human-Approved Writes:** Separated short chat replies from an asynchronous background writer (`append_markdown_to_page`) so long analyses can be reviewed and approved before touching Notion.

---

## 3. Where Optimism Met Reality (Known Defects)

An archived AI advisory report (`V2.0_Architectural_Roadmap.md`) praised the core parser and math engine as *"flawless"* and proposed zero-risk dynamic catalog injection, `08:00` pre-fetching (`0.0 ms`), progress bars, and proactive exam alerts. Most of those roadmap items were never implemented in Python—and **static inspection of `HEAD` (`b7e95c2`) exposed concrete defects inside the very modules the roadmap called flawless.**

### Defect 1 — Deterministic ≠ Correct (`calculator_service.py`)

Moving GPA arithmetic out of the LLM into Python (`#031–038`) reduced improvisation, but the formula still omitted **old quality points (`O`)** for repeated courses under a grade-replacement model (`calculator_service.py` remains byte-identical to historical `#045`, blob SHA `e84392b0…`).

* **Historical formula:** `G_new = (P*G + T*S) / (P + T - R)` and `H_req = ((P + T - R)*H - P*G) / T`
* **Under full replacement (`O > 0`):** `G_new = (P*G - O + T*S) / (P + T - R)` and `H_req = ((P + T - R)*H - P*G + O) / T`

**Synthetic Counterexamples** *(fictional values, not personal academic records)*:

| Scenario (`P=100`, `T=20`, `R=10`, `S=4.00`) | Historical Code Output | Replacement Model Output | Impact |
|---|---|---|---|
| `G=3.00`, `O=20` (forward) | `3.45` (`380 / 110`) | `3.27` (`360 / 110`) | Overstates GPA by **`+0.18`** |
| `G=3.00`, `O=20`, target `H=3.40` | `3.70` *(feasible)* | `4.70` *(impossible)* | Flips feasibility classification |
| `G=4.00`, `O=40`, `T=10`, `R=10` | **`4.40`** | `4.00` | Exceeds the `4.00` scale bound |

In addition, `verified_distribution_scenario` assigns static heuristic grade ranges rather than solving actual credit-weighted combinations.

### Defect 2 — Unawaited Coroutine in `/sync` (`#042` Regression)

When `extract_page_mappings()` was converted to `async` in `#042` (`V1.52`), `ai_service.py::process_sync_command()` was never updated—it still calls `mappings = notion_service.extract_page_mappings(...)` **without `await`** and invokes `mappings.items()`, producing an `AttributeError` path caught by a generic sync error handler.

### Other Documented Limits

* **`asyncio.Semaphore(3)` is a concurrency cap, not an RPS rate limiter** (single `1.5 s` retry on HTTP `429`, returning `None` on failure with risk of silent partial reads).
* **Catalog search** does not paginate (`has_more` / `next_cursor` missing) and can overwrite duplicate titles.
* **Residual hardcoding:** Despite an explicit *"no case-specific hardcoding"* rule, lexical `is_dynamic` keyword hints and a fixed calendar route exception remain in source.
* **Prompt formatting bug:** A literal `ctx_text` interpolation defect persists in `ai_service.py:139–189`.

---

## 4. The Deliberate Migration (20 September 2026)

After recurring issues on `17 September` and `20 September`, I stopped treating the Python bot as something that had to be kept alive out of sunk cost. Direct Notion-connected ChatGPT already covered the core academic workflow with far lower maintenance overhead.

On **20 September 2026**, I migrated PACE's functional goals, rules, and expectations—not its bot plumbing—to ChatGPT. That decision is as central to this portfolio entry as the code itself: **choosing not to maintain custom software when a better-suited tool solves the workflow is an engineering decision.**

---

## 5. History-Preserving Sanitization & Runtime Security (`45 + 2 = 47` Commits)

Months later, publishing the historical archive directly was blocked by tracked `.env`/SSH key files, private academic memory, bytecode constants, vendored `venv/` artifacts, and missing runtime guards. Rather than wiping history into a single snapshot, the work was split into **two separate gates**:

```mermaid
flowchart LR
  O["Original Private History<br/>45 commits"] --> S["S0-S4 Minimal Manifest<br/>Sanitization"]
  S --> H["Sanitized Mapped History<br/>45 commits"]
  H --> P1["SP1.0 (#46)<br/>Runtime Boundaries"]
  P1 --> A["SP1.1 Independent Audit<br/>FAIL: 3 Blockers"]
  A --> P2["SP1.2 (#47) + SP1.3<br/>Final Security Candidate"]
```

### Phase A — `S0–S4` History-Preserving Sanitization

* Isolated backups and bare forensic baseline created before any rewrite; `379` loose dangling objects excluded from the clean transport.
* **Manifest over `6,556` unique reachable blobs (`6,652` paths):** `6,444` kept byte-exact (`~98.3%`, including archived vendor artifacts), `51` minimally redacted, `60` synthetically substituted, `1` removed (2 SSH key paths); `3,128` benign compiler paths preserved without unnecessary edits.
* **45/45 chronology preserved:** commit order, timestamps, timezones, messages, and parent topology mapped 1:1 (content hashes changed as required by Git's immutable object model; author emails switched to GitHub `noreply`).

### Phase B — `SP1.0` → `SP1.1` FAIL → `SP1.2` / `SP1.3` Runtime Hardening

| Step | Commit | Outcome |
|---|---|---|
| **`SP1.0`** | `ca097cd` | Added owner/private-chat gate, 32-hex Notion ID & write allowlist, `4,000`-char / `300`-block / `600 s` TTL limits, and log redaction → **`17/17`** initial mocked security tests passed. |
| **`SP1.1`** | *Review* | Independent audit returned **FAIL** with 3 runtime blockers: **(FIX-01)** implicit provider env fallback, **(FIX-02)** async draft approval race, **(FIX-03)** launching from the archived in-repo `venv/`. |
| **`SP1.2`** | `b7e95c2` | Enforced explicit DeepSeek enablement, immutable `DraftRequest`/`PendingDraft` (UUID4, preview delivery before activation, `.md` attachment over `4,096` UTF-16 units, single-use consume-before-append), and `pace_runtime.py` (external Python `3.12+` venv, `-I -S -B`, symlink/junction rejection, RECORD hash & `certifi >= 2026.10.18`). |
| **`SP1.3`** | *Verify* | **`33/33` offline mocked security tests passing** (`17 + 16`), **`7,254` reachable / `0` unreachable objects**, strict `fsck` PASS, `0` findings on new commits. *(Security scope only — does not fix GPA or `/sync`.)* |

---

## 6. Repository Structure & Safe Inspection

| File | Responsibility |
|---|---|
| `bot.py` | Telegram polling, owner gate, exact immutable draft approval lifecycle |
| `ai_service.py` | Model calls, semantic routing, context assembly, GPA extraction/presenter (`await` defect in `/sync`) |
| `notion_service.py` | Notion catalog, recursive retrieval, cache, semaphore/retry, append |
| `memory_service.py` | Local Markdown cache and skeleton/delta helpers |
| `calculator_service.py` | Historical target/forward GPA formulas *(known replacement defect)* |
| `config.py`, `security.py` | Explicit provider config, validation, bounds, redaction |
| `pace_runtime.py` | External interpreter, import-origin, and TLS bundle provenance checks |
| `SAFE_LAUNCH.md`, `requirements.txt` | Isolated runtime setup contract and minimum dependency floors *(not a full hash-pinned lockfile)* |
| `tests/test_security_hardening.py` | Initial mocked security regressions (`17` tests) |
| `tests/test_sp12_regressions.py` | Blocker-specific provider, draft, and runtime regressions (`16` tests) |

> **Safe Inspection Warning:** Treat this repository as an **archived prototype + security-reviewed candidate**, not a ready-to-deploy service. **Never execute the historical checked-in `venv/`** or reuse old credentials. Follow `SAFE_LAUNCH.md` in an external trusted Python `3.12+` environment if inspecting tests.

---

## 7. What I Learned & What Came Next (`PACE-G`)

1. **Retrieval ≠ Evidence:** Finding a Notion page or receiving HTTP `200` does not guarantee that nested blocks were completely read or grounded properly.
2. **Cache ≠ Authority:** Local Markdown snapshots speed up context, but without explicit freshness and provenance they silently drift from the source of truth.
3. **Deterministic ≠ Correct:** Python applied the wrong repeated-course formula with perfect consistency—domain invariants must be tested independently of the LLM.
4. **Async Signatures Break Callers Silently:** Converting a mapping helper to `async` left `/sync` calling `.items()` on a coroutine.
5. **History Sanitation ≠ Runtime Security:** Cleaning old blobs protects past data; preventing credential fallback, approval races, and stale `venv/` execution requires separate runtime boundaries.
6. **Build vs. Adopt:** Migrating the workflow to ChatGPT protected the actual goal instead of sinking more effort into custom bot maintenance.

* **What Came Next (`PACE-G`):** The active academic workflow migrated on 20 September 2026 lives separately and will be documented in its own **`PACE-G`** repository.
* **AI-Assisted Role:** I defined requirements, source architecture, deployment/VPS checks, migration decisions, and independent security-review coordination. Code generation, audits, and history transformation were carried out with AI coding tools (Antigravity, Gemini, Codex, Claude Code).
