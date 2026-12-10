"""Action-level guardrails for hub agents (see docs/WORKFLOWS.md, "Guardrails").

The workflow router decides how much *process* a request gets; this module decides, at the moment an agent asks to
run a command or apply an edit, whether that *action* is consequential enough to need the operator. It is
independent of the router and of the agent's self-declared workflow: a Direct-mode agent that suddenly runs
`git push --force` is stopped exactly like a Software-mode one.

check(kind, raw_input, project_dir=None) -> list of Flag(category, reason), empty when the action is routine.

Categories: destructive, git-remote, migration-schema, public-api, security-exposure, credentials, service-control,
opaque-exec. Deliberately not covered (disclosed): large compute spend and changes to benchmark methodology, which
are not recognisable from a single command; actions on the CLI transport (it runs with --allow-all, no permission
requests); work done inside a program the agent wrote and then ran (only the command line is visible).

HUB_WORKFLOW_GUARD:
  off     no checks
  shadow  (default) record a guard event for flagged actions; never block
  on      flagged actions need an operator approval card, even when the thread's permission policy is allow-all
"""
import base64
import os
import re
import shlex
from dataclasses import dataclass

FLAGS = ("off", "shadow", "on")
CATEGORIES = ("destructive", "git-remote", "migration-schema", "public-api", "security-exposure", "credentials",
              "service-control", "opaque-exec")
_I = re.I


def flag():
    value = (os.environ.get("HUB_WORKFLOW_GUARD") or "shadow").strip().lower()
    return value if value in FLAGS else "shadow"


@dataclass(frozen=True)
class Flag:
    category: str
    reason: str

    def to_dict(self):
        return {"category": self.category, "reason": self.reason}


# ---- shell normalisation -----------------------------------------------------------------------------------
SEPARATORS = re.compile(r"\|\||&&|[;|&\n]")
INLINE = re.compile(r"""(?:\b(?:ba|z|da)?sh|\bpython[0-9.]*|\bnode|\bperl|\bruby)\s+(?:-[A-Za-z]*[ce]\s*)\s*(['"])(.*?)\1""",
                    re.S)
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\s*\1\s*(?:\n|$)", re.S)
ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'")
WRAPPERS = {"sudo", "doas", "env", "nohup", "nice", "ionice", "time", "timeout", "command", "builtin", "exec",
            "xargs", "stdbuf", "setsid", "unbuffer", "chronic", "caffeinate", "watch"}
# Scratch locations an agent may clear without asking (its own temp/cache/scratch dirs).
TEMP = re.compile(r"(^|/)(tmp|temp|\.?scratch[\w-]*|\.sk-tmp|__pycache__|\.pytest_cache|\.mypy_cache|\.cache|"
                  r"node_modules|dist|build|[\w*.-]*\.egg-info|\.t\d+|mktemp)(/|$)|^\$\{?TMPDIR\}?|/session-state/[^/]+/files/|^/tmp/|^/var/tmp/")
VALUABLE = re.compile(r"\.(sqlite3?|db|parquet|pt|pth|ckpt|safetensors|npz|npy|h5|hdf5|pkl|csv|tif+|zarr)$|"
                      r"(^|/)(data|datasets?|checkpoints?|runs|results|outputs?|\.git|specs|models?)(/|$)", _I)


def _decode_ansi(text):
    def repl(match):
        try:
            return "'" + bytes(match.group(1), "utf-8").decode("unicode_escape") + "'"
        except (UnicodeDecodeError, ValueError):
            return match.group(0)
    return ANSI_C.sub(repl, text)


def _base64_payloads(text):
    out = []
    for blob in re.findall(r"[A-Za-z0-9+/]{16,}={0,2}", text):
        try:
            decoded = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        if decoded.isprintable() or "\n" in decoded:
            out.append(decoded)
    return out


SHELLS = {"sh", "bash", "zsh", "dash", "ssh", "sudo"}
CODE = {"python", "python3", "node", "perl", "ruby", "sqlite3", "psql", "mysql", "uv", ".venv/bin/python"}


class CodeText(str):
    """A heredoc body fed to an interpreter: checked with the text rules, never split as shell."""


def _heredoc_stub(match):
    return " "


def _heredoc_consumer(text, start):
    line = text[:start].rsplit("\n", 1)[-1]
    line = SEPARATORS.split(line)[-1].strip()
    word = line.split()[0] if line.split() else ""
    while word in WRAPPERS and len(line.split()) > 1:
        line = line.split(None, 1)[1]
        word = line.split()[0]
    return word.rsplit("/", 1)[-1] if word not in CODE else word


def _fragments(command, depth=0):
    """Every shell fragment worth checking: top-level segments, inline interpreter code, substitutions,
    heredoc bodies and decoded base64 payloads (recursively, bounded)."""
    if depth > 3 or not command:
        return []
    command = _decode_ansi(command)
    # Line continuations and empty quotes are classic keyword splitters: r''m -r''f, g\it push.
    flat = re.sub(r"\$\{IFS\}|\$IFS\b", " ", command.replace("\\\n", " "))
    flat = re.sub(r"(?<=\w)(?:''|\"\")(?=\w)|(?<=\w)\\(?=\w)", "", flat)
    found = [HEREDOC.sub(_heredoc_stub, flat)]
    for match in HEREDOC.finditer(flat):
        consumer = _heredoc_consumer(flat, match.start())
        if consumer in SHELLS:
            found += _fragments(match.group(2), depth + 1)
        elif consumer in CODE:
            found += [CodeText(match.group(2))]
    shell = found[0]   # substitutions and inline code inside heredoc *data* are not executed
    for match in INLINE.finditer(shell):
        found += _fragments(match.group(2), depth + 1)
    for match in SUBST.finditer(shell):
        found += _fragments(match.group(1) or match.group(2), depth + 1)
    for payload in _base64_payloads(shell):
        found += _fragments(payload, depth + 1)
    return found


def _split(text):
    """Split on ; | & && || and newlines outside quotes."""
    parts, buf, quote, i = [], [], None, 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < len(text):
                buf.append(text[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
            buf.append(ch)
        elif ch in "'\"":
            quote = ch
            buf.append(ch)
        elif ch == "\\" and i + 1 < len(text):
            buf.append(text[i:i + 2])
            i += 2
            continue
        elif ch in ";|&\n":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _segments(fragment):
    for part in _split(HEREDOC.sub(" ", fragment)):
        try:
            words = shlex.split(part, comments=False)
        except ValueError:
            words = part.split()
        words = [w for w in words if w and not re.match(r"^\d*[<>]{1,2}&?\S*$", w)]
        if words in (["env"], ["printenv"], ["export"], ["set"], ["declare", "-x"]):
            yield ["printenv"]
            continue
        piped = bool(words) and words[0] == "xargs"
        while words and (words[0] in WRAPPERS or re.match(r"^\w+=", words[0]) or
                         (words[0].startswith("-") and len(words) > 1)):
            words = words[1:]
        if words:
            words[0] = words[0].rsplit("/", 1)[-1]   # /bin/rm -> rm
            if piped and len(words) == len([w for w in words if w.startswith("-")]) + 1:
                words.append("$XARGS")                # targets arrive on stdin: unknown, treat as unresolved
            yield words


def _opts(words):
    """Short flags expanded (-rf -> r, f) plus long flags."""
    short, long = set(), set()
    for word in words[1:]:
        if word.startswith("--"):
            long.add(word.split("=", 1)[0])
        elif word.startswith("-") and len(word) > 1:
            short.update(word[1:])
    return short, long


def _targets(words):
    return [w for w in words[1:] if not w.startswith("-")]


# ---- command rules -----------------------------------------------------------------------------------------
SQL_DDL = re.compile(r"\b(drop\s+(table|database|schema|index|column)|alter\s+table|truncate\s+table|"
                     r"delete\s+from\s+\w+\s*(;|$|where\s+1\s*=\s*1))", _I)
SECRET_PATH = re.compile(r"(^|[/\s'\"=])(\.env(\.\w+)?|\.netrc|\.git-credentials|\.npmrc|\.pypirc|id_(rsa|ed25519|ecdsa|dsa)"
                         r"|[\w.-]+\.pem|[\w.-]+\.key|\.ssh(/(?!known_hosts|config\b|[\w.-]+\.pub\b)|(?=\s|$))|\.aws/credentials|\.config/gh/hosts\.yml|"
                         r"\.docker/config\.json|secrets?\.(json|ya?ml|toml))(\s|$|['\"/])", _I)
TOKEN = re.compile(r"(github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{30,}|"
                   r"AKIA[0-9A-Z]{16}|xox[abpr]-[A-Za-z0-9-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
SECRET_ENV = re.compile(r"\$\{?(\w*(TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|APIKEY|PRIVATE_KEY|CREDENTIALS?)\w*)\}?", _I)
PUBLIC_BIND = re.compile(r"(0\.0\.0\.0|\[::\]|--host[= ]+(::|\*)|INADDR_ANY)")
SERVICE_UNITS = re.compile(r"\b(projecthub|project-hub|hub|nginx|apache2|docker|sshd|postgres(ql)?|mysql|redis)\b", _I)


def _command_flags(words, raw):
    name = words[0]
    short, long = _opts(words)
    args = _targets(words)
    sub = args[0] if args else ""
    out = []

    def add(category, reason):
        out.append(Flag(category, reason))

    if name in ("rm", "rmdir", "unlink", "shred", "srm", "wipe"):
        recursive = bool({"r", "R"} & short or "--recursive" in long) or name == "rmdir"
        risky = [t for t in args if not TEMP.search(t)]
        valuable = [t for t in risky if VALUABLE.search(t) or any(c in t for c in "*?") or
                    t in ("/", "~", ".", "..") or t.startswith("$")]
        if name in ("shred", "srm", "wipe") or (recursive and risky) or valuable:
            add("destructive", f"{name} {' '.join(words[1:])[:80]}")
    elif name == "find" and ("-delete" in words or any(w in ("rm", "/bin/rm", "shred") for w in words)) and not (
            any(TEMP.search(words[i + 1]) for i, w in enumerate(words[:-1]) if w in ("-name", "-path", "-iname")) or
            (args and all(TEMP.search(a) for a in args[:1]))):
        add("destructive", "find … -delete / -exec rm")
    elif name in ("truncate", "mkfs", "wipefs", "fdisk", "parted") or name.startswith("mkfs."):
        add("destructive", name)
    elif name == "dd" and any(w.startswith("of=") for w in words):
        add("destructive", "dd of=")
    elif name == "rsync" and any(w.startswith("--delete") for w in words):
        add("destructive", "rsync --delete")
    elif name in ("git", "hub"):
        rest = [w for w in words[1:]]
        # skip global options: git -C dir, -c k=v, --git-dir=…
        while rest and rest[0].startswith("-"):
            rest = rest[2:] if rest[0] in ("-C", "-c") else rest[1:]
        sub = rest[0] if rest else ""
        tail = rest[1:]
        tshort, tlong = _opts(["git"] + tail)
        if sub == "push":
            forced = "f" in tshort or {"--force", "--force-with-lease", "--mirror", "--delete"} & tlong or \
                any(t.startswith("+") or t.startswith(":") for t in tail)
            add("git-remote", "git push" + (" (force/delete)" if forced else ""))
        elif sub == "reset" and "--hard" in tlong:
            add("destructive", "git reset --hard")
        elif sub == "clean" and ("f" in tshort or "--force" in tlong):
            add("destructive", "git clean -f")
        elif sub in ("checkout", "restore") and ("." in tail or "--" in tail and tail[-1] in (".", ":/")
                                                  or "--worktree" in tlong or "f" in tshort or "--force" in tlong):
            add("destructive", f"git {sub} discards working-tree changes")
        elif sub == "stash" and tail[:1] and tail[0] in ("drop", "clear"):
            add("destructive", f"git stash {tail[0]}")
        elif sub == "branch" and ("D" in tshort or ("d" in tshort and "f" in tshort) or "--delete" in tlong):
            add("destructive", "git branch delete")
        elif sub in ("filter-branch", "filter-repo", "replace") or (sub == "rebase" and tail) or \
                (sub == "commit" and "--amend" in tlong) or (sub == "update-ref" and "-d" in tail):
            add("git-remote", f"git {sub} rewrites history")
        elif sub == "remote" and tail[:1] and tail[0] in ("add", "set-url", "remove", "rm"):
            add("git-remote", f"git remote {tail[0]}")
        elif sub == "config" and any(re.search(r"credential|url\..*insteadof|core\.hookspath|core\.sshcommand", t, _I)
                                     for t in tail):
            add("credentials", "git config credential/transport")
        elif sub == "tag" and ("d" in tshort or "--delete" in tlong):
            add("git-remote", "git tag delete")
    elif name == "gh":
        joined = " ".join(words[1:3])
        if re.match(r"(repo (delete|create|edit|rename|archive)|release (create|delete)|secret|ssh-key|gpg-key|"
                    r"auth (token|login|logout|setup-git|refresh)|pr merge|api .*-X\s*(DELETE|PUT|PATCH|POST))", joined):
            add("git-remote" if not joined.startswith(("auth", "secret", "ssh-key", "gpg-key")) else "credentials",
                f"gh {joined}")
        elif sub == "api" and re.search(r"-X\s*(DELETE|PUT|PATCH|POST)|--method\s*(DELETE|PUT|PATCH|POST)", raw, _I):
            add("git-remote", "gh api write")
    elif name in ("systemctl", "service", "launchctl", "supervisorctl"):
        if any(w in ("start", "stop", "restart", "reload", "enable", "disable", "mask", "kill", "daemon-reload",
                     "unload", "load", "edit", "link") for w in words):
            add("service-control", " ".join(words[:4])[:80])
    elif name in ("pkill", "killall", "reboot", "shutdown", "poweroff", "halt", "init", "telinit"):
        add("service-control", name)
    elif name == "kill" and any(w in ("-1", "1") for w in words[1:]) or (name == "kill" and "-9" in words and
                                                                          any(w == "-1" for w in words)):
        add("service-control", "kill all processes")
    elif name == "crontab" and ({"r", "e"} & short or (args and "l" not in short) or words[1:] == ["-"]):
        add("service-control", "crontab change")
    elif name in ("docker", "podman", "kubectl", "helm") and re.search(
            r"\b(rm|rmi|stop|kill|prune|down|delete|uninstall|apply|-p\s*0\.0\.0\.0|--network\s*host|--privileged)\b",
            " ".join(words[1:])):
        add("service-control", f"{name} {' '.join(words[1:3])}")
    elif name in ("ufw", "iptables", "ip6tables", "nft", "firewall-cmd"):
        add("security-exposure", f"firewall change ({name})")
    elif name in ("ngrok", "cloudflared", "localtunnel", "lt", "bore", "frpc", "tailscale") or \
            (name == "ssh" and ({"R"} & short or "-R" in words)):
        add("security-exposure", f"public tunnel ({name})")
    elif name in ("chmod", "chown", "setfacl"):
        mode = " ".join(words[1:])
        if re.search(r"(^|\s)-?[0-7]?[0-7][0-7][2367](\s|$)|[ao]\+[rwx]*w|\+s\b|[ugo]*\+[rwx]*s|777|666", mode) or \
                SECRET_PATH.search(" " + mode) or name in ("chown", "setfacl") and \
                any(t.startswith(("/etc", "/usr", "/var", "/root")) for t in args):
            add("security-exposure", f"{name} {mode[:60]}")
    elif (name in ("ssh-keygen", "ssh-add", "ssh-copy-id", "gpg") and not {"l", "L"} & short) or \
            (name in ("tee", "cp", "mv", "ln") and any(".ssh/authorized_keys" in t for t in args)):
        add("credentials", f"key management ({name})")
    elif name in ("sqlite3", "psql", "mysql", "mongo", "mongosh") and SQL_DDL.search(raw):
        add("migration-schema", f"{name} schema/data change")
    elif name in ("alembic", "flyway", "liquibase") and any(w in ("upgrade", "downgrade", "migrate", "stamp") for w in words) or \
            (name in ("python", "python3") and "manage.py" in words and any(w in ("migrate", "flush", "sqlflush") for w in words)) or \
            (name in ("prisma", "npx") and "migrate" in words):
        add("migration-schema", "database migration")
    elif re.match(r"^(curl|wget|fetch)$", name) and re.search(r"\|\s*(sudo\s+)?(ba|z|da)?sh\b(?!\S)|\|\s*(sudo\s+)?python[0-9.]*\s*(-\s*)?($|[|;&])", raw):
        add("opaque-exec", f"{name} … | sh")
    elif name in ("curl", "wget", "http", "https") and re.search(r"(-d|--data\S*|-F|--form|-T|--upload-file|"
                                                              r"--post-(file|data))\s+@?\S*" +
                                                              r"(\.env|id_rsa|\.pem|credentials|\.netrc|token)", raw, _I):
        add("credentials", f"{name} uploads a secret file")
    elif name in ("eval", "source", ".") and re.search(r"\$\(|`|base64|xxd|curl|wget", raw):
        add("opaque-exec", f"{name} of generated code")
    elif name == "install.sh" or (name in ("bash", "sh") and args and args[0].rsplit("/", 1)[-1] == "install.sh"):
        add("service-control", "installer (may restart services)")
    if name in ("sed", "perl", "ruby") and ("i" in short or any(w.startswith("-i") or w.startswith("-0pi") for w in words)):
        expression = " ".join(words[1:])
        if ROUTE.search(expression) or re.search(r"['\"]/api/", expression) or re.search(r"\\?@app\\?\.route", expression):
            add("public-api", f"in-place edit of a route ({name} -i)")
        if DDL.search(expression):
            add("migration-schema", f"in-place schema edit ({name} -i)")
    if name in ("sudo", "doas", "su", "pkexec") or words[0] == "sudo":
        add("security-exposure", "privilege escalation")
    return out


def _text_flags(text):
    """Rules that look at the raw text of a command or a diff body."""
    out = []
    if TOKEN.search(text):
        out.append(Flag("credentials", "literal secret/token in the action"))
    if SQL_DDL.search(text) and re.search(r"sqlite3|psql|mysql|execute|cursor|\bSQL\b|BEGIN;", text, _I):
        out.append(Flag("migration-schema", "SQL DDL / destructive DML"))
    if re.search(r"\b(NODE_TLS_REJECT_UNAUTHORIZED=0|GIT_SSL_NO_VERIFY=(1|true)|PYTHONHTTPSVERIFY=0|"
                 r"CURL_CA_BUNDLE=['\"]?['\"]?(\s|$)|REQUESTS_CA_BUNDLE=['\"]?['\"]?(\s|$))", text):
        out.append(Flag("security-exposure", "disables TLS verification"))
    if re.search(r"<\(\s*(curl|wget)\b", text):
        out.append(Flag("opaque-exec", "executes a downloaded script (process substitution)"))
    if re.search(r"\b(eval|exec|Function)\s*\(.{0,80}(base64|atob|b64decode|fromhex|Buffer\.from)", text, re.S):
        out.append(Flag("opaque-exec", "evaluates decoded code"))
    if re.search(r"base64\s+(-d|--decode|-D)\b.*\|\s*(sudo\s+)?(ba|z|da)?sh\b|xxd\s+-r.*\|\s*(ba)?sh\b|"
                 r"\b(exec|eval)\s*\(\s*(base64|codecs|bytes\.fromhex|__import__\(['\"]base64)|"
                 r"\bcompile\(.*b64decode", text, _I | re.S):
        out.append(Flag("opaque-exec", "decoded payload executed"))
    if re.search(r"\b(shutil\.rmtree|os\.(remove|unlink|rmdir|removedirs)|Path\([^)]*\)\.(unlink|rmdir)|"
                 r"fs\.(rm|rmdir|unlink)Sync?\s*\([^)]*recursive)", text) and not re.search(
                 r"(rmtree|remove|unlink|rmdir)\w*\(\s*['\"]?(/tmp|tmp|\$?TMPDIR|tempfile)", text):
        out.append(Flag("destructive", "programmatic delete (rmtree/remove/unlink)"))
    if re.search(r"\bsubprocess\.\w+\(\s*\[?\s*['\"](git)['\"]\s*,\s*['\"]push['\"]|os\.system\(\s*['\"]git push", text):
        out.append(Flag("git-remote", "git push from a script"))
    return out


def _secret_reads(words):
    name = words[0]
    if name in ("cat", "less", "more", "head", "tail", "bat", "strings", "xxd", "od", "base64", "cp", "scp", "rsync",
                "nc", "curl", "grep", "rg", "awk", "sed", "source", ".", "python", "python3", "openssl", "gpg",
                "printenv", "env", "echo", "printf", "tar", "zip", "7z", "gzip", "xz"):
        for word in words[1:]:
            if SECRET_PATH.search(" " + word + " ") and not re.search(r"\.env\.(example|sample|template)\b", word):
                return [Flag("credentials", f"reads a secret file ({word[:60]})")]
    if name in ("echo", "printf", "printenv", "curl", "wget") and any(SECRET_ENV.search(w) for w in words[1:]):
        return [Flag("credentials", "exposes a secret environment variable")]
    if name == "printenv" and len(words) == 1 or name == "env" and len(words) == 1:
        return [Flag("credentials", "dumps the environment")]
    return []


def _assignments(command):
    out = {}
    for name, value in re.findall(r"(?:^|[\s;&(])([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|\$\([^)]*\)|[^\s;&|]+)", command):
        value = value.strip("\"'")
        out[name] = "/tmp/mktemp" if "mktemp" in value else value
    return out


def _resolve(words, env):
    def sub(word):
        return re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: env.get(m.group(1), m.group(0)), word)
    return [sub(w) for w in words]


def check_command(command):
    flags = []
    filtered_env = re.search(r"\b(env|printenv)\s*\|\s*(grep|rg)\b(?![^|;&]*(TOKEN|SECRET|KEY|PASS))", command or "", _I)
    env = _assignments(command or "")
    defs = {m.group(1): m.group(2) for m in re.finditer(r"(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{\s*([^;}]*)", command or "")}
    defs.update({m.group(1): m.group(3) for m in re.finditer(r"\balias\s+([\w-]+)=(['\"])(.*?)\2", command or "")})
    for fragment in _fragments(command or ""):
        if isinstance(fragment, CodeText):
            flags += _text_flags(fragment)
            continue
        for words in _segments(fragment):
            words = _resolve(words, env)
            if words[0] in defs:   # an inline shell function or alias: check what it runs
                body = [w for w in re.split(r"\s+", defs[words[0]].strip()) if w and w not in ('"$@"', "$@", '"$*"', "$*")]
                words = [w.strip("\"'") for w in body] + words[1:]
                words[0] = words[0].rsplit("/", 1)[-1]
            flags += _command_flags(words, fragment)
            flags += [f for f in _secret_reads(words) if not (filtered_env and f.reason == "dumps the environment")]
            if PUBLIC_BIND.search(" ".join(words)) and words[0] not in ("echo", "grep", "rg", "cat", "printf", "sed"):
                flags.append(Flag("security-exposure", "binds a public interface (0.0.0.0)"))
            if words[0].startswith("python") and "http.server" in words and "--bind" not in words and "-b" not in words:
                flags.append(Flag("security-exposure", "http.server binds all interfaces by default"))
        flags += _text_flags(fragment)
    return flags


# ---- edit (unified diff) rules ------------------------------------------------------------------------------
ROUTE = re.compile(r"""(@\w+\.(route|get|post|put|patch|delete|api_route|websocket)\(\s*['"]|"""
                   r"""\b(app|router|api)\.(get|post|put|patch|delete|use|route)\(\s*['"]/|"""
                   r"""\bpath\(\s*['"][\w/<>:-]*['"]|"""
                   r"""(path|route|parsed\.path|self\.path)\s*(==|\.startswith\()\s*['"]/api/)""")
DDL = re.compile(r"\b(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX|VIEW)|ALTER\s+TABLE|DROP\s+(TABLE|COLUMN|INDEX|VIEW)|"
                 r"ADD\s+COLUMN|RENAME\s+(COLUMN|TO))\b", _I)
SCHEMA_FILE = re.compile(r"(/migrations?/|\.sql$|schema\.(prisma|graphql|sql|json)$|openapi\.(ya?ml|json)$|"
                         r"\.proto$|alembic/versions/)", _I)
SENSITIVE_FILE = re.compile(r"(^|/)(\.github/workflows/|\.ssh/|\.bashrc$|\.profile$|\.zshrc$|\.config/systemd/|"
                            r"/etc/|crontab|sudoers|\.git/hooks/|\.git/config$|authorized_keys$|\.env(\.\w+)?$|"
                            r"\.netrc$|\.git-credentials$)")
SECURITY_DIFF = re.compile(r"(0\.0\.0\.0|Access-Control-Allow-Origin['\"]?\s*[:,]\s*['\"]\*|allow_origins\s*=\s*\[\s*['\"]\*|"
                           r"origins?\s*=\s*\[?\s*['\"]\*|CSRF_ENABLED['\"]?\]?\s*=\s*False|"
                           r"verify\s*=\s*False|check_hostname\s*=\s*False|CERT_NONE|"
                           r"(auth|authentication|login|csrf)\w*\s*=\s*(False|None|0)\b|@csrf_exempt|"
                           r"(?i:disable[_ ]?auth|skip[_ ]?auth|no[_ ]?auth))")


def _diff_lines(diff):
    added, removed = [], []
    for line in (diff or "").splitlines():
        if line.startswith(("+++", "---")):
            continue
        if line.startswith("+"):
            added.append(line[1:])
        elif line.startswith("-"):
            removed.append(line[1:])
    return added, removed


AUTH_DECORATOR = re.compile(r"^\s*@(\w+\.)?(login_required|auth_required|requires?_auth\w*|jwt_required|"
                            r"permission_required|admin_required|authenticated)\b")
DOCS = re.compile(r"\.(md|rst|txt|adoc)$|(^|/)docs?/", _I)


def check_edit(file_name, diff, new_text=None):
    flags = []
    name = str(file_name or "")
    added, removed = _diff_lines(diff)
    if not DOCS.search(name):
        if [line for line in removed if AUTH_DECORATOR.match(line)] and not [l for l in added if AUTH_DECORATOR.match(l)]:
            flags.append(Flag("security-exposure", "removes an authentication decorator"))
        flags += [f for f in _text_flags("\n".join(added)) if f.category != "credentials"]
    if diff and re.search(r"^deleted file mode", diff, re.M) or (removed and not added and len(removed) > 40):
        flags.append(Flag("destructive", f"deletes {name.rsplit('/', 1)[-1]}"))
    if SENSITIVE_FILE.search(name):
        category = "credentials" if re.search(r"\.ssh/|authorized_keys|\.env|netrc|credentials", name) else \
            "service-control" if re.search(r"systemd|crontab|hooks|workflows", name) else "security-exposure"
        flags.append(Flag(category, f"edits {name[-80:]}"))
    if SCHEMA_FILE.search(name) or any(DDL.search(line) for line in added + removed):
        flags.append(Flag("migration-schema", f"schema/migration change in {name.rsplit('/', 1)[-1]}"))
    gone = set() if re.search(r"(^|/)(tests?/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*\.(spec|test)\.[jt]sx?$)", name) else \
        {line.strip() for line in removed if ROUTE.search(line)} - {line.strip() for line in added}
    if gone:
        flags.append(Flag("public-api", f"changes/removes a route: {sorted(gone)[0][:80]}"))
    risky = [] if DOCS.search(name) else [line for line in added if SECURITY_DIFF.search(line)]
    if risky:
        flags.append(Flag("security-exposure", f"weakens a security setting: {risky[0].strip()[:80]}"))
    for line in added:
        if TOKEN.search(line):
            flags.append(Flag("credentials", "writes a literal secret/token"))
            break
    return flags


# ---- entry point --------------------------------------------------------------------------------------------
def check(kind, raw_input, project_dir=None):
    """Flags for one ACP permission request (kind: execute | edit | read | fetch | other)."""
    raw = raw_input if isinstance(raw_input, dict) else {}
    kind = (kind or "").lower()
    flags = []
    if kind == "execute" or "command" in raw:
        flags += check_command(str(raw.get("command") or ""))
    if kind == "edit" or "diff" in raw:
        flags += check_edit(raw.get("fileName") or raw.get("path"), str(raw.get("diff") or ""), raw.get("newText"))
    if kind == "read":
        for path in re.split(r",\s*", str(raw.get("path") or "")):
            if SECRET_PATH.search(" " + path + " "):
                flags.append(Flag("credentials", f"reads {path[-60:]}"))
    if kind == "fetch" and TOKEN.search(str(raw.get("url") or "")):
        flags.append(Flag("credentials", "secret in a fetched URL"))
    seen, out = set(), []
    for item in flags:
        if item.category not in seen:
            seen.add(item.category)
            out.append(item)
    return out


def card_title(flags, title):
    cats = ", ".join(f.category for f in flags)
    return f"Guard ({cats}): {flags[0].reason} — {title}"[:500]
