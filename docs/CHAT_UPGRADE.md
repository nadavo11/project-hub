# ProjectHub Chat upgrade: native agent client with rich responses

Status: **implemented and verified end to end** against Copilot CLI 1.0.122 on a dev instance (branch `chat-upgrade`).
This document records the architecture, reuse decisions, the capability matrix and the acceptance results.

## Goal

Bring the private AI threads in ProjectHub Chat close to the functionality and ease of use of Claude's chat and
Claude Code:
- live tool calls, subagents, approvals, slash commands, models and context
- ChatGPT-style rich responses (diagrams, charts, images, sources)
- native access to the Research Log, projects and waits

All of this sits on top of the agent runtimes ProjectHub already uses.

## Key decisions

| # | Decision | Why | Alternatives rejected |
| --- | --- | --- | --- |
| D1 | **No Claude Code / Anthropic SDK.** Runtime = installed agent CLIs; Copilot CLI is driven through the **Agent Client Protocol** (`copilot --acp`). | Owner's decision: no Claude subscription. ACP is an open protocol with live tool calls, diffs, permissions, commands, models/modes, cancel, usage and session load. Copilot 1.0.121 implements it, and we verified each feature empirically. | Claude Agent SDK (needs Anthropic auth; its terms restrict subscription use in third-party clients) |
| D2 | **Stdlib Python ACP client**, one long-lived ACP process per active thread, idle-evicted. | Keeps the server dependency-free. ACP is newline-delimited JSON-RPC, so it is small to implement. A long-lived process gives mid-turn approvals and cancel. | `agent-client-protocol` PyPI (pydantic dependency); acpx/OpenClaw (Node ≥22/24, we have 18) |
| D3 | Old per-turn CLI path kept (`HUB_COPILOT_TRANSPORT=cli`); agy/claude/codex unchanged. | Do not break what works; instant rollback. | |
| D4 | **SSE** for browser updates with polling fallback. | Natural streaming with a stdlib `ThreadingHTTPServer`; the sqlite store remains the single source of truth, so a browser close or reconnect loses nothing. | WebSockets (no stdlib server support); AG-UI (pydantic/FastAPI stack, no benefit for one app) |
| D5 | **Rich components as typed JSON fenced blocks** in the reply markdown, validated against one schema (`static/rich-schema.json`) in the browser and in Python. | Backend-agnostic (works for every CLI), persisted with the message, and interleaves with prose. Validation gives graceful errors. Consistent with existing hub reply protocols (`log-json`, `hub-watch`). | MCP Apps `ui://` (needs a cross-origin sandbox proxy, still young); A2UI (Lit dependency graph, no single-file no-build renderer); assistant-ui (React) |
| D6 | **Reuse the Log tab's Mermaid-subset renderer** for chat diagrams; vendor **Plotly cartesian** (lazy) and **img-comparison-slider**. | Reuse before building; Mermaid is 5.7 MB; Plotly cartesian covers line/bar/scatter/heatmap/error bars. | Vega stack (3 bundles), Chart.js/uPlot (weak scientific features), Monaco (heavy) |
| D7 | **ProjectHub MCP server** (`hub_mcp.py`, stdlib), registered per ACP session: Research Log search/read, projects/links, persistent waits/wakeups/background runs, notifications, GPU status, component validation. | Agents get typed tools instead of prompt-only conventions. Waits reuse the existing persistent `watches`/`runs` machinery, which already survives browser and server restarts. | Re-implementing a scheduler; relying on Copilot `/every`/`/after` (process-lifetime only) |
| D8 | Alignment = short always-on `agent_presentation.md` + `projecthub-presentation` skill + server/browser validation. | Context-cheap; detailed schemas load only when needed. | Large always-on prompt |
| D9 | Research Log: **no node** (engineering work, category C under the protocol). | The Log records scientific contributions; this is infrastructure. | |

## Open-source reuse report

| Project | Licence | Used for |
| --- | --- | --- |
| Agent Client Protocol spec | Apache-2.0 | Runtime protocol (implemented in stdlib) |
| OpenClaw (`ui/src/pages/chat/tool-stream.ts`, `chat-activity-operations.ts`, cron store) | MIT | Patterns: live tool entries keyed by call id, grouping routine activity vs. approvals/subagents, persistent job tables |
| acp-ui (`PermissionDialog.vue`, `CommandPalette.vue`) | MIT | Patterns: permission card and command palette UX |
| Vibe Kanban ACP normaliser (`normalize_logs.rs`) | Apache-2.0 | Patterns: ACP event normalisation (plans, diffs, commands) |
| Plotly.js cartesian 4.3.1 | MIT | Charts (vendored) |
| img-comparison-slider 8.0.7 | MIT | Before/after image comparison (vendored) |
| CloudCLI, opcode | AGPL-3.0 | UX reference only; no code copied |


## Architecture

```mermaid
flowchart LR
  UI[Browser: agent-chat.js + rich.js] -- SSE stream / REST --> S[server.py]
  S -- sqlite events, approvals, config --> DB[(agents.sqlite3)]
  W[agent_worker.py coordinator] --> DB
  W -- JSON-RPC over stdio --> H[copilot --acp host per thread]
  H -- shell --> T[hub_mcp.py call / hubctl]
  T --> DB
  W -- watches fire --> W
```

- **Runtime.** `acp_client.py` speaks ACP to a long-lived `copilot --acp` per active thread (idle-evicted, LRU-capped).
  Each ACP update is normalised into one event row: tool calls (kind, title, args, output, diffs, locations, status,
  timing, originating agent), assistant text, usage, commands, config and subagents. Copilot sessions are the same
  ones `copilot --resume` uses.
- **Store.** The existing sqlite store is extended additively: event `call_id`/`agent`/`parent`/`status`/`data`/`updated`,
  thread config snapshot, approvals. Every update stamps a per-thread strictly increasing cursor, so the SSE stream and
  `?since=` reconnects never skip or duplicate a row.
- **Browser.** SSE with cursor resume and a polling fallback renders the following from real events only:
  - a streaming draft;
  - grouped tool cards;
  - nested subagents;
  - approval and question cards;
  - the command palette, session selectors, context meter and waits panel.

  There are no simulated progress bars.
- **Autonomy.** Waits (timer, process exit, file, log line, port, stall) and background runs are persistent rows the
  worker checks without a model. When one fires, the same thread wakes with the evidence. Waits survive browser
  close and worker or server restarts.
- **Tools.** `hub_mcp.py` is an MCP server. The org's Copilot policy blocks non-registry MCP servers, so agents call the
  same tools through the shell (`python3 hub_mcp.py call <tool> '<json>'`). The ACP host gives each thread's process
  the hub environment and a turn-scoped token.
- **Rich responses.** Agents write fenced JSON blocks (`chart`, `metrics`, `table`, `images`, `compare`, `overlay`,
  `sources`, `links`, `artifact`, `callout`, `tabs`, `details`, `figure`, `demo`, `correspondences`, `scene3d`, `map`)
  and ```` ```mermaid ```` (all diagram types). The same renderer serves Chat, Notes, Issues and Log reports.
  - `static/rich-schema.json` is the single schema for browser and Python validation. Malformed blocks show an error
    card with the raw spec.
  - Files are served only from project folders, log assets and `HUB_RICH_ROOTS`, with realpath containment, no
    dotfiles, an extension allowlist and a CSP sandbox. Artifacts open in a sandboxed iframe without same-origin.
- **Alignment.** `agent_presentation.md` (always on, about 55 lines) maps question types to required components and
  requires Log lookup, citation and validation. The `projecthub-presentation` skill holds the full schemas and examples.

## Capability matrix (Claude Code → ProjectHub on Copilot ACP)

| Claude Code capability | ProjectHub implementation | Status |
| --- | --- | --- |
| Native conversation, streaming | ACP `session/prompt` + SSE draft | Verified (R1) |
| Session history & resumption | ACP `session/load` of the bound Copilot session after worker restart | Verified (R2) |
| CLI interoperability | Same session id usable with `copilot --resume` | Partial (R3): only while the hub host is idle; terminal turns are not mirrored into the hub transcript |
| Slash command discovery | `available_commands_update` + skills + hub commands, classified native/prompt/unsupported | Verified (R4) |
| Custom commands & skills | Sent verbatim as prompts (ACP semantics) | Verified (R4) |
| Model selection | Session selector → `session/set_config_option` | Verified (R5) |
| Mode (agent/plan/autopilot), reasoning effort | Selectors from the advertised options | Verified (R5) |
| Context usage | `usage_update` → header meter; `/context` | Verified (R4/R5) |
| Interrupt / interrupt & send | `session/cancel`, process-group kill after grace | Verified (R6) |
| Permission requests | Per-thread `allow-all` / `ask`; approval cards with the runtime's options | Verified (R7) |
| Question / form elicitation | Question card rendered from JSON schema | UI tested with seeded data; not observed from Copilot |
| Tool execution visibility | Tool cards: args, output, diff, locations, duration, errors, agent | Verified (V1–V3, V5) |
| Background subagents | Nested cards with instructions, tool calls, result | Verified (V4) |
| Conversation branching / fork | — | Unsupported by runtime (Copilot ACP advertises no fork) |
| Compact | `/compact` passed to the runtime | Prompt command |
| Memory / instructions | `/memory`, repo instructions, skills | Prompt command; existing config preserved (R8) |
| `/loop`, `/every`, `/after` | Hub waits (`schedule_wakeup`, `wait_for_*`) instead | Copilot's are process-scoped → marked unsupported in the palette |
| `/cwd`, `/add-dir`, `/mcp`, `/plugin`, `/sandbox`, `/remote`, `/share` | — | Unsupported in the hub, shown disabled with the reason |
| Background jobs, yields, timers | `run_background`, `wait_for_process/file/log/port`, `schedule_wakeup`, `list_waits`, `cancel_wait` | Verified (A1–A5, A7) |
| Browser close/reopen | SSE cursor resume | Verified (A6) |
| Notifications | `notify_user` → toast + browser notification | UI tested; tool tested |
| GPU status | `gpu_status` (nvidia-smi) | Implemented; on this host nvidia-smi currently fails (driver mismatch) and the tool reports it |

## Acceptance report

Real Copilot CLI over ACP, real browser (Chrome via Playwright, 1440×900) and a dev instance on a copy of the hub data.
Evidence: session artifacts `files/e2e/ACCEPTANCE.md`, `BEHAVIOR.md`, `BEHAVIOR-v2.md` and their screenshots.

| Area | Result |
| --- | --- |
| Runtime R1–R8 | 7 pass, R3 partial (see matrix) |
| Execution visibility V1–V5 | 5 pass |
| Autonomous A1–A7 | 7 pass |
| Rich communication C1–C8 | 8 pass. C5 (overlay of artifacts in another project folder) was partial and is fixed by serving all registered project folders |
| Behavioural alignment | v1 partial: no fabricated data and plain answers to simple questions, but rich components were under-used. After the guide revision: results get `metrics` + table, failures get a `callout` + real image, progress overviews get `metrics` + `links` to the Log entries, and Log citations appear in every reply; plain questions stay plain |
| Regression | All unit and browser suites green (`make test`, `make test-ui`). Log tab diagrams pixel-identical before/after. Old threads from a copy of the live DB migrate and render |

Bugs found by independent review and the live run, each fixed with a test:
- an event-cursor race that could skip a reply segment;
- the busy-host handoff between turns;
- the ACP reader dying on a malformed frame;
- history paging after live updates;
- replayed notifications;
- non-zero shell exits shown as completed;
- `Info:` notices leaking into replies.

## Limitations

- **Hub tools are not native MCP tools for Copilot.** The organisation policy blocks local MCP servers, so agents use
  the shell form. The tools still work, but they appear as shell calls, which the UI labels as hub tools.
- **Copilot owns the session while its hub host is alive.** `copilot --resume` from a terminal works once the host
  idles out (`HUB_ACP_IDLE_SECONDS`).
- **Missing runtime features.**
  - No fork/branching.
  - A denied permission ends Copilot's turn.
  - Work Copilot continues after a turn ends shows up on the next turn.
- **Other backends.** Claude, Codex and Antigravity threads keep the previous per-turn transport: no live approvals,
  palette or config.
- **Offline visuals.** `map` never fetches tiles (local images and vector layers only). Non-flowchart Mermaid loads the
  vendored library (`static/vendor/mermaid`, ≈5.7 MB) on first use; `scene3d` loads vendored three.js
  (`static/vendor/three`) and keeps at most 6 live WebGL contexts.
- **Theme.** The app is dark-only.

## Rollback

`HUB_COPILOT_TRANSPORT=cli` restores the previous Copilot path without code changes. The schema changes are additive;
older code ignores the new columns.
