#!/usr/bin/env python3
"""agent-brain-harness installer (the logic behind install.sh and install.ps1).

Python 3.8+, standard library only. Every change is written to a manifest at
~/.agent-brain-harness/manifest.json so --uninstall removes exactly what was installed.

    python3 install.py [--yes] [--dry-run] [--uninstall] [--dir BRAIN] [--source SRC]
                       [--bin DIR] [--claude-hook | --no-claude-hook]
                       [--claude-lean | --no-claude-lean] [--no-path] [--no-brain] [--gate REPO ...]
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = "agent-brain-harness"
ALIASES = ("agent-brain-harness", "harness")
MARK = "agent-brain-harness launcher"
BLOCK_BEGIN = "# >>> agent-brain-harness >>>"
BLOCK_END = "# <<< agent-brain-harness <<<"
HOOK_MARK = "role_card_hook.py"
NT = os.name == "nt"
SKIP_DIRS = {".git", "__pycache__", ".DS_Store"}
TOP_SKIP = {"docs", ".github"}  # not needed to run the program; docs/ also holds the install transcript

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and not NT


def paint(code, text):
    return "\033[%sm%s\033[0m" % (code, text) if COLOR else text


def say(text=""):
    try:
        sys.stdout.write(text + "\n")
    except UnicodeEncodeError:
        sys.stdout.write(text.encode("ascii", "replace").decode("ascii") + "\n")
    sys.stdout.flush()


class Ctx:
    def __init__(self, a):
        self.a = a
        self.dry = a.dry_run
        self.yes = a.yes
        self.home = Path(os.path.expanduser("~"))
        self.root = self.home / ("." + NAME)
        self.app = self.root / "app"
        self.manifest_path = self.root / "manifest.json"
        self.manifest = self.load_manifest()
        self.changed = False
        self.step_no = 0
        self.steps = 0

    def load_manifest(self):
        try:
            return json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"version": 1, "app": None, "launchers": [], "rc_blocks": [], "settings": [],
                    "brains": [], "win_path": [], "gates": []}

    def save_manifest(self):
        if self.dry:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        write_json(self.manifest_path, self.manifest)

    def interactive(self):
        return not self.yes and sys.stdin.isatty()

    def ask(self, question, default, yesno=False):
        """Ask on the terminal; --yes or no terminal gives the default."""
        if yesno:
            shown = "Y/n" if default else "y/N"
        else:
            shown = str(default)
        if not self.interactive():
            say("      %s [%s]: using the default" % (question, shown))
            return default
        try:
            ans = input("      %s [%s]: " % (question, shown)).strip()
        except EOFError:
            ans = ""
        if not ans:
            return default
        if yesno:
            return ans.lower() in ("y", "yes")
        return ans

    def step(self, title):
        self.step_no += 1
        say("")
        say(paint("1", "[%d/%d] %s" % (self.step_no, self.steps, title)))

    def ok(self, text):
        say("      " + paint("32", "ok") + "  " + text)

    def did(self, text):
        self.changed = True
        say("      " + paint("32", "done") + "  " + text)

    def would(self, text):
        self.changed = True
        say("      " + paint("36", "would") + "  " + text)

    def warn(self, text):
        say("      " + paint("33", "note") + "  " + text)

    def fail(self, text, code=1):
        say("      " + paint("31", "stop") + "  " + text)
        sys.exit(code)


# ---------- helpers ----------

def tree_hash(root):
    h = hashlib.sha256()
    for d, dirs, files in os.walk(str(root)):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not (Path(d) == Path(str(root)) and x in TOP_SKIP))
        for f in sorted(files):
            if f in SKIP_DIRS or f.endswith(".pyc"):
                continue
            p = Path(d) / f
            h.update(str(p.relative_to(root)).replace("\\", "/").encode("utf-8") + b"\0")
            h.update(p.read_bytes() + b"\0")
    return h.hexdigest()


def rm_readonly(func, path, _exc):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def rmtree(path):
    shutil.rmtree(str(path), onerror=rm_readonly)


def copy_tree(src, dst):
    def ignore(_d, names):
        top = Path(_d) == Path(str(src))
        return [n for n in names if n in SKIP_DIRS or n.endswith(".pyc") or (top and n in TOP_SKIP)]
    shutil.copytree(str(src), str(dst), ignore=ignore)


def which_python_cmd():
    return "python" if NT else "python3"


def shell_rc(home):
    sh = os.path.basename(os.environ.get("SHELL", ""))
    if sh == "zsh":
        return home / ".zshrc"
    if sh == "bash":
        return home / (".bash_profile" if sys.platform == "darwin" else ".bashrc")
    return home / ".profile"


def on_path(d):
    parts = [os.path.normcase(os.path.normpath(p)) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return os.path.normcase(os.path.normpath(str(d))) in parts


def short(path, home):
    s = str(path)
    h = str(home)
    return "~" + s[len(h):] if s.startswith(h) else s


# ---------- steps ----------

def step_detect(c):
    c.step("Detect your system")
    c.ok("os: %s %s (%s)" % (platform.system(), platform.release(), platform.machine()))
    c.ok("python: %s at %s" % (platform.python_version(), sys.executable))
    c.ok("home: %s" % c.home)
    if sys.version_info < (3, 8):
        c.fail("Python 3.8 or newer is required (this is %s). Install it from python.org, then rerun." % platform.python_version())
    if c.dry:
        c.ok("dry run: nothing below is changed, every action is only printed")


def step_deps(c):
    c.step("Check what is installed")
    hints = {
        "git": {"darwin": "run: xcode-select --install", "win32": "run: winget install --id Git.Git -e",
                "linux": "run: sudo apt install git   (or: sudo dnf install git)"},
    }
    git = shutil.which("git")
    if git:
        c.ok("git: %s" % git)
    else:
        how = hints["git"].get(sys.platform if sys.platform in hints["git"] else "linux")
        c.fail("git is missing. It is needed for the brain's commit gate. Get it: %s. Then rerun this installer." % how)
    for exe, what, how in (
            ("claude", "Claude Code", "https://claude.com/claude-code"),
            ("codex", "Codex CLI", "npm install -g @openai/codex"),
            ("gemini", "Gemini CLI", "npm install -g @google/gemini-cli"),
            ("node", "Node.js (only for the optional Claude Code console mod and npm-installed CLIs)", "https://nodejs.org")):
        found = shutil.which(exe)
        if found:
            c.ok("%s (optional): %s" % (exe, found))
        else:
            c.warn("%s not found (optional). %s: %s" % (exe, what, how))
    c.warn("no AI app is required to install. You need at least one to use the team: Claude Code, Codex, Gemini, or a chat app.")


def step_brain_dir(c):
    c.step("Choose the folder for your team and second brain")
    default = c.a.dir or str(c.home / "agent-brain")
    ans = c.ask("Brain folder", default)
    brain = Path(os.path.expanduser(str(ans))).resolve()
    if brain.exists() and not brain.is_dir():
        c.fail("%s exists and is not a folder." % brain)
    if brain.is_dir() and any(brain.iterdir()) and not (brain / ".harness" / "harness.json").is_file():
        c.warn("%s already has files. Nothing is overwritten: clashes are written as <name>.harness-new." % brain)
    c.ok("brain folder: %s" % brain)
    return brain


def step_app(c, src):
    c.step("Install the harness program")
    if not (src / "harness.py").is_file():
        c.fail("harness.py not found in %s. Use --source with a checkout of the repository." % src)
    want = tree_hash(src)
    have = tree_hash(c.app) if (c.app / "harness.py").is_file() else None
    c.ok("source: %s" % src)
    if have == want:
        c.ok("already installed at %s, identical" % c.app)
        return
    verb = "update" if have else "copy"
    if c.dry:
        c.would("%s the program into %s" % (verb, c.app))
        return
    if c.app.exists():
        rmtree(c.app)
    c.root.mkdir(parents=True, exist_ok=True)
    copy_tree(src, c.app)
    c.manifest["app"] = str(c.app)
    c.did("%s: program is at %s" % ("updated" if have else "copied", c.app))


def step_init(c, brain):
    c.step("Create the team and the second brain")
    if (brain / ".harness" / "harness.json").is_file():
        c.ok("already initialised: %s" % brain)
        _remember_brain(c, brain, created=False)
        return
    cmd = [sys.executable, str(c.app / "harness.py"), "init", str(brain)]
    if c.a.no_brain:
        cmd.append("--no-brain")
    if c.dry:
        c.would("run: %s" % " ".join(cmd))
        return
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (r.stdout + r.stderr).rstrip().splitlines():
        say("      | " + line)
    if r.returncode != 0:
        c.fail("init failed (exit %d). Nothing else was changed." % r.returncode)
    _remember_brain(c, brain, created=True)
    c.did("created the team (.harness/) and the brain in %s" % brain)


def _remember_brain(c, brain, created):
    for b in c.manifest["brains"]:
        if b["path"] == str(brain):
            return
    c.manifest["brains"].append({"path": str(brain), "created_by_installer": created})


def merge_hook(settings, command):
    """Add our SessionStart hook without touching anything else. Returns True if it changed."""
    hooks = settings.setdefault("hooks", {})
    ss = hooks.setdefault("SessionStart", [])
    for entry in ss:
        for h in entry.get("hooks", []):
            if HOOK_MARK in str(h.get("command", "")):
                return False
    ss.append({"hooks": [{"type": "command", "command": command}]})
    return True


def strip_hook(settings):
    changed = False
    ss = settings.get("hooks", {}).get("SessionStart", [])
    for entry in list(ss):
        keep = [h for h in entry.get("hooks", []) if HOOK_MARK not in str(h.get("command", ""))]
        if len(keep) != len(entry.get("hooks", [])):
            changed = True
            if keep:
                entry["hooks"] = keep
            else:
                ss.remove(entry)
    if changed:
        if not ss:
            settings["hooks"].pop("SessionStart", None)
        if not settings.get("hooks"):
            settings.pop("hooks", None)
    return changed


def lean_tools(src):
    """The built-in tools lean mode turns off. One list, shipped with the Claude Code adapter."""
    f = src / "adapters" / "claude-code" / ".claude" / "settings.lean.example.json"
    return json.loads(f.read_text(encoding="utf-8"))["permissions"]["deny"]


def merge_deny(settings, tools):
    """Add tool names to permissions.deny. Returns only the ones that were not there yet."""
    have = settings.get("permissions", {}).get("deny", [])
    added = [t for t in tools if t not in have]
    if added:
        settings.setdefault("permissions", {})["deny"] = have + added
    return added


def drop_retired(settings, ours, tools):
    """Take out deny entries an older version of this installer added that lean tools no longer turns off.
    Only names the manifest says we added; a name the user denied themselves stays. Returns the names removed."""
    have = settings.get("permissions", {}).get("deny", [])
    gone = [t for t in ours if t not in tools and t in have]
    strip_deny(settings, gone)
    return gone


def strip_deny(settings, added):
    """Take out the deny entries we added, one copy each. Entries that were there before us, and copies the user
    added since, stay."""
    perms = settings.get("permissions")
    if not added or not isinstance(perms, dict) or not isinstance(perms.get("deny"), list):
        return False
    keep = list(perms["deny"])
    for t in set(added):
        if t in keep:
            keep.remove(t)
    if len(keep) == len(perms["deny"]):
        return False
    perms["deny"] = keep
    if not keep:
        perms.pop("deny")
    if not perms:
        settings.pop("permissions")
    return True


def settings_ok(data):
    """True when the parts of settings.json we merge into have the shape Claude Code documents."""
    if not isinstance(data, dict):
        return False
    perms, hooks = data.get("permissions", {}), data.get("hooks", {})
    if not isinstance(perms, dict) or not isinstance(perms.get("deny", []), list) or not isinstance(hooks, dict):
        return False
    groups = hooks.get("SessionStart", [])
    return isinstance(groups, list) and all(
        isinstance(g, dict) and isinstance(g.get("hooks", []), list) and all(isinstance(h, dict) for h in g.get("hooks", []))
        for g in groups)


def step_hooks(c, brain, src):
    c.step("Wire the hooks")
    gate = brain / ".git" / "hooks" / "pre-commit"
    if c.a.no_brain:
        c.ok("git commit gate: skipped (--no-brain)")
    elif gate.is_file():
        c.ok("git pre-commit gate: installed at %s (blocks a commit while lint fails)" % gate)
    elif c.dry:
        c.ok("git pre-commit gate: init installs it in %s/.git/hooks/" % brain)
    else:
        c.warn("git pre-commit gate: not found in %s" % brain)
    settings = brain / ".claude" / "settings.json"
    if c.a.claude_hook is None:
        hook = c.ask("Add the Claude Code SessionStart role hook to %s? It shows each agent its role card; it does nothing in an ordinary session" % short(settings, c.home), False, yesno=True)
    else:
        hook = c.a.claude_hook
    had = next((e for e in c.manifest["settings"] if e["file"] == str(settings)), {})
    if had.get("pending"):
        settle(had, settings)
    tools = lean_tools(src)
    if had.get("deny"):
        had.setdefault("lean", tools)  # version 1 did not record the list it applied, and no name is new since then
        still_ours(had, settings)
    if had:
        c.save_manifest()
    ours = had.get("deny", [])
    was = {k: had[k] for k in ("deny", "hook", "lean") if k in had}
    if c.a.claude_lean is None and (ours or "lean" in had):
        lean = True  # chosen on an earlier install: keep it, and bring its list up to date
    elif c.a.claude_lean is None:
        lean = c.ask("Turn on lean tools for Claude Code in this folder? Sessions here keep the shell, Read, subagents, messages and web search, and lose the rest (Edit, Write, WebFetch, scheduling), which costs less", False, yesno=True)
    else:
        lean = c.a.claude_lean
    if not hook:
        c.ok("Claude Code hook: not added. Skip is fine; add later with: %s install.py --claude-hook" % which_python_cmd())
    if not lean:
        c.ok("Claude Code lean tools: not added. Skip is fine; add later with: %s install.py --claude-lean" % which_python_cmd())
    if not (hook or lean):
        return
    data, existed = {}, settings.is_file()
    if existed:
        try:
            data = json.loads(settings.read_text(encoding="utf-8"))
        except ValueError:
            data = None
        if not settings_ok(data):
            c.fail("%s is not a valid settings file, so it was left alone. Fix or move it, then rerun." % settings)
    added_hook = hook and merge_hook(data, "%s .harness/hooks/role_card_hook.py" % which_python_cmd())
    retired = drop_retired(data, ours, tools) if lean else []
    # An update without --claude-lean adds only names that are new in this version, so it never turns off again a
    # tool the user turned back on.
    known = had.get("lean", [])
    added_deny = merge_deny(data, [t for t in tools if c.a.claude_lean or t not in known]) if lean else []
    if hook and not added_hook:
        c.ok("Claude Code hook: already in %s" % settings)
    if lean and not (added_deny or retired):
        c.ok("Claude Code lean tools: already in %s" % settings)
    if lean and had and not c.dry:
        had["deny"] = [t for t in tools if t in ours or t in added_deny]  # also when the settings file needs no change
        had["lean"] = tools
        if not (added_hook or added_deny or retired):
            c.save_manifest()
    if not (added_hook or added_deny or retired):
        return
    what = " and ".join((["hook"] if added_hook else []) + (["lean tools"] if added_deny or retired else []))
    if c.dry:
        if retired:
            c.would("turn back on, as lean tools no longer turns them off: %s" % ", ".join(retired))
        c.would("%s %s (backup first)" % ("merge the %s into" % what if existed else "write the %s to" % what, settings))
        return
    backup = None
    if existed:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = settings.with_name(settings.name + ".bak-" + NAME + "-" + stamp)
        shutil.copy2(str(settings), str(backup))
    settings.parent.mkdir(parents=True, exist_ok=True)
    # One manifest entry per file, so uninstall strips everything of ours in one pass.
    for entry in c.manifest["settings"]:
        if entry["file"] == str(settings):
            break
    else:
        entry = {"file": str(settings), "backup": str(backup) if backup else None, "created": not existed, "hook": False}
        c.manifest["settings"].append(entry)
        was = {"deny": [], "hook": False}
    # Manifests from before lean tools have no "hook" key; they were only ever written when the hook was added.
    entry["hook"] = entry.get("hook", True) or bool(added_hook)
    if lean:
        entry["deny"] = [t for t in tools if t in ours or t in added_deny]
        entry["lean"] = tools
    entry.setdefault("deny", [])
    # Record first, then settings, then close the record: cut off anywhere, the next run can tell which one is true.
    entry["pending"] = {"before": file_hash(settings), "names": deny_counts(settings), "was": was}
    c.save_manifest()
    write_json(settings, data)
    entry.pop("pending")
    c.save_manifest()
    if retired:
        c.did("turned back on, as lean tools no longer turns them off: %s" % ", ".join(retired))
    c.did("Claude Code %s %s %s%s" % (what, "merged into" if existed else "written to", settings,
                                      "; backup: " + backup.name if backup else ""))


def settle(entry, settings):
    """Close a record whose run was cut off: if our change never reached the settings file, the older record is the true one.
    When the file was edited since, most of the names we were changing decide it: fewer copies of one we took out, more of one we put in."""
    pending = entry.pop("pending")
    before, now = pending["names"], deny_counts(settings)
    was, new = set(pending["was"].get("deny", [])), set(entry.get("deny", []))
    votes = [now.get(t, 0) < before[t] for t in was - new if before.get(t)] + [now.get(t, 0) > before.get(t, 0) for t in new - was]
    if pending["before"] == file_hash(settings) or (votes and sum(votes) * 2 <= len(votes)):
        for k in ("deny", "hook", "lean"):
            entry.pop(k, None)
        entry.update(pending["was"])


def still_ours(entry, settings):
    """Give up a name when the list holds fewer copies than last time: the user took one out, so what is left is theirs."""
    if not readable(settings):
        return
    now, seen = deny_counts(settings), entry.get("seen", {})
    entry["deny"] = [t for t in entry.get("deny", []) if now.get(t, 0) >= seen.get(t, 1)]
    entry["seen"] = {t: now[t] for t in entry["deny"] if now[t] > 1}


def readable(path):
    """True when the settings file is missing (an empty list) or has the shape we know."""
    try:
        return not path.exists() or settings_ok(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def deny_counts(path):
    """How often each name is in the file's deny list; {} when it cannot be read."""
    try:
        deny = json.loads(path.read_text(encoding="utf-8"))["permissions"]["deny"]
        return {t: deny.count(t) for t in deny if isinstance(t, str)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def write_json(path, data):
    """Write beside the file, then swap it in, so an interrupted write never leaves half a file."""
    path = Path(os.path.realpath(str(path)))
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2) + "\n")
        if path.exists():
            shutil.copymode(str(path), tmp)
        elif not NT:
            os.chmod(tmp, 0o644)
        os.replace(tmp, str(path))
    except BaseException:
        os.unlink(tmp)
        raise


def load_harness(src):
    spec = importlib.util.spec_from_file_location("harness_for_install", str(src / "harness.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def step_gate(c, src):
    c.step("Pre-push gate (optional)")
    repos = [Path(os.path.expanduser(r)).resolve() for r in (c.a.gate or [])]
    if not repos:
        ans = c.ask("Install the pre-push gate (project tests + leak scan before every git push) in a code repo? Folder, or blank to skip", "")
        if ans:
            repos = [Path(os.path.expanduser(str(ans))).resolve()]
    if not repos:
        c.ok("pre-push gate: not installed. Add it to any repo later with: agent-brain-harness gate install <repo>   (or: install.py --gate <repo>)")
        return
    h = load_harness(src)
    for repo in repos:
        if not repo.is_dir():
            c.warn("%s is not a folder; skipped" % repo)
            continue
        status, hook = h.gate_install(repo, dry=c.dry)
        if status == "same":
            c.ok("pre-push gate already in %s" % hook)
        elif status == "foreign":
            c.warn("%s already has a pre-push hook that is not ours; left alone" % hook)
        elif status == "no-repo":
            c.warn("%s is not a git repository; skipped" % repo)
        elif c.dry:
            c.would("%s the pre-push gate at %s" % ("create" if status == "created" else "update", hook))
        else:
            c.did("%s the pre-push gate at %s (skip once with: git push --no-verify)" % (status, hook))
            entry = {"repo": str(repo), "hook": str(hook)}
            if entry not in c.manifest.setdefault("gates", []):
                c.manifest["gates"].append(entry)


def write_launcher(c, path, py):
    """Returns 'same', 'created', 'updated' or 'foreign' (someone else's file with that name)."""
    if NT:
        text = "@echo off\r\nrem %s\r\n\"%s\" \"%s\" %%*\r\n" % (MARK, py, c.app / "harness.py")
    else:
        text = ("#!/bin/sh\n# %s\nPY=\"%s\"\n[ -x \"$PY\" ] || PY=python3\nexec \"$PY\" \"%s\" \"$@\"\n"
                % (MARK, py, c.app / "harness.py"))
    if path.is_file():
        # newline="" keeps \r\n as written; read_text would fold it to \n and never match on Windows.
        with open(str(path), encoding="utf-8", errors="replace", newline="") as f:
            old = f.read()
        if MARK not in old:
            return "foreign"
        if old == text:
            return "same"
    status = "updated" if path.is_file() else "created"
    if not c.dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(path), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        if not NT:
            os.chmod(str(path), 0o755)
    return status


def step_launcher(c):
    c.step("Put the launcher on your PATH")
    bindir = Path(c.a.bin) if c.a.bin else (c.root / "bin" if NT else c.home / ".local" / "bin")
    want = c.ask("Install the `%s` command in %s" % (NAME, short(bindir, c.home)), True, yesno=True)
    if not want:
        c.ok("launcher: skipped. Run it by hand: %s %s" % (which_python_cmd(), c.app / "harness.py"))
        return None
    for name in ALIASES:
        path = bindir / (name + (".cmd" if NT else ""))
        res = write_launcher(c, path, sys.executable)
        if res == "foreign":
            c.warn("%s already exists and is not ours, left alone" % path)
        elif res == "same":
            c.ok("launcher %s: already there" % path)
        else:
            (c.would if c.dry else c.did)("%s launcher %s" % ({"created": "create", "updated": "update"}[res] if c.dry else res, path))
            if not c.dry and str(path) not in c.manifest["launchers"]:
                c.manifest["launchers"].append(str(path))
    if on_path(bindir):
        c.ok("%s is already on your PATH" % bindir)
    elif c.a.no_path:
        c.warn("--no-path: your PATH is not edited. Add %s to it yourself." % bindir)
    elif NT:
        add_win_path(c, bindir)
    else:
        add_rc_block(c, bindir)
    return bindir


def add_rc_block(c, bindir):
    rc = shell_rc(c.home)
    rel = ("$HOME" + str(bindir)[len(str(c.home)):]) if str(bindir).startswith(str(c.home)) else str(bindir)
    block = "%s\nexport PATH=\"%s:$PATH\"\n%s\n" % (BLOCK_BEGIN, rel, BLOCK_END)
    old = rc.read_text(encoding="utf-8", errors="replace") if rc.is_file() else ""
    if BLOCK_BEGIN in old:
        c.ok("PATH line already in %s" % rc)
        return
    if not c.ask("%s is not on your PATH. Add it to %s" % (short(bindir, c.home), short(rc, c.home)), True, yesno=True):
        c.warn("PATH not changed. Add this yourself: export PATH=\"%s:$PATH\"" % bindir)
        return
    if c.dry:
        c.would("append a marked PATH block to %s" % rc)
        return
    with open(str(rc), "a", encoding="utf-8", newline="\n") as f:
        f.write(("\n" if old and not old.endswith("\n") else "") + block)
    c.manifest["rc_blocks"].append({"file": str(rc)})
    c.did("added a marked PATH block to %s (open a new terminal to use it)" % rc)


def add_win_path(c, bindir):
    # Not run locally (no Windows here); first CI run on windows-latest is the test.
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE)
        try:
            cur, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            cur, kind = "", winreg.REG_EXPAND_SZ
        if str(bindir).lower() in [p.strip().lower() for p in cur.split(";")]:
            c.ok("%s is already in your user PATH" % bindir)
            return
        if not c.ask("%s is not on your PATH. Add it to your user PATH" % bindir, True, yesno=True):
            c.warn("PATH not changed. Add %s yourself." % bindir)
            return
        if c.dry:
            c.would("add %s to the user PATH" % bindir)
            return
        winreg.SetValueEx(key, "Path", 0, kind, (cur.rstrip(";") + ";" if cur else "") + str(bindir))
        c.manifest["win_path"].append(str(bindir))
        c.did("added %s to your user PATH (open a new terminal to use it)" % bindir)
    except Exception as e:  # winreg missing, locked key, etc.
        c.warn("could not edit PATH (%s). Add %s yourself." % (e, bindir))


def step_finish(c, brain, bindir):
    c.step("Finish")
    if c.dry:
        say("      dry run complete: nothing was changed.")
    elif not c.changed:
        say("      " + paint("32", "Nothing to do: already installed and up to date."))
    if c.changed or not c.manifest_path.is_file():
        c.save_manifest()
    if not c.dry:
        c.ok("manifest: %s (uninstall reads it)" % c.manifest_path)
    cmd = NAME if (bindir and (on_path(bindir) or c.dry)) else (
        str(bindir / (NAME + (".cmd" if NT else ""))) if bindir else "%s %s" % (which_python_cmd(), c.app / "harness.py"))
    say("")
    say(paint("1", "After a real install, next 3 things:" if c.dry else "You're set. Next 3 things:"))
    say("  1. Start the Manager:      cd \"%s\" && %s launch manager" % (brain, cmd))
    say("     (new terminal first if the command is not found; other apps: add --app codex or --app gemini)")
    say("  2. Ask it for something. It hands jobs to Leads and Workers, and looks in the brain before it asks you.")
    say("  3. Make the brain yours: replace the fictional bike-shop pages in wiki/ and raw/, then run: %s close" % cmd)
    say("")
    if not c.dry:
        say("Undo everything: python3 %s --uninstall   (your brain folder is kept unless you type its name to delete it)" % (c.app / "install.py"))


# ---------- uninstall ----------

def uninstall(c):
    c.steps = 7
    m = c.manifest
    say(paint("1", "agent-brain-harness uninstall") + ("   [dry run: nothing is changed]" if c.dry else ""))
    if not c.manifest_path.is_file():
        say("")
        say("Nothing to uninstall: no manifest at %s." % c.manifest_path)
        return 0
    c.step("Remove launchers")
    for p in list(m["launchers"]):
        p = Path(p)
        if p.is_file() and MARK in p.read_text(encoding="utf-8", errors="replace"):
            if c.dry:
                c.would("remove %s" % p)
            else:
                p.unlink()
                c.did("removed %s" % p)
                for d in (p.parent, p.parent.parent):  # only if empty; rmdir refuses otherwise
                    try:
                        if d == p.parent or d.name == ".local":
                            d.rmdir()
                    except OSError:
                        pass
        else:
            c.ok("%s already gone" % p)
    c.step("Remove PATH edits")
    for rb in m["rc_blocks"]:
        rc = Path(rb["file"])
        if not rc.is_file():
            c.ok("%s already gone" % rc)
            continue
        text = rc.read_text(encoding="utf-8", errors="replace")
        a, b = text.find(BLOCK_BEGIN), text.find(BLOCK_END)
        if a < 0 or b < a:
            c.ok("no marked block left in %s" % rc)
            continue
        end = b + len(BLOCK_END)
        if text[end:end + 1] == "\n":
            end += 1
        if c.dry:
            c.would("remove the marked block from %s" % rc)
        else:
            new = (text[:a].rstrip("\n") + "\n" + text[end:]) if text[:a].strip() or text[end:].strip() else ""
            if new.strip():
                rc.write_text(new, encoding="utf-8")
                c.did("removed the marked block from %s" % rc)
            else:
                rc.unlink()
                c.did("removed %s (it held only our block)" % rc)
    for d in m.get("win_path", []):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE)
            cur, kind = winreg.QueryValueEx(key, "Path")
            parts = [p for p in cur.split(";") if p.strip().lower() != d.lower()]
            if c.dry:
                c.would("remove %s from the user PATH" % d)
            else:
                winreg.SetValueEx(key, "Path", 0, kind, ";".join(parts))
                c.did("removed %s from the user PATH" % d)
        except Exception as e:
            c.warn("could not edit PATH (%s). Remove %s yourself." % (e, d))
    if not m["rc_blocks"] and not m.get("win_path"):
        c.ok("none were made")
    c.step("Remove the Claude Code settings")
    unresolved = []
    for s in m["settings"]:
        f = Path(s["file"])
        if s.get("pending"):
            settle(s, f)
        still_ours(s, f)
        if not f.is_file():
            c.ok("%s already gone" % f)
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            c.warn("%s is not valid JSON now; left alone" % f)
            unresolved.append(s)
            continue
        if not settings_ok(data):
            c.warn("%s no longer has the shape we wrote; left alone" % f)
            unresolved.append(s)
            continue
        had_hook = s.get("hook", True) and strip_hook(data)
        had_deny = strip_deny(data, s.get("deny", []))
        if not (had_hook or had_deny):
            c.ok("nothing of ours left in %s" % f)
            continue
        what = " and ".join((["hook"] if had_hook else []) + (["lean tools"] if had_deny else []))
        if not c.dry:  # so a cut-off uninstall, run again, does not take a second copy
            s["pending"] = {"before": file_hash(f), "names": deny_counts(f), "was": {k: s[k] for k in ("deny", "hook", "lean") if k in s}}
            s["deny"], s["hook"] = [], False
            c.save_manifest()
        if c.dry:
            c.would("remove our %s from %s" % (what, f))
        elif s.get("created") and not data:
            f.unlink()
            c.did("removed %s (we created it and it is now empty)" % f)
        else:
            write_json(f, data)
            c.did("removed our %s from %s (your other settings untouched; backup kept: %s)" % (what, f, s.get("backup") or "none"))
    if not m["settings"]:
        c.ok("none was added")
    c.step("Remove pre-push gates")
    gates = m.get("gates", [])
    if gates:
        h = load_harness(Path(__file__).resolve().parent)
    for g in gates:
        status, hook = h.gate_uninstall(Path(g["repo"]), dry=c.dry)
        if status == "removed":
            (c.would if c.dry else c.did)("remove the pre-push gate %s" % hook)
        else:
            c.ok("no gate of ours left in %s" % g["hook"])
    if not gates:
        c.ok("none was installed")
    c.step("Remove the program")
    if c.app.is_dir():
        if c.dry:
            c.would("remove %s" % c.app)
        else:
            rmtree(c.app)
            c.did("removed %s" % c.app)
    else:
        c.ok("already gone")
    c.step("Your brain folders")
    for b in m["brains"]:
        p = Path(b["path"])
        if not p.is_dir():
            c.ok("%s already gone" % p)
            continue
        c.ok("kept: %s" % p)
        if c.interactive() and not c.dry:
            say("      To DELETE it permanently (all notes, history and .git) type its folder name, %r. Anything else keeps it." % p.name)
            try:
                typed = input("      > ").strip()
            except EOFError:
                typed = ""
            if typed == p.name:
                rmtree(p)
                c.did("deleted %s" % p)
            else:
                c.ok("kept")
    if not m["brains"]:
        c.ok("none recorded")
    c.step("Remove the manifest")
    if c.dry:
        c.would("remove %s" % c.manifest_path)
    elif unresolved:
        c.manifest = {"version": 1, "app": None, "launchers": [], "rc_blocks": [], "settings": unresolved,
                      "brains": [], "win_path": [], "gates": []}
        c.save_manifest()
        c.warn("kept %s: it records what is ours in %s. Fix that file, then run install.py --uninstall again from a copy of this repository"
               % (c.manifest_path, ", ".join(s["file"] for s in unresolved)))
    else:
        c.manifest_path.unlink()
        try:
            c.root.rmdir()
        except OSError:
            pass
        c.did("removed %s" % c.manifest_path)
    say("")
    if unresolved and not c.dry:
        say("Not finished: our entries are still in %s." % ", ".join(s["file"] for s in unresolved))
        return 1
    say("Uninstalled." if not c.dry else "Dry run complete: nothing was changed.")
    return 0


# ---------- main ----------

def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="install", description="Install agent-brain-harness (team + second brain).")
    p.add_argument("--yes", "-y", action="store_true", help="no questions, take every default")
    p.add_argument("--dry-run", action="store_true", help="print every action, change nothing")
    p.add_argument("--uninstall", action="store_true", help="remove what this installer installed (keeps your brain)")
    p.add_argument("--dir", help="brain folder (default ~/agent-brain)")
    p.add_argument("--source", help="folder holding harness.py (default: the folder this script is in)")
    p.add_argument("--bin", help="where to put the launcher (default ~/.local/bin)")
    p.add_argument("--no-path", action="store_true", help="install the launcher but never edit your PATH or shell rc")
    p.add_argument("--no-brain", action="store_true", help="team only, no second brain")
    p.add_argument("--gate", action="append", metavar="REPO", help="also install the pre-push gate (tests + leak scan) in this git repo; repeatable")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--claude-hook", dest="claude_hook", action="store_true", default=None)
    g.add_argument("--no-claude-hook", dest="claude_hook", action="store_false")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--claude-lean", dest="claude_lean", action="store_true", default=None,
                   help="Claude Code sessions in the brain folder keep only the tools a team needs; on an existing install this resets the list")
    g.add_argument("--no-claude-lean", dest="claude_lean", action="store_false")
    a = p.parse_args(argv)
    c = Ctx(a)
    if a.uninstall:
        return uninstall(c)
    c.steps = 9
    src = Path(a.source).resolve() if a.source else Path(__file__).resolve().parent
    say(paint("1", "agent-brain-harness installer") + ("   [dry run: nothing is changed]" if c.dry else ""))
    say("One setup: a Manager/Lead/Worker team plus a second brain they read first.")
    if not c.interactive() and not a.yes:
        say("No terminal to ask on: every question takes its default (same as --yes).")
    step_detect(c)
    step_deps(c)
    brain = step_brain_dir(c)
    step_app(c, src)
    step_init(c, brain)
    step_hooks(c, brain, src)
    step_gate(c, src)
    bindir = step_launcher(c)
    step_finish(c, brain, bindir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
