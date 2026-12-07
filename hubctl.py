#!/usr/bin/env python3
"""Agent-side control for waiters and supervised runs (valid only during a hub agent turn).

Environment: HUB_JOB_TOKEN (scoped to the running turn) and HUB_AGENT_DIR (set by the hub).
"""

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_chat import AgentStore


def store():
    directory = os.environ.get("HUB_AGENT_DIR")
    if not directory or not os.environ.get("HUB_JOB_TOKEN"):
        raise ValueError("hubctl only works inside a hub agent turn (HUB_JOB_TOKEN is not set).")
    return AgentStore(directory)


def watch_spec(words, note, max_seconds):
    kinds = {"timer": ("seconds",), "exit": ("pid",), "file": ("path",), "log": ("path", "contains"),
             "stall": ("path", "seconds"), "port": ("port",)}
    if not words or words[0] not in kinds or len(words) - 1 != len(kinds[words[0]]):
        raise ValueError("usage: watch timer SECONDS | exit PID | file PATH | log PATH TEXT | stall PATH SECONDS | port PORT")
    spec = {"kind": words[0]}
    for name, value in zip(kinds[words[0]], words[1:]):
        spec[name] = float(value) if name == "seconds" else int(value) if name in ("pid", "port") else value
    if note:
        spec["note"] = note
    if max_seconds:
        spec["max_seconds"] = max_seconds
    return spec


def main(argv=None):
    parser = argparse.ArgumentParser(prog="hubctl", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="start a command detached, with a log, exit code and exit watch")
    run.add_argument("--stall", type=float, help="also wake if the log has no output for this many seconds")
    run.add_argument("--contains", help="also wake when this text appears in the log")
    run.add_argument("--timeout", type=float, help="give up waiting after this many seconds (max 86400)")
    run.add_argument("--note")
    run.add_argument("--cwd")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    watch = commands.add_parser("watch", help="arm a watch")
    watch.add_argument("--note")
    watch.add_argument("--max-seconds", type=float)
    watch.add_argument("words", nargs="+")
    commands.add_parser("ls", help="list this thread's runs and watches")
    kill = commands.add_parser("kill", help="stop a run started with hubctl run")
    kill.add_argument("run", type=int)
    args = parser.parse_args(argv)
    token = os.environ.get("HUB_JOB_TOKEN", "")
    try:
        hub = store()
        if args.command == "run":
            command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
            extra = []
            if args.stall:
                extra.append({"kind": "stall", "seconds": args.stall})
            if args.contains:
                extra.append({"kind": "log", "contains": args.contains})
            if args.note:
                extra = [{**spec, "note": args.note} for spec in extra]
            info = hub.ctl_run(token, command, cwd=args.cwd or os.getcwd(), extra=extra, max_seconds=args.timeout)
            print(f"Run #{info['run']} started (PID {info['pid']}). Log: {info['log']}\n"
                  "The hub will wake this thread when it exits, crashes or times out. End your turn now; do not poll.")
        elif args.command == "watch":
            count = hub.ctl_watch(token, [watch_spec(args.words, args.note, args.max_seconds)])
            print("Watch armed. End your turn now; do not poll." if count else
                  "No new watch was armed (duplicate, invalid or limit reached); see thread activity.")
        elif args.command == "kill":
            hub.ctl_kill(token, args.run)
            print(f"Run #{args.run} stopped.")
        else:
            print(json.dumps(hub.ctl_list(token), indent=2))
    except (ValueError, OSError) as error:
        print(f"hubctl: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
