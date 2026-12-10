#!/usr/bin/env bash
# Install Project Hub as systemd user services. Python 3.9+ standard library only.
#   ./install.sh                 dashboard only, localhost
#   ./install.sh --agents        also enable the private AI-thread coordinator (Copilot default)
#   ./install.sh --agents --backend=agy|claude|codex   default agent backend (--agy is a shortcut)
#   ./install.sh --lan           listen on all interfaces (no authentication on the workspace!)
#   ./install.sh --no-start      write units without starting them
#   ./install.sh --agents --no-skill   do not link the projecthub-presentation / hub-workflow skills into ~/.copilot/skills
#   ./install.sh --workflow=off|shadow|on|agent   workflow selection (default shadow: record routing, inject nothing;
#                                agent: the agent picks its own workflow, Direct first)
#   ./install.sh --guard=off|shadow|on   action guardrails (default shadow: record flagged actions, never block)
#   ./install.sh --governance    also link the Minimum Sufficient Process policy into ~/.copilot/instructions
#                                (applies to every Copilot session on this account, independent of the hub flag)
set -euo pipefail

agents=0 host=127.0.0.1 start=1 backend=copilot skill=1 workflow=shadow guard=shadow governance=0
for arg in "$@"; do
  case "$arg" in
    --agents) agents=1 ;;
    --agy|--antigravity) backend=agy ;;
    --backend=copilot) backend=copilot ;;
    --backend=agy|--backend=antigravity) backend=agy ;;
    --backend=claude|--backend=claude-code) backend=claude ;;
    --backend=codex) backend=codex ;;
    --lan) host=0.0.0.0 ;;
    --no-start) start=0 ;;
    --no-skill) skill=0 ;;
    --workflow=off|--workflow=shadow|--workflow=on|--workflow=agent) workflow=${arg#--workflow=} ;;
    --guard=off|--guard=shadow|--guard=on) guard=${arg#--guard=} ;;
    --governance) governance=1 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

dir=$(cd "$(dirname "$0")" && pwd)
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' \
  || { echo "Python 3.9 or newer is required." >&2; exit 1; }

# Hub agents load skills from the Copilot skills directory (symlinks, so updates apply).
link_into() {
  local parent="${COPILOT_HOME:-$HOME/.copilot}/$1" source="$2" target
  target="$parent/$(basename "$source")"
  mkdir -p "$parent"
  if [[ -e "$target" && ! -L "$target" ]]; then
    echo "Not linking $target: it exists and is not a symlink." >&2
    return 0
  fi
  ln -sfn "$source" "$target"
  echo "Linked: $target"
}
if (( agents && skill )); then
  link_into skills "$dir/skills/projecthub-presentation"
  link_into skills "$dir/workflows/skills/hub-workflow"
fi
if (( governance )); then
  link_into instructions "$dir/workflows/governance/minimum-sufficient-process.instructions.md"
fi

command -v systemctl >/dev/null \
  || { echo "systemd not found. Run it manually instead: python3 server.py" >&2; exit 1; }

units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$units" "$dir/logs"
render() {
  sed -e "s|@PROJECT_DIR@|$dir|g" -e "s|@HOME@|$HOME|g" -e "s|@HOST@|$host|g" -e "s|@BACKEND@|$backend|g" -e "s|@WORKFLOW@|$workflow|g" -e "s|@GUARD@|$guard|g" \
    "$dir/systemd/$1.service.in" > "$units/$1.service.tmp"
  rm -f "$units/$1.service"; mv "$units/$1.service.tmp" "$units/$1.service"
}
render project-hub
(( agents )) && render project-hub-agents
systemctl --user daemon-reload

if (( start )); then
  systemctl --user enable --now project-hub.service
  (( agents )) && systemctl --user enable --now project-hub-agents.service
  echo "Project Hub is running at http://127.0.0.1:8765/"
else
  echo "Units written to $units (not started)."
fi
