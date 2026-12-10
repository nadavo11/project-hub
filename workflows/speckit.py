#!/usr/bin/env python3
"""Install, inspect, upgrade and roll back the pinned vanilla Spec Kit (+ ProjectHub extensions) in a project.

    python3 workflows/speckit.py install-cli            # uv tool install specify-cli @ the pinned tag
    python3 workflows/speckit.py init <project-dir>     # specify init (copilot skills) + bug + research extensions
    python3 workflows/speckit.py status <project-dir>
    python3 workflows/speckit.py upgrade <project-dir> [--version X.Y.Z]
    python3 workflows/speckit.py rollback <project-dir> # remove everything Spec Kit added (keeps specs/)

Spec Kit itself is never modified: ProjectHub only adds the namespaced `research` extension and sets the
feature numbering to timestamps so that parallel agents cannot collide on sequential numbers.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SPECKIT_VERSION = "1.5.0"
SPECKIT_REPO = "https://github.com/github/spec-kit.git"
HERE = Path(__file__).resolve().parent
RESEARCH_EXTENSION = HERE / "speckit-research"
UPSTREAM_EXTENSIONS = ("bug",)
CONSTITUTION_MARK = "<!-- projecthub:governance -->"
CONSTITUTION = f"""
{CONSTITUTION_MARK}
## ProjectHub governance (Minimum Sufficient Process)

This constitution defers to the canonical ProjectHub guidelines instead of duplicating them:

- Workflow selection and process proportionality: `workflows/governance/minimum-sufficient-process.instructions.md`
  in the ProjectHub repository (installed globally as a Copilot instruction).
- Research documentation: the ProjectHub Research Log protocol (`docs/RESEARCH_LOG_PROTOCOL.md`).

Principles that every specification, plan and research protocol in this repository must respect:

1. **Minimum sufficient process.** Use the lightest workflow that controls the task's risk; routine work does not
   need a specification, and a specification must not be created merely because a command exists.
2. **Evidence over assertion.** Results are reported exactly as measured, with their protocol; negative and
   inconclusive results are valid outcomes. Success criteria are never changed after results are seen.
3. **Isolation.** Each agent works in its own feature directory (`SPECIFY_FEATURE_DIRECTORY`); never write
   `.specify/feature.json` or edit another feature's artifacts.
4. **Mandatory review** before destructive operations, data migrations, security changes, public API changes,
   methodology changes and large compute commitments.
"""
# Paths Spec Kit creates; rollback removes only these (never specs/ or user files).
MANAGED = (".specify", ".github/skills/speckit-*")


def which_specify():
    found = shutil.which("specify") or str(Path.home() / ".local/bin/specify")
    return found if Path(found).exists() else None


def run(cmd, cwd=None, check=True):
    env = {**os.environ, "SPECIFY_FEATURE_NO_PERSIST": "1"}
    proc = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if check and proc.returncode:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(cmd)}")
    return proc


def cli_version(specify):
    out = run([specify, "version"], check=False).stdout + run([specify, "--version"], check=False).stdout
    for token in out.replace("v", " ").split():
        if token.count(".") == 2 and token.replace(".", "").isdigit():
            return token
    return ""


def install_cli(version=SPECKIT_VERSION):
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    if not Path(uv).exists():
        raise SystemExit("uv is required: https://docs.astral.sh/uv/ (curl -LsSf https://astral.sh/uv/install.sh | sh)")
    run([uv, "tool", "install", "--force", "specify-cli", "--from", f"git+{SPECKIT_REPO}@v{version}"])
    print(f"specify-cli {version} installed")


def require_cli(version=SPECKIT_VERSION):
    specify = which_specify()
    if not specify:
        raise SystemExit(f"specify not found; run: python3 {Path(__file__).name} install-cli")
    found = cli_version(specify)
    if found and found != version:
        raise SystemExit(f"specify {found} installed, pinned {version}; run install-cli (or upgrade --version {found})")
    return specify


def set_timestamp_numbering(project):
    path = project / ".specify/init-options.json"
    options = json.loads(path.read_text()) if path.exists() else {}
    options["feature_numbering"] = "timestamp"
    path.write_text(json.dumps(options, indent=2) + "\n")


def seed_constitution(project):
    path = project / ".specify/memory/constitution.md"
    text = path.read_text() if path.exists() else "# Constitution\n"
    if CONSTITUTION_MARK not in text:
        path.write_text(text.rstrip() + "\n" + CONSTITUTION)


def install_extensions(specify, project):
    listed = run([specify, "extension", "list"], cwd=project, check=False).stdout
    for ext in UPSTREAM_EXTENSIONS:
        if f" {ext} " not in f" {listed} " and not (project / f".specify/extensions/{ext}").exists():
            run([specify, "extension", "add", ext], cwd=project)
    if (project / ".specify/extensions/research").exists():
        run([specify, "extension", "remove", "research", "--force"], cwd=project, check=False)
    run([specify, "extension", "add", "--dev", str(RESEARCH_EXTENSION)], cwd=project)


def init(project, version=SPECKIT_VERSION):
    project = Path(project).resolve()
    specify = require_cli(version)
    if (project / ".specify").exists():
        print(f"{project}: Spec Kit already initialised; refreshing extensions and settings only")
    else:
        run([specify, "init", "--here", "--force", "--non-interactive", "--integration", "copilot",
             "--script", "sh", "--ignore-agent-tools"], cwd=project)
    set_timestamp_numbering(project)
    seed_constitution(project)
    install_extensions(specify, project)
    (project / "specs").mkdir(exist_ok=True)
    print(json.dumps(status(project), indent=1))


def status(project):
    project = Path(project).resolve()
    skills = sorted(p.name for p in (project / ".github/skills").glob("speckit-*")) \
        if (project / ".github/skills").exists() else []
    options = project / ".specify/init-options.json"
    integration = project / ".specify/integration.json"
    specs = sorted(p.name for p in (project / "specs").iterdir() if p.is_dir()) if (project / "specs").is_dir() else []
    return {
        "project": str(project),
        "initialised": (project / ".specify").is_dir(),
        "pinned_version": SPECKIT_VERSION,
        "cli": which_specify(),
        "cli_version": cli_version(which_specify()) if which_specify() else "",
        "integration": json.loads(integration.read_text()) if integration.exists() else None,
        "options": json.loads(options.read_text()) if options.exists() else None,
        "extensions": sorted(p.name for p in (project / ".specify/extensions").iterdir()
                             if p.is_dir() and not p.name.startswith(".")) if (project / ".specify/extensions").is_dir() else [],
        "skills": skills,
        "features": specs,
    }


def upgrade(project, version):
    install_cli(version)
    specify = require_cli(version)
    project = Path(project).resolve()
    run([specify, "integration", "upgrade", "copilot", "--force"], cwd=project, check=False)
    set_timestamp_numbering(project)
    seed_constitution(project)
    install_extensions(specify, project)
    print(json.dumps(status(project), indent=1))
    if version != SPECKIT_VERSION:
        print(f"note: update SPECKIT_VERSION in {__file__} to {version} once verified")


def rollback(project):
    project = Path(project).resolve()
    removed = []
    for pattern in MANAGED:
        for path in project.glob(pattern):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
            removed.append(str(path.relative_to(project)))
    print(json.dumps({"removed": removed, "kept": "specs/ (feature artifacts are user data)"}, indent=1))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("install-cli").add_argument("--version", default=SPECKIT_VERSION)
    for name in ("init", "status", "rollback"):
        sub.add_parser(name).add_argument("project")
    up = sub.add_parser("upgrade")
    up.add_argument("project")
    up.add_argument("--version", default=SPECKIT_VERSION)
    args = parser.parse_args(argv)
    if args.cmd == "install-cli":
        install_cli(args.version)
    elif args.cmd == "init":
        init(args.project)
    elif args.cmd == "status":
        print(json.dumps(status(args.project), indent=1))
    elif args.cmd == "upgrade":
        upgrade(args.project, args.version)
    else:
        rollback(args.project)
    return 0


if __name__ == "__main__":
    sys.exit(main())
