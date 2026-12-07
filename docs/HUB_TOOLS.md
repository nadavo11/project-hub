# ProjectHub agent tools (`hub_mcp.py`)

`hub_mcp.py` gives a hub agent thread typed tools for:
- the Research Log;
- projects and Atlas apps;
- persistent waits and background runs;
- operator notifications;
- GPU status;
- rich-reply validation.

It is a Python-stdlib **MCP server over stdio**: newline-delimited JSON-RPC 2.0 using MCP protocol `2025-06-18`. It also negotiates `2025-03-26` and `2024-11-05`. The same tools are available **from the shell**, without an MCP client.

```
python3 hub_mcp.py                              # MCP server on stdin/stdout
python3 hub_mcp.py tools                        # list tools (one line each)
python3 hub_mcp.py call <tool> '<json args>'    # run one tool; prints the text result
python3 hub_mcp.py call <tool> '<json args>' --json   # prints structuredContent as JSON
python3 hub_mcp.py call validate_components --markdown reply.md   # or `--markdown -` (stdin): sets the markdown argument
```
The CLI exit status is 0 on success, 1 when the tool returned an error, and 2 for usage errors.

## Registration and environment
The coordinator starts one server per agent thread. With ACP it is passed in `session/new` / `session/load`:
```json
{"mcpServers": [{"name": "projecthub", "command": "<sys.executable>", "args": ["<repo>/hub_mcp.py"],
  "env": [{"name": "HUB_THREAD_ID", "value": "12"}, {"name": "HUB_DATA_DIR", "value": "<data>"},
          {"name": "HUB_AGENT_DIR", "value": "<data>/agents"}]}]}
```
| Variable | Meaning |
| --- | --- |
| `HUB_THREAD_ID` | The private agent thread this server acts for. Without it, waits, runs and notify are refused. |
| `HUB_JOB_TOKEN` | Used only when `HUB_THREAD_ID` is unset, which is the CLI case inside a per-turn shell. The running job with this token identifies the thread. |
| `HUB_DATA_DIR` | Hub data directory: `log.json`, `log-assets/`, `projects.json`, `issues.json`. Default `<repo>/data`. |
| `HUB_AGENT_DIR` | Agent store directory (`agents.sqlite3`). Default `$HUB_DATA_DIR/agents`. It must already exist; the server never creates a store. |
| `HUB_AGENT_CWD` | Default cwd for `run_background` when the thread has no project directory (otherwise `$HOME`). |
| `HUB_MCP_DEBUG=1` | INFO logging to stderr. |

**Copilot policy note:** Copilot CLI organizations can enforce an *MCP registry* policy. Under it, a local server that is not in the
registry is skipped with "1 MCP server was blocked by policy: 'projecthub'". This happens both via `--additional-mcp-config` and via ACP
`mcpServers`, and was observed on this machine in Copilot CLI 1.0.121/1.0.122. In that case, agents use the CLI form above
(or `hubctl.py` / `hub-watch` blocks). It is the same code with the same semantics.

## Tools
| Tool | Arguments (`*` = required) | Semantics |
| --- | --- | --- |
| `log_search` | `query`, `kind`, `project`, `evidence`, `status`, `limit` ≤ 50 | Ranked word search over title (weight 5), tags (3), summary/direction (2) and blocks/body (1). `log#N` is looked up directly. Each result gives the number, title, kind, status, evidence, verdict, summary and `link` (`log#N`). |
| `log_get` | `number`*, `sections`, `max_body_chars` | Compact entry. Default sections: summary, contract, blocks, interventions, results (≤50 rows/table), limitations, next_steps, artifacts, prior_art, relations (parents/children with `log#N`), images (`log-asset:<rel>` refs and `/log-assets/<rel>` URLs). Optional sections: `diagrams`, `body`, `comments`. |
| `list_projects` | — | Projects (`projects.py` plus `projects.json`) merged with the Launcher's Atlas/web apps (state, URL when running, port). `kind` is project, app or project+app; `links` holds the hub route, `project:<id>` and the launch endpoint. |
| `hub_links` | `kind`* (log, thread, issue, todo, note, project, log-asset), `id`* | A verified canonical link: `markdown`, in-app `href`, `target` (for `links`/`metrics.href`, e.g. `log#12`, `project:<id>`), and `ref` for log assets. |
| `schedule_wakeup` | `seconds` (10–86400) **or** `at` (ISO, naive = local), `note` | Timer watch. |
| `wait_for_process` | `pid`*, `status_file`, `log`, `note`, `max_seconds` | Wakes when the PID exits (the exit code is read from `status_file`). |
| `wait_for_file` | `path`*, `note`, `max_seconds` | Wakes when the path exists. |
| `wait_for_log` | `path`*, `contains`*, `note`, `max_seconds` | Wakes when text containing `contains` is appended. Only text written after registration counts. |
| `wait_for_port` | `port`*, `note`, `max_seconds` | Wakes when 127.0.0.1:port accepts TCP. |
| `run_background` | `command`* (argv list), `cwd`, `note`, `wake_on_exit` [true], `stall_seconds` ≥ 30, `contains`, `max_seconds` | Same as `hubctl run`: detached (own session), `runs/<n>.log` and an exit-code file, plus an exit watch (a non-zero exit is reported as a crash) and optional stall/log watches. `wake_on_exit=false` cancels the exit watch. |
| `list_waits` | `finished_limit` ≤ 30 | Active watches (id, kind, expiry, note), recent outcomes, and runs. Works without a running turn. |
| `cancel_wait` | `id`* | Cancels one armed watch of this thread. |
| `stop_background` | `run`* | SIGTERM to the run's process group (`hubctl kill`). |
| `notify_user` | `title`*, `message`, `level` (info, success, warning, error) | Inserts a `notify` event for the running job. Its `text` is JSON `{title, message, level}`; `events.data` is filled too when that column exists. The UI shows a toast or browser notification. |
| `gpu_status` | — | `nvidia-smi` GPUs (index, name, utilization %, memory used/total MiB, temperature) and compute processes. Returns `available:false` with the reason when nvidia-smi is absent or broken. |
| `validate_components` | `markdown`* | Runs `rich_components.validate` on a reply draft and returns per-block errors and warnings. Returns an error if the validator module is unavailable. |

Results are MCP `CallToolResult`s: `content[0].text` is a concise text for the model, `structuredContent` holds the data,
and `isError: true` marks a failed call. A failed call never registers anything partially. Unknown arguments and type/range violations are
rejected before any side effect.

## Persistence semantics
- Waits and runs reuse the hub's **`watches` and `runs` tables** in `agents.sqlite3`, through `AgentStore.arm_specs` /
  `AgentStore.ctl_run`. That is exactly the code path behind `hubctl` and `hub-watch` blocks.
- The coordinator evaluates armed watches (`AgentStore.check_watches`, about once a second in the coordinator loop). When one fires, it enqueues a
  **wake-up turn on the same thread and session**, with the text `[Hub wake-up] Watch #N fired: … Your note: …`.
- Watches survive restarts of the agent, the MCP server and the coordinator.
- Every registration result states the **watch id, kind and ISO expiry**. Duplicate or over-limit requests return
  `isError` with the hub's reason, e.g. "Already waiting: watch #N". The agent must quote the ids it was given and never invent them.
- After registering, the agent ends its turn with `TASK_STATUS: IN_PROGRESS`. A final `TASK_STATUS: DONE` cancels the thread's
  armed watches, because the task is complete.

## Limits (from `watches.py`)
- At most 5 watches per call, 10 armed per thread and 20 wake-ups per thread.
- Default timeout 6 h, maximum 24 h; timer delay 10 s – 24 h; stall ≥ 30 s.
- `run_background` checks the armed-watch limit **before** starting the process.
- `log_search` returns ≤ 50 results. `log_get` returns ≤ 50 result rows per table, a body ≤ 60 000 characters (default 8000) and a Mermaid source ≤ 6000 characters.

## Security model
- **Thread scoping.** Every state-changing tool (waits, runs, cancel/stop, notify) requires a job with
  `thread = HUB_THREAD_ID AND status = 'running'`, which is the same rule `hubctl` enforces with `HUB_JOB_TOKEN`. Outside a running
  turn of *this* thread, the result is "no running turn, so nothing was registered". `cancel_wait` and `stop_background` only act on
  this thread's watches and runs.
- **No operator key.** The server never reads or needs the operator key. It does not call the hub HTTP API. It does not write to
  `log.json`; Research Log edits stay on the documented log API.
- **Stdout discipline.** The real stdout is reserved for JSON-RPC. `sys.stdout` is redirected to stderr at import, so stray prints
  cannot corrupt the protocol. Logs go to stderr.
- **Read-only research access.** The log is read through `LogStore`. Asset paths are resolved with `LogStore.asset_file`, which rejects traversal.
- **Commands.** `run_background` runs as the agent's Linux user, the same as the agent's own shell, using `clean_agent_env()`. It
  adds no privileges.
- `list_projects` imports `server.Launcher` lazily to read the app registry, and falls back to projects only if that import fails.

## Tests
`python3 -m unittest test_hub_mcp` covers:
- the protocol (negotiation, errors, parse errors);
- research tools;
- refusal without a running turn, and refusal for another thread's turn;
- an end-to-end timer wake through `check_watches` → `claim` on the same thread and session;
- at-time, list and cancel, plus a log watch firing;
- a `run_background` crash wake and `wake_on_exit`;
- notify events;
- GPU parsing, including absence;
- the validator;
- CLI token resolution.

All of these run against temporary stores.
