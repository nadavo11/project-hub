# Pairing Project Hub with Antigravity (`agy`) Agents

Project Hub supports **Google Antigravity CLI (`agy`)** alongside **GitHub Copilot CLI** (`copilot`) for private agent threads, per-project **Astra** orchestrators, **AI complete** tasks, and **AI add issue** triage flows.

GitHub Copilot remains the default backend so existing installations and workflows continue unchanged. You can use Antigravity either **per thread** (alongside Copilot with zero configuration) or as your **hub-wide default backend**.

---

## 1. Prerequisites & Verification (`make doctor`)

1. Install and authenticate the Antigravity CLI (`agy`), typically at `~/.local/bin/agy`:
   ```bash
   agy
   ```
2. Verify that Project Hub can discover your `agy` binary and available models via ACP:
   ```bash
   make doctor
   # or: python3 agent_worker.py --doctor
   ```
   Example output:
   ```text
   Project Hub Agent Doctor (default backend: copilot)
     - Copilot (copilot) *default*: READY
         binary: /home/you/.local/bin/copilot
         models: 18 available (default: claude-sonnet-5.5)
     - Antigravity (agy): READY
         binary: /home/you/.local/bin/agy
         models: 13 available (default: gemini-4-argon-medium)
   ```

---

## 2. Three Ways to Use Antigravity (`agy`)

### Option A: Per-Thread or Per-Project Pairing (No Config Change Needed)

Even when Project Hub runs with its default Copilot configuration, the coordinator can dispatch both Copilot and Antigravity threads in the same workspace:

- **In Agent Chat (`+ New`):**
  1. Open any chat channel, click **`+ New`**, and unlock with your operator key (`data/agents/operator.key`).
  2. In the **Agent backend** dropdown, choose **`Antigravity (agy)`**.
  3. The model selector automatically loads your Antigravity models (e.g. `Gemini 4 Argon (Medium)`, `Gemini 3.8 Flash (Low)`, `Claude Sonnet 5.5`).
  4. Click **Create thread**. All turns in that thread run via `agy` and resume the same persistent Antigravity conversation.
- **When Creating a Project Badge (`+ New badge…`):**
  1. Pick **`+ New badge…`** in any project selector.
  2. Under **Manager agent → Agent backend**, select **`Antigravity (agy)`**.
  3. The project's **Astra** manager thread (and any worker agents it spawns via `spawn-json`) will run on Antigravity.

### Option B: Run in Foreground with Antigravity as Default

To run the hub and coordinator in terminals with Antigravity as the default backend for all new threads, tasks (`AI complete`), and issues (`AI add issue`):

```bash
# Terminal 1: Web dashboard
HUB_AGENT_BACKEND=agy python3 server.py

# Terminal 2: Agent coordinator
HUB_AGENT_BACKEND=agy python3 agent_worker.py
# (or: python3 agent_worker.py --backend agy)
```

### Option C: Install as a Persistent `systemd` User Service for `agy`

To configure the user service units (`project-hub.service` and `project-hub-agents.service`) with `HUB_AGENT_BACKEND=agy`:

```bash
./install.sh --agents --agy
```

*(Running `./install.sh --agents` without `--agy` keeps GitHub Copilot as the default backend.)*

---

## 3. Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `HUB_AGENT_BACKEND` | `copilot` | Default backend for new threads, tasks, issues, and Astra (`copilot` or `agy` / `antigravity`). |
| `HUB_AGY` | `~/.local/bin/agy` (or `agy` in `$PATH`) | Path to the Antigravity CLI executable. |
| `HUB_COPILOT` | `~/.local/bin/copilot` | Path to the GitHub Copilot CLI executable. |
| `HUB_AGENT_WORKERS` | `3` | Concurrent agent jobs (1–16). |
| `HUB_AGENT_CWD` | `$HOME` | Default working directory when a thread is not paired with a project. |

---

## 4. How Antigravity Integration Works

1. **Model Discovery (`agent_chat.fetch_models`):**
   Queries `agy acp --stdio` via JSON-RPC (`initialize` → `session/new`) to retrieve `availableModels` and `currentModelId`, with a fallback to `agy models`. Model lists are cached per backend for 10 minutes.
2. **Non-Interactive Turn Execution (`agent_worker.Coordinator`):**
   - Writes the operator's prompt and project context to a mode-`0600` file inside an isolated per-turn directory (`data/agents/tmp/turn-*/request.txt`) so private prompts never appear in process arguments (`ps`).
   - Runs `agy` in its own process group inside the paired project's directory:
     ```bash
     agy --conversation <session_id> \
         --add-dir <turn_temp_dir> \
         -p "Read the authenticated operator request in .../request.txt using the file tool, then carry it out. Do not modify that request file." \
         --dangerously-skip-permissions \
         --disable-slash-commands \
         --output-format stream-json
     ```
   - Scrubs parent `ANTIGRAVITY_*` and `COPILOT_*` session environment variables so nested or background coordinator invocations never collide with an active CLI/IDE session.
3. **Session Binding & Multi-Turn Resume:**
   On the first turn of a thread, `agy` allocates a conversation UUID in its `init`/`result` event; `AgentStore.bind_session` records that UUID on the thread so all subsequent turns pass `--conversation <uuid>` and resume the exact conversation history.
   You can also resume any hub thread directly from your terminal:
   ```bash
   agy --conversation=<session_id>
   ```
4. **Live Activity Streaming:**
   `step_update` events from `agy --output-format stream-json` (`tool` `ACTIVE`/`DONE` and `agent_response` deltas) are normalized into Project Hub's activity timeline (`tool.execution_start`, `tool.execution_complete`, `assistant`), giving the same live **Thought process** view and **Stop** button behavior as Copilot threads.
