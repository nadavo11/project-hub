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

## 5. Security

The CLIs run **without approval prompts or sandboxing**, with your full user permissions, exactly like the Copilot and Antigravity backends. Only unlock agents on a machine and network you trust; see the Security section of the README.

## 6. Known limits

- Claude Code has no machine-readable model listing, so the model menu shows the three aliases. Pass a full model name through the CLI's own config if you need another.
- Codex model names come from its local cache; if absent the picker shows only "Default model".
- A first turn that created a session but failed before the hub noticed is resumed on the next turn, which is the intended behaviour.
- If a CLI changes its flags or event format, `make doctor` may still say `READY`. Run a test thread after upgrading the CLI.

## 7. Adding another backend

Add it to `BACKENDS`, `BACKEND_TITLES`, `BACKEND_ALIASES` and `BACKEND_ENV` in `agent_chat.py`, a command in `Coordinator.build_command` and an event handler in `agent_worker.py` (see `claude_event`), and the option lists in `static/agent-chat.js` and `static/projects.js`. Add a fake-CLI test in `test_agents.py` next to `ClaudeCodexBackendTests`.
