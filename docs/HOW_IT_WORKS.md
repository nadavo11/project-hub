# How Project Hub works

## Overview

```
browser (static/*.js) ──HTTP/JSON──▶ server.py ──▶ data/workspace.json
                                        │
                                        └──▶ data/agents/agents.sqlite3 ◀── agent_worker.py ──▶ copilot / agy / claude / codex CLI
```

One process (`server.py`, `ThreadingHTTPServer`) serves the static files and a JSON API. There is no framework and no build step.

## Workspace store

`Workspace` keeps everything in memory and persists to `data/workspace.json` with an atomic write (temp file + rename) and a `.bak` copy. Kinds: `channels`, `lists`, `chat`, `notes`, `todos`, `templates`, plus `trash`.

- Each item has `id`, `revision`, `updated`. Fields are validated against a table (`Workspace.FIELDS`) of type and maximum length — for example `icon` is a string of at most 8 characters (one emoji).
- **Optimistic concurrency:** `PATCH` with a `revision`; if it no longer matches the server returns `409` with the current item. Notes always require it. The UI keeps your draft and offers to review the newer version rather than overwriting.
- **Delete is soft:** the item (and children — a channel's messages, a list's tasks) moves to `trash` and can be restored.
- Every change runs in a transaction that rolls back in-memory state on failure.

## API (under `/api/workspace/`)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `snapshot` | All current data, polled every 5 s and on tab focus |
| GET | `trash` | Deleted items |
| POST | `channels` `lists` `notes` `todos` `chat` `templates` | Create |
| PATCH | `<kind>/<id>` | Update (include `revision`) |
| DELETE | `<kind>/<id>` | Move to trash |
| POST | `create` | Create from a template (item plus children) |
| POST | `trash/<id>/restore` | Restore a deleted item |
| POST | `clear-completed` | Remove completed tasks of a list |
| POST | `channels/order` | Reorder channels; body `{"ids": [...]}` must list every channel id exactly once (else 409) |

Also `GET /api/health` and `GET /api/projects`, `POST /api/projects/<id>/launch`.

## Frontend

`workspace.js` is a single IIFE. State `S` mirrors the snapshot; `render()` patches the DOM in place so focus and scroll survive polling. Drafts (chat text, unsent messages, note edits) are stored in `localStorage`, so a reload or an outage loses nothing. The emoji button (`withEmoji`) wraps any input/textarea; the icon square (`iconButton`) saves `icon` through the same `PATCH` flow (notes via autosave).

`chrome.js` owns the adaptive chrome: the topbar condenses after a deliberate scroll down (headroom-style offset and tolerance) and restores on scroll up, near the top, when the pointer reaches the top edge, on header focus or on a view change. The workspace sidebar collapses to an icon rail with the toggle or ⌘/Ctrl+B (preference in `localStorage`); 701–1100 px windows rail automatically and open the full list as an overlay; phones keep the list/detail pattern.

## Project launcher

Each card is a `ManagedApp`: it health-checks a local port, and on click starts the project (optionally via a systemd user unit), waits for it to be healthy, then returns its URL. It never stops a process it did not start.

**Arranging cards.** `static/projects-layout.js` adds a grip and an archive button to each card that `app.js` renders (it listens for the `projects:rendered` event). Order and archived ids are stored in `localStorage` under `hub:projects-layout`; they are cosmetic, so a project missing from the stored order is appended and an unknown id is ignored. Drag and drop is SortableJS with two lists (grid and archive shelf) and a fixed drop dock that is visible while dragging; keyboard users reorder with Alt+arrows on the grip. Archiving never stops a running project. Vendored: `static/vendor/sortable/` (MIT) and `static/vendor/confetti/` (ISC).

## Research log

The **Log** tab (`#log`, `#log/<n>`, `#log/protocol`, `static/log.js`) is a research knowledge graph: what we built, what we learned, why we decided, and where a method can be changed or broken. What agents must write, and how, is defined in [RESEARCH_LOG_PROTOCOL.md](RESEARCH_LOG_PROTOCOL.md) (served at `GET /api/log/protocol`). `log.LogStore` persists entries in `data/log.json` (atomic write, `.bak`, lock, size caps), like issues.

**Entry fields:** `title`, `project`, `direction`, `tags`, `kind` (`direction | prior-art | method | intervention | experiment | diagnosis | insight | decision | correction`; old `pipeline/change/result/finding` are mapped on load), `status` (completion: `proposed | running | done | abandoned`), `evidence` (`proposed | preliminary | supported | inconclusive | contradicted | superseded`), `verdict` (`CONTINUE | ITERATE | INCONCLUSIVE | NO-GO`), `summary` (executive summary), `body` (markdown; `## ` sections such as Motivation, Methodology, Interpretation are placed into the report's fixed order), `contract` (`inputs`, `outputs`, `success_criteria`), `blocks` (`[{id, name, summary, inputs, outputs, details, source, origin}]`), `interventions` (`[{id, block, title, change, observable, basis: hypothesis|established}]`), `parents` (`[{number, relation, block?}]`; relations `builds_on, implements, modifies, evaluates, compares_to, diagnoses, supports, contradicts, supersedes, corrects, motivates`; `block` names a block or intervention id of the parent), `diagrams`, `results`, `prior_art`, `limitations`, `next_steps`, `artifacts`, `issues`, plus `author`, `thread`, `rev`, `history` and `comments`.

- **Report:** executive summary and verdict, lineage, motivation, method contract, pipeline (a Mermaid node whose id equals a block id is clickable and opens that block's details), method, intervention registry (each I-point lists the child entries that target it), methodology, results, interpretation, limitations, next steps, prior art, artifacts, history. Math in `$…$`/`$$…$$` renders with KaTeX vendored in `static/vendor/katex/` (MIT); without it, the built-in subset renderer is used.
- **Prior art:** reports cite sources inline (`[title](url)` or `log#N`) and in `prior_art`. A source that shapes the research becomes its own `prior-art` entry (tinted node in the graph) that citing entries list in `parents`, so arrows start from it; the citing report lists these nodes under *Prior art & provenance*.
- **Views:** Graph (edge style by relation family: build, test, against), Timeline and Catalog (grouped by kind); filters by project, kind and evidence.
- **Validation:** parents must exist, an entry cannot be its own parent, and edits that would create a cycle are rejected. Component ids are unique per entry and a parent's `block` must exist. A `supersedes` link sets the parent's evidence to `superseded`. An entry that others build on cannot be deleted, and blocks or interventions that children target cannot be removed.
- **History:** every update with changed fields stores their previous values. `PATCH` with a stale `rev` returns `409` with the current entry.
- **Agents write through the hub.** The worker prompt (`log.LOG_GUIDE`) and the AI-issue template require every reply that builds, changes or measures something to end with a fenced `log-json` block (one entry, a list, or `{"entries": [...]}`; later entries can cite earlier ones with `{"key": ...}`; `"number": N` revises an existing entry). Otherwise the reply must end with `LOG: none (reason)`. On each `/api/log` and snapshot poll, the server scans new assistant messages (cursor in `log.json`), applies the blocks, and posts "created log#N" or the validation error back into the thread. When a project thread finishes without either line, the agent worker adds a visible reminder to the thread. This is a reminder, not a hard gate.
- **Diagrams:** a supported subset of Mermaid `flowchart`/`graph` is rendered natively, with no external script: node shapes, labelled, dotted and thick edges, `&`, and directions. Mark stages to tweak with `:::intervene` (or `class a,b intervene`). A wide left-to-right chart is stacked top-to-bottom if it does not fit. Other Mermaid types (sequence, state, gantt, …) render with vendored Mermaid 11, loaded on first use (strict, no HTML labels, shown as an image). Images must live in `data/log-assets/` (png/jpg/gif/webp/svg; no `..` or absolute paths). They are served from `/log-assets/` with a sandboxing CSP and shown via `<img>`, so scripts in an SVG never run.
- **Safety:** all agent text is rendered with `textContent` or the markdown renderer, never `innerHTML`.
- **Operator:** can create, edit (title, kind, status, evidence, verdict, direction, tags, project, summary, parents as `3:evaluates@I2`, body, and structured fields as JSON under Advanced), delete and comment.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/log` | Entry summaries with parents (also applies pending agent blocks) |
| GET | `/api/log/protocol` | The documentation protocol markdown |
| POST | `/api/log` | Create |
| GET / PATCH / DELETE | `/api/log/<n>` | Full entry / update (send `rev`) / delete |
| POST / DELETE | `/api/log/<n>/comments[/<id>]` | Discussion |

## Private AI threads

`agent_chat.AgentStore` holds threads and messages in SQLite, unlocked by an operator key (cookie, `SameSite=Strict`). `agent_worker.py` is a separate service that claims queued jobs and runs the configured agent CLI (`copilot` by default, or Antigravity `agy` per thread or via `HUB_AGENT_BACKEND=agy`; Claude Code `claude` or Codex `codex` likewise; see [AGENT_BACKENDS.md](AGENT_BACKENDS.md) and [ANTIGRAVITY.md](ANTIGRAVITY.md)) per thread in its own process group, then posts the reply. A reply ending in `TASK_STATUS: DONE | NEEDS_INPUT | IN_PROGRESS` sets the thread state. Shared workspace content is never fed to agents.

### Adaptive workflows

Before a turn, `Coordinator.prepare_workflow` routes it with `workflow_router.route`, using the request, the thread's pick (`threads.workflow`), its state (`threads.workflow_state`) and any `/speckit-*` command. It then records a `workflow` event, which the UI shows as the turn badge. When `HUB_WORKFLOW_ROUTER=on`, or the user chose a mode explicitly, it also adds a short WORKFLOW block to the prompt. A thread bound to a spec runs with its own `SPECIFY_FEATURE_DIRECTORY` and `SPECIFY_FEATURE_NO_PERSIST=1`.

After the turn, `finish_workflow` reads the reply's `WORKFLOW-MODE:` and `WORKFLOW-SPEC:` lines. The agent may correct the mode in either direction above the mandatory floor, and spec paths must resolve inside the project. The result is stored as the new thread state.

`GET /api/agents/threads/:id/spec` serves the bound spec files read live from disk. Full design, flag, rollback and evaluation: [WORKFLOWS.md](WORKFLOWS.md).

### Waiters and wake-ups

A coordinator-owned watch lets an agent end its turn and be woken later at no model cost. Agents have two front doors onto the same engine (`watches.py`, `watches` and `runs` tables):

- **`hubctl.py` (mid-turn).** `run [--stall S] [--contains T] [--timeout S] -- CMD...` starts CMD detached in its own session with a log and exit-code file under `data/agents/runs/` and arms an exit watch; `watch timer|exit|file|log|stall|port ...`, `ls`, `kill RUN`. It authenticates with a per-turn `HUB_JOB_TOKEN` that works only for that thread while the turn is running (never the operator key).
- **`hub-watch` block (end of turn).** A fenced JSON block `{"watches": [...]}` in the final reply, with `TASK_STATUS: IN_PROGRESS`.

Kinds: `timer`, `exit` (PID, optional `status_file` and `log`; a non-zero code is reported as a crash), `file`, `log` (`contains` text), `stall` (no new output for N seconds), `port` (127.0.0.1 accepts connections). Limits: 5 per call, 10 active and 20 wake-ups per thread, 6 h default and 24 h maximum lifetime; identical watches are deduplicated. The coordinator checks watches on its 1 s tick; when one fires or expires it posts a `[Hub wake-up]` message with the reason and a redacted output tail and queues a job that resumes the same session. When a run's exit watch fires, its other watches are cancelled; a `TASK_STATUS: DONE` reply cancels leftovers; closed or archived threads are never woken. Watches survive coordinator restarts.

The chat shows each step (Run started, Waiting, Woke, Already waiting, ended without waking). The thread header shows "Waiting on N watches", a panel lists active runs and watches with a Cancel button, and `POST /api/agents/threads/<id>/watches/<n>/cancel` cancels one. Not implemented: cron schedules and URL health checks (use `timer` and `port`).
