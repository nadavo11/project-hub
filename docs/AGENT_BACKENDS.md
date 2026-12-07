# Agent backends: Copilot, Antigravity, Claude Code, Codex

Project Hub runs each private agent thread by launching a command-line agent in the paired project's folder. Four CLIs are supported. **GitHub Copilot is the default**, so existing installs are unchanged.

| Backend id | CLI | Executable override | Resumes with | Model list |
| --- | --- | --- | --- | --- |
| `copilot` | [GitHub Copilot CLI](https://docs.github.com/copilot/concepts/agents/about-copilot-cli) | `HUB_COPILOT` | `copilot --resume=<id>` | live, from the CLI |
| `agy` | Google Antigravity CLI. See [ANTIGRAVITY.md](ANTIGRAVITY.md) | `HUB_AGY` | `agy --conversation=<id>` | live, from the CLI |
| `claude` | [Claude Code](https://docs.claude.com/en/docs/claude-code) | `HUB_CLAUDE` | `claude --resume <id>` | aliases `sonnet`, `opus`, `haiku` |
| `codex` | [OpenAI Codex CLI](https://github.com/openai/codex) | `HUB_CODEX` | `codex resume <id>` | read from Codex's own cache if present, otherwise the CLI default |

> **Verification status.** Copilot and Antigravity were run against the real CLIs. The Claude Code and Codex adapters follow those CLIs' documented headless modes and are covered by tests that use fake CLIs emitting the same event formats. They have **not** been run against the real binaries yet. Run `make doctor`, then try one thread, and report any flag mismatch for your installed version.

## 1. Install and sign in to a CLI

Do this once, as the same Linux user that runs the hub.

| Backend | Install | Sign in |
| --- | --- | --- |
| Copilot | follow the Copilot CLI docs | `copilot`, then `/login` |
| Antigravity | follow the Antigravity docs | run `agy` once |
| Claude Code | `npm install -g @anthropic-ai/claude-code` | run `claude` once and complete login (or set `ANTHROPIC_API_KEY`) |
| Codex | `npm install -g @openai/codex` | `codex login` (or set `OPENAI_API_KEY`) |

Make sure the executable is findable. The hub looks at the `HUB_*` variable first, then `PATH`, then `~/.local/bin/<name>`. The systemd unit's `PATH` is `~/.local/bin:~/.npm-global/bin:/usr/local/bin:/usr/bin:/bin`. If the CLI lives elsewhere (for example under `nvm`), set `HUB_CLAUDE` or `HUB_CODEX` to its absolute path.

## 2. Verify

```bash
make doctor        # or: python3 agent_worker.py --doctor [--json]
```

Each backend is shown as `READY`, `INSTALLED` or `MISSING`. For Claude Code and Codex the doctor also runs `claude auth status` / `codex login status` and tells you if you are not logged in. If your CLI version lacks that subcommand the check is skipped.

## 3. Choose where to use it

**Per thread or per project (no restart, can mix backends).** In a chat channel click **+ New**, unlock with the operator key from `data/agents/operator.key`, and pick the **Agent backend**. When creating a project badge, choose the backend under **Manager agent**. Astra's worker agents inherit their manager's backend.

**Hub-wide default** (new threads, AI complete, AI add issue):

```bash
HUB_AGENT_BACKEND=claude python3 server.py          # terminal 1
HUB_AGENT_BACKEND=claude python3 agent_worker.py    # terminal 2 (or --backend claude)
./install.sh --agents --backend=claude              # or as systemd services (claude | codex | agy | copilot)
```

## 4. What the hub runs

The prompt is written to a private `0600` file and the CLI is told to read it, so prompts never appear in `ps`. Each turn runs in its own process group, in the project's directory, with parent session variables removed (`CLAUDECODE`, `CODEX_THREAD_ID`, ...).

```text
claude -p "<read request.txt>" [--session-id <id> | --resume <id>] --add-dir <turn dir> \
       --dangerously-skip-permissions --output-format stream-json --verbose [--model M]
codex exec --json --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox [-m M] [resume <id>] "<read request.txt>"
```

- **Claude Code** gets the hub's thread id up front. The first turn uses `--session-id`; later turns use `--resume` once a session file exists under `~/.claude/projects/` (or `$CLAUDE_CONFIG_DIR`).
- **Codex** allocates its own thread id. The hub binds it to the thread from the `thread.started` event and passes it to `resume` on later turns (session files under `~/.codex/sessions/` or `$CODEX_HOME`).
- Tool calls and replies are normalised into the same activity timeline for every backend. A turn only succeeds if the CLI reports success and the session id matches.

### Copilot over ACP (default)

Copilot threads run on a long-lived `copilot --acp --no-auto-update --no-color` process per thread, speaking the [Agent Client Protocol](https://agentclientprotocol.com) (newline-delimited JSON-RPC over stdio, `acp_client.py`). One process serves many turns, which gives the hub:

- **Live streaming.** Reply text is stored as a draft while it streams. Tool calls are upserted per call id with input, output, diffs and duration. Thoughts, plans, subagents (attributed by agent id), context usage and per-turn tokens are recorded as structured events.
- **Session continuity.** A new thread is bound to the session id that Copilot creates. After a worker restart or crash, the next turn calls `session/load`; the history Copilot replays is not recorded again.
- **Stop.** The existing Stop button (and interrupt-and-send) sends `session/cancel`, which also kills the running shell command. If Copilot does not finish within `HUB_ACP_CANCEL_GRACE` seconds, the process group is killed and the next turn reloads the session.
- **Per-thread settings.** Model, mode (agent, plan or autopilot), reasoning effort and permission policy are applied through `session/set_config_option` at the start of each turn. Copilot's own allow-all is switched off, so every permission request reaches the hub's policy.
- **Slash commands.** Commands are classified in `COMMAND_SUPPORT` (`agent_chat.py`) as native, prompt or unsupported:
  - Prompt commands and skills are sent to Copilot verbatim.
  - Unsupported commands fail the turn with the stated reason.
  - Native commands are handled by hub controls.

Permission policies (thread setting `permission`):

| Policy | Behaviour |
| --- | --- |
| `allow-all` (default) | Every tool request is approved once by policy and recorded on the activity timeline. |
| `ask` | The request becomes a pending approval in the thread. The operator answers via `POST /api/agents/threads/<id>/approvals/<aid>`. Unanswered requests are rejected after `HUB_APPROVAL_TIMEOUT` seconds. |

Questions from Copilot (`elicitation/create`) become `question` approvals and are answered with a schema-checked form.

Copilot's startup and file notices (`Info: …`, `Warning: …`) are recorded as activity, never as reply text.

Copilot extensions are not allowed to launch (each thread would start its own copy) unless `HUB_ACP_EXTENSIONS=allow` is set.

Protocol traffic is logged, with the operator key and tokens redacted, to `<data>/agents/acp-logs/thread-<id>.log` (mode 0600, rotated at 4 MB).

| Variable | Default | Meaning |
| --- | --- | --- |
| `HUB_COPILOT_TRANSPORT` | `acp` | `cli` selects the previous one-process-per-turn `copilot -p` transport. |
| `HUB_ACP_IDLE_SECONDS` | 900 | An idle agent process is closed after this many seconds; the next turn reloads its session. |
| `HUB_ACP_MAX_HOSTS` | 6 | Maximum number of idle processes kept. Busy processes are never evicted. |
| `HUB_ACP_TIMEOUT` | 90 | Timeout for setup requests (`initialize`, `session/new`, `session/load`, settings). |
| `HUB_ACP_CANCEL_GRACE` | 10 | Seconds after `session/cancel` before the process is killed. |
| `HUB_APPROVAL_TIMEOUT` | 1800 | Seconds an `ask` approval or question waits before it expires. |
| `HUB_ACP_EXTENSIONS` | deny | Set to `allow` to let Copilot extensions launch. |
| `HUB_MCP` | 1 | Set to `0` to stop offering `hub_mcp.py` as an ACP MCP server. |
| `HUB_RICH_ROOTS` | none | Extra directories (separated by `os.pathsep`) that the thread file viewer may serve. |

Hub tools:
- Each agent process runs with these variables, so `python3 <hub>/hub_mcp.py call <tool> '<json>'` and `hubctl` work from the agent's shell:
  - `HUB_THREAD_ID`, `HUB_DATA_DIR` and `HUB_AGENT_DIR`;
  - `HUB_JOB_TOKEN`, a per-process token that is assigned to each running turn and is valid only while a turn runs.
- `hub_mcp.py` is also offered to Copilot through ACP `mcpServers`. Copilot organisation policy currently blocks MCP servers that are not in its registry. The hub records that once as a status line, and agents use the shell form described in `agent_presentation.md`.

The thread file viewer (`GET /api/agents/threads/<id>/file?path=`):
- Serves only files whose real path is inside the thread's project folder (`HUB_AGENT_CWD` or the home folder when the thread has no project), the log assets, the folder of any registered project (built-in and `projects.json` badges, because research artifacts often live in a sibling project), or `HUB_RICH_ROOTS`. `validate_components` checks file references against the same roots (`agent_chat.agent_file_roots`).
- Rejects hidden path components, hub storage, files over 25 MB, and any type other than csv, tsv, json, txt, md, html, svg and common image formats.
- Every response has a CSP. HTML and SVG are sandboxed (`sandbox allow-scripts`).

## 5. Security

The CLIs run **without approval prompts or sandboxing**, with your full user permissions, exactly like the Copilot and Antigravity backends. Only unlock agents on a machine and network you trust; see the Security section of the README.

## 6. Known limits

- Claude Code has no machine-readable model listing, so the model menu shows the three aliases. Pass a full model name through the CLI's own config if you need another.
- Codex model names come from its local cache; if absent the picker shows only "Default model".
- A first turn that created a session but failed before the hub noticed is resumed on the next turn, which is the intended behaviour.
- Copilot ACP:
  - Background work that Copilot keeps running after a turn ends is only visible on the next turn.
  - Subagent events depend on Copilot's vendor notifications (`github.com/copilot/sessionEvent`); older or newer CLIs may omit them.
  - Commands that change Copilot's global configuration (`/mcp`, `/plugin`, `/sandbox`) and `/share` are refused.
- If a CLI changes its flags or event format, `make doctor` may still say `READY`. Run a test thread after upgrading the CLI.

## 7. Adding another backend

Add it to `BACKENDS`, `BACKEND_TITLES`, `BACKEND_ALIASES` and `BACKEND_ENV` in `agent_chat.py`, a command in `Coordinator.build_command` and an event handler in `agent_worker.py` (see `claude_event`), and the option lists in `static/agent-chat.js` and `static/projects.js`. Add a fake-CLI test in `test_agents.py` next to `ClaudeCodexBackendTests`.
