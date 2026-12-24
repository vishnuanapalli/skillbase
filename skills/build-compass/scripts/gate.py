#!/usr/bin/env python3
"""Build Compass gate. Runs the project's checks and prints the verdict.

The gate decides "done". It runs the commands in .compass/CHECKS.md itself and
reads their exit codes; nothing an agent writes about its own work counts.

It does not guess what a command does. A check says which test files it runs
(`| files: a, b`), and only those files are locked. A command may not start its own
shell, because a failure inside one cannot be seen from outside.

Each command runs under `bash -e -o pipefail`, so the first step that fails fails the
check. Where bash does not stop on a failure (left of `||`, an `if` condition and the
like), every report names the check under `steps that can fail unseen`.

Commands (run from the project root, or pass --project DIR):
  init [--fix]                create .compass/ with BRIEF.md and CHECKS.md templates
  caps                        check the brief, the checks and the borrow list
  lock [--over-cap "why"]     freeze CHECKS.md and the test files its checks declare
  relock "why" [--over-cap "why"]
                              accept an edit to CHECKS.md or to a declared test file
  run                         run every check, record results, print PASS / FAIL
  block "why"                 record an honest dead end (needs a real reason)
  unblock                     clear the blocked state
  status [--hook]             print the current verdict without running anything

--over-cap records that the person said yes to more than 12 new checks in one slice.

Exit codes: 0 = PASS or BLOCKED, 1 = FAIL / STALE / not run, 2 = usage error.
Standard library only. No network. Works on Python 3.8+.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

CAPS = {"questions": 3, "brief_words": 300, "checks": 12, "borrow_words": 200,
        "block_reason_chars": 20, "relock_reason_chars": 12}
FIELDS = ("Goal:", "User:", "Done when:", "Not doing:")
CHECK_RE = re.compile(r"^- ([CF]\d+) \| (WHEN .+? THEN .+?) \| (run: (.+)|manual)\s*$")
SHAPE = "`- ID | WHEN ... THEN ... | run: <command> | files: <test files>` or `| manual`"
# A line that looks like an attempt at a check must parse. One that is skipped silently is a
# check that never runs while the gate still says PASS. Signs of an attempt:
#   an id and a bar at the start; `| run:`, `| manual` or `| files:` anywhere;
#   "when" followed by "then", in any case, anywhere on the line;
#   a line that starts with an id such as C2 or F1, with or without a list mark before it.
MARK = r"(?:[-*+>|\u2022#`]|\d+[.)]|\[.?\])"
#   a list item that starts with a longer id and a bar (`- AC-2 |`), or has two bars;
#   `run:` after a comma, a bracket, a dash or a full stop (`- Check 2: saving works, run: false`).
ATTEMPT_RE = re.compile(r"^\s*(?:[-*+>\u2022]\s*|\d+[.)]\s*)?(?:\[.?\]\s*)?[A-Za-z]{1,10}[-_ ]?\d+\s*\|")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+\S")
LOOSE_RUN_RE = re.compile(r"(?:^|[,;(.\u2013\u2014-])\s*run\s*:", re.I)
ATTEMPT_TAIL_RE = re.compile(r"\|\s*(?:run:|manual\b|files?\s*:)", re.I)
WHEN_RE, THEN_RE = re.compile(r"\bwhen\b", re.I), re.compile(r"\bthen\b", re.I)
ATTEMPT_ID_RE = re.compile(r"^(?:[\s_]|%s)*[CcFf]\d+(?!\w)" % MARK)
FILES_WORD_RE = re.compile(r"\|\s*files?\s*:", re.I)
FORMAT_LINE = ("Format: - ID | WHEN ... THEN ... | run: <command that exits 0 when true> "
               "| files: <test files the command runs, comma-separated>")
FORMAT_LINES = (FORMAT_LINE, "Format: - ID | WHEN ... THEN ... | run: <command that exits 0 when true>")
# Tool caches, never source: skipped at any depth, so a dev server in a monorepo package
# (apps/web/.next) does not make a PASS go STALE. Two plain names are skipped at the project
# root only, because `src/target/card.js` is source. Build and report output (coverage, dist,
# build, out) is never skipped: it is often the thing under test.
ALWAYS_SKIP = {".git", "node_modules", "__pycache__", ".next", ".turbo", ".cache", ".venv",
               ".pytest_cache", ".compass", ".nuxt", ".svelte-kit", "test-results", "playwright-report"}
ROOT_SKIP = {"venv", "target"}
SKIP_FILES = {".DS_Store"}
# Programs that take a command string. The gate runs each check under bash with -e and
# pipefail; a second shell started inside the command would not have them.
SHELL_RE = re.compile(r"^(?:ba|rba|z|da|k|mk|pdk|a|ya|fi|c|tc)?sh[\d.]*$")
WINDOWS_SHELLS = {"cmd", "pwsh", "powershell"}
WINDOWS_FLAG_RE = re.compile(r"^[-/](?:c|k|command|encodedcommand|ec?)$", re.I)
C_FLAG_RE = re.compile(r"^(?:-[A-Za-z]*c[A-Za-z]*|--call|--command)$")
# Other programs that hand a command string to a shell. Not a complete list (see the README).
STRING_RUNNERS = {"su", "script", "flock"}              # `-c` anywhere after the name
PACKAGE_RUNNERS = {"npx", "npm", "pnpm", "bunx", "yarn"}  # `-c` before the package: `npx -c "..."`
RAW_SHELL_RE = re.compile(
    r"(?<![\w./-])(?:/[\w./-]*/)?(?:ba|z|da|k|a)?sh[\"']?\s+"
    r"(?:[-+]\w*[oO]\s+\w+\s+|[-+][\w-]+\s+)*-[A-Za-z]*c[A-Za-z]*(?=[\s\"']|$)")
REDIRECT_RE = re.compile(r"^(?:\d*>>?&?\d*|&>>?|\d*<<?<?)")
PREFIX_WORDS = {"!", "{", "time", "command", "builtin", "exec", "nohup", "nice", "sudo", "if",
                "then", "else", "elif", "do", "while", "until"}
BAD_PATH_RE = re.compile(r"[`'\"*?\[\]{}|<>;&$\\\s]")
NOT_FOUND = (126, 127)
# dash, the `sh` of Debian and Ubuntu, ends with 2 and this line when the script is missing.
DASH_NO_FILE_RE = re.compile(r"^\S+: \d+: (?:cannot|can't) open .+: No such file", re.I | re.M)
# 141 = killed by SIGPIPE, 23 = curl "write error": the reader closed the pipe early.
PIPE_EXITS = (141, 23)
BROKEN_PIPE_RE = re.compile(r"broken ?pipe|EPIPE", re.I)
USE_A_SCRIPT = ("put that logic in a script file, run the file, and declare it: "
                "`| run: sh tests/check.sh | files: tests/check.sh`")
BRIEF_TEMPLATE = """# Brief

Goal: 
User: 
Done when: 
Not doing: 

ASSUMED: 
"""
CHECKS_TEMPLATE = """# Checks

One line per check. C = normal behaviour, F = what happens when it goes wrong.
%s
`files:` names the test files the command runs, so the gate can lock them. Leave it off only when the command runs no test file.
Use `manual` in place of `run: ...` only for things a command cannot see.

- C1 | WHEN ... THEN ... | run:  | files: 
- F1 | WHEN ... THEN ... | run:  | files: 
""" % FORMAT_LINE


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path, obj):
    path.write_text(json.dumps(obj, indent=1, sort_keys=True), encoding="utf-8")


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# --- reading a command without running it ------------------------------------------------

def scan(cmd):
    """Split a command the way a shell does, at unquoted `|`, `||`, `&&`, `;` and line breaks.
    Returns the segments and what was seen outside quotes: the positions of single pipes, a
    background `&`, an opening bracket that is not `$(`, and a quote that never closes."""
    seen = {"segments": [], "pipes": [], "background": False, "paren": False, "raw": []}
    cur, quote, i = [], None, 0
    while i < len(cmd):
        ch, nxt = cmd[i], cmd[i + 1:i + 2]
        if ch == "\\" and quote != "'" and nxt:
            cur.append(cmd[i:i + 2])
            i += 2
            continue
        cut = False
        if quote:
            quote = None if ch == quote else quote
            cur.append(ch)
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif ch == "(" and cmd[i - 1:i] != "$":
            seen["paren"] = True
            cur.append(ch)
        elif ch == "&" and nxt == "&":
            cut, i = True, i + 1
        elif ch == "&" and (cmd[i - 1:i] in ("<", ">") or nxt == ">"):
            cur.append(ch)                              # a redirect such as 2>&1, not a separator
        elif ch == "&":
            seen["background"] = cut = True
        elif ch == "|" and nxt == "|":
            cut, i = True, i + 1
        elif ch == "|":
            seen["pipes"].append(i)
            cut = True
            if nxt == "&":                              # `|&` is a pipe that carries stderr too
                i += 1
        elif ch in ";\n":
            cut = True
        else:
            cur.append(ch)
        if cut:
            # raw: each piece with the separator after it; a line break counts as `;`
            op = ";" if ch in ";\n" else ("&&" if ch == "&" and nxt == "&" else
                                          "||" if ch == "|" and nxt == "|" else ch)
            seen["raw"].append(("".join(cur), op))
            cur = []
        i += 1
    seen["raw"].append(("".join(cur), ""))
    seen["segments"] = [part for part, _ in seen["raw"] if part.strip()]
    seen["open_quote"] = quote is not None
    return seen


def shell_words(segment):
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def command_words(words):
    """The words of one segment from its command word on: assignments and wrappers such as
    `env X=1`, `timeout 20`, `exec` and `!` are stepped over."""
    i = 0
    while i < len(words):
        word = words[i]
        if re.match(r"^\w+=", word) or word in PREFIX_WORDS:
            i += 1
        elif word in ("env", "timeout"):
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 2 if words[i] in ("-u", "-k", "-s", "--unset", "--signal", "--kill-after") else 1
            if word == "timeout":
                i += 1                                  # the duration
        else:
            break
    return words[i:]


def is_shell(word):
    """True for `sh`, `bash`, `/bin/zsh` and the like. `tests/dash` is a folder, not a shell."""
    word = word.lstrip("\\")
    if "/" in word and not word.startswith("/"):
        return False
    base = os.path.basename(word).lower()
    base = base[:-4] if base.endswith(".exe") else base
    return bool(SHELL_RE.match(base)) or base in WINDOWS_SHELLS


def shell_use(rest):
    """What a shell does with the words after its name. Returns (takes a command string or
    its input as commands, runs a script file)."""
    i = 0
    while i < len(rest):
        word = rest[i]
        if word == "--":
            return False, i + 1 < len(rest)
        redirect = REDIRECT_RE.match(word)
        if redirect and "<" in redirect.group(0):
            return True, False                          # `sh < file`, `bash <<< "..."`
        if redirect:
            i += 2 if word[-1] == ">" else 1            # `> file` names its target in the next word
        elif WINDOWS_FLAG_RE.match(word) and (word[0] == "/" or len(word) > 2):
            return True, False
        elif len(word) > 1 and word[0] in "-+":
            flags = word[1:]
            if word.startswith("--"):
                i += 2 if word in ("--rcfile", "--init-file") else 1
            elif word[0] == "-" and ("c" in flags or "s" in flags):
                return True, False
            else:
                i += 2 if flags[-1] in "oO" else 1
        else:
            return False, True
    return False, False


def command_problems(cmd):
    """Reasons the gate will not run this command, as short phrases. Empty when it is fine."""
    seen, found = scan(cmd), []

    def add(reason):
        if reason not in found:
            found.append(reason)

    if seen["open_quote"]:
        add("a quote is never closed")
    if seen["background"]:
        add("`&` runs a command in the background, where its failure is lost")
    if seen["paren"]:
        add("`( ... )` starts a subshell or a function")
    nested = ("it starts its own shell on a command string or on its input (such as `sh -c`), "
              "where a failure before a `|` is hidden")
    for segment in seen["segments"]:
        words = shell_words(segment)
        head = command_words(words)
        if head and head[0] == "eval":
            add("`eval` runs a command string")
        if head and head[0] == "trap":
            add("`trap` can replace the exit code the gate reads")
        # anywhere in the segment, so `x) set +e` in a `case` and `function f { set +e` are seen too
        for n, word in enumerate(words):
            after = words[n + 1:]
            if ((word == "set" and any(w.startswith("+") or "$" in w or "`" in w for w in after))
                    or (word == "shopt" and any(re.match(r"^-\w*u", w) for w in after[:2]))):
                add("`%s` switches off the failure checks the gate runs each command with"
                    % " ".join([word] + after[:2]))
        if head and re.match(r"(?i)^files?:", head[0]):
            add("`files:` goes last, after a single ` | `")
        if head and is_shell(head[0]) and not any(shell_use(head[1:])):
            add("a shell with no script file reads its commands from its input")
        for n, word in enumerate(words):
            rest = words[n + 1:]
            if word == "env" and any(r.startswith(("-S", "--split-string")) for r in rest[:3]):
                add(nested)
            if is_shell(word) and shell_use(rest)[0]:
                add(nested)
            if word in PACKAGE_RUNNERS:
                while rest and (rest[0].startswith("-") or rest[0] in ("exec", "x", "dlx")):
                    if C_FLAG_RE.match(rest[0]):
                        add(nested)
                    rest = rest[1:]
            elif word in STRING_RUNNERS and any(C_FLAG_RE.match(r) for r in rest):
                add(nested)
        if head[1:] and ("$" in head[0] or "`" in head[0]) and C_FLAG_RE.match(head[1]):
            add("a computed command followed by `%s` may start a shell; name the program" % head[1])
    if RAW_SHELL_RE.search(cmd):
        add(nested)
    return found


STEP_WORDS = {"do", "then", "else", "{", "time"}
CONDITION_WORDS = {"if", "elif", "while", "until"}
LEAVE_WORDS = {"exit", "exec", "return", "break", "continue"}
FAIL_WORDS_RE = re.compile(r"^\s*(?:exit\s+[1-9]\d*|false)\s*$")
CLOSER_RE = re.compile(r"^(?:(?:done|fi|esac)(?=$|[<>&|0-9])|\})")


def plain_left(part, upto, cmd):
    """True when everything left of this `||` in its step is plain commands. bash ignores `-e`
    inside a loop, a group or a function body that stands left of `||`, so `done || exit 1`
    hides a failing step exactly as `done || true` does."""
    for text, _ in part[:upto + 1]:
        words = shell_words(text)
        while words and words[0] in STEP_WORDS:
            words = words[1:]
        # a closing word stands first in its segment: `done`, `done>log`, `}</dev/null`, `fi 2>&1`
        if words and CLOSER_RE.match(words[0]):
            return False
    for seg in scan(cmd)["segments"]:                     # a function defined anywhere may be what is called
        words = shell_words(seg)
        while words and words[0] in STEP_WORDS:
            words = words[1:]
        if words and words[0] == "function":
            return False
    return True
SUBSTITUTION_RE = re.compile(r"\$\((?!\()|`")
PLAIN_ASSIGNMENT_RE = re.compile(r"^\s*\w+=\"?(?:\$\(.*\)|`[^`]*`)\"?\s*$", re.S)


def blind_spots(cmd):
    """Places in a command where `bash -e` does not stop on a failure, as short phrases.
    The gate still runs such a command; every report names the check, so a PASS is never
    silent about them. A step is what stands between `;` or line breaks."""
    steps, step = [], []
    for text, op in scan(cmd)["raw"]:
        step.append((text, op))
        if op in (";", ""):
            if any(t.strip() for t, _ in step):
                steps.append(step)
            step = []
    found = []

    def add(reason):
        if reason not in found:
            found.append(reason)

    for n, part in enumerate(steps):
        last = n == len(steps) - 1
        for k, (text, op) in enumerate(part):
            # `a || exit 1` only spells the failure out, and only for a plain command `a`;
            # any other right-hand side, or a loop, group or function on the left, can hide it
            if op == "||" and not (FAIL_WORDS_RE.match(part[k + 1][0] if k + 1 < len(part) else "")
                                   and plain_left(part, k, cmd)):
                add("left of `||`")
            if op == "&&" and len(steps) > 1:
                add("left of `&&`")
            words = shell_words(text)
            while words and (words[0] in STEP_WORDS or re.match(r"^\w+=", words[0])):
                words = words[1:]
            first = words[0] if words else ""
            if first in CONDITION_WORDS:
                add("`%s` condition" % first)
            elif k == 0 and not last and first in ("!", "[["):
                add("`%s` before the last step" % first)
            elif k == 0 and not last and first in LEAVE_WORDS:
                add("steps after `%s`" % first)
        whole = "".join(text + op for text, op in part).rstrip(";")
        if not last and SUBSTITUTION_RE.search(re.sub(r"'[^']*'", "", whole)) and not PLAIN_ASSIGNMENT_RE.match(whole):
            add("inside `$( )` before the last step")
    return found


def parse_files(raw):
    """Read the list after `files:`. Returns (project-relative paths, problem)."""
    names = []
    for part in raw.split(","):
        name = part.strip()
        if not name:
            return [], "`files:` has an empty name: write `| files: tests/a.py, tests/b.py`"
        if BAD_PATH_RE.search(name):
            return [], ("`files:` takes plain paths separated by commas, with no spaces, quotes "
                        "or patterns; got %r" % name)
        if name.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", name):
            return [], "`files:` paths are relative to the project root; got %r" % name
        parts = [piece for piece in name.split("/") if piece not in ("", ".")]
        if ".." in parts or not parts:
            return [], "`files:` paths stay inside the project; got %r" % name
        if name.endswith("/"):
            return [], "`files:` names files, not folders; list the files in %r" % name
        if "/".join(parts) not in names:
            names.append("/".join(parts))
    return names, None


def split_files(raw):
    """Split `command | files: a, b` at the last unquoted bar. Returns (command, files, problem)."""
    pipes = scan(raw)["pipes"]
    for n, at in enumerate(pipes):
        m = re.match(r"\s*files?\s*:(.*)$", raw[at + 1:], re.I)
        if not m:
            continue
        if n != len(pipes) - 1:
            return None, [], "`files:` goes last, after the whole command"
        if not re.match(r"\s*files:", raw[at + 1:]):
            return None, [], "write `| files: a, b` in lower case"
        names, problem = parse_files(m.group(1))
        command = raw[:at].strip()
        return command, names, problem if command else None
    return raw.strip(), [], None


def is_attempt(line):
    if ATTEMPT_RE.match(line) or ATTEMPT_TAIL_RE.search(line) or ATTEMPT_ID_RE.match(line):
        return True
    if LOOSE_RUN_RE.search(line) or (LIST_ITEM_RE.match(line) and line.count("|") >= 2):
        return True
    when = WHEN_RE.search(line)
    return bool(when and THEN_RE.search(line, when.end()))


def parse_checks(text):
    """Return (checks, errors). A line that looks like a check and does not parse is an error."""
    checks, errors, seen = [], [], set()
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip() in FORMAT_LINES:
            continue
        m = CHECK_RE.match(line)
        if not m and not is_attempt(line):
            continue
        cmd, files, problem = None, [], None
        if not m:
            problem = "is not " + SHAPE
        elif FILES_WORD_RE.search(m.group(2)):
            problem = "has `files:` in the wrong place: it goes last, after `run: <command>`"
        elif m.group(4) is not None:
            cmd, files, problem = split_files(m.group(4))
            if not problem and not cmd:
                problem = "is not %s (the command is empty)" % SHAPE
            problem = problem and (problem if problem.startswith("is not") else "has a problem: " + problem)
        if problem:
            errors.append("line %d %s" % (n, problem))
            continue
        cid = m.group(1)
        if cid in seen:
            errors.append("duplicate id %s" % cid)
        seen.add(cid)
        checks.append({"id": cid, "text": m.group(2).strip(), "cmd": cmd, "files": files})
    return checks, errors


def walk_files(root, links=None):
    """Every project file, in a stable order, without the folders tools rewrite. A folder
    that is a symbolic link is not entered (it may loop, or hold a whole disk); it is added
    to `links` so the caller can fingerprint where it points and report it."""
    top = str(root)
    for folder, dirs, files in os.walk(top):
        skip = ALWAYS_SKIP | ROOT_SKIP if folder == top else ALWAYS_SKIP
        keep = []
        for d in sorted(d for d in dirs if d not in skip):
            if os.path.islink(os.path.join(folder, d)):
                if links is not None:
                    links.append(Path(folder, d))
            else:
                keep.append(d)
        dirs[:] = keep
        for name in sorted(files):
            if name not in SKIP_FILES:
                yield Path(folder, name)


def link_target(root, link):
    """(where a linked folder points, True when that is outside the project). Inside the
    project the target is given relative to the root, so moving the project changes nothing."""
    real, top = os.path.realpath(str(link)), os.path.realpath(str(root))
    if real == top or real.startswith(top + os.sep):
        return os.path.relpath(real, top), False
    return real, True


def linked_folders(root):
    """Linked folders that point outside the project, as `name -> target`. Files reached
    through them are not fingerprinted, so every report lists them."""
    links = []
    for _ in walk_files(root, links):
        pass
    found = []
    for link in links:
        target, outside = link_target(root, link)
        if outside:
            found.append("%s -> %s" % (link.relative_to(root), target))
    return found


def fingerprint(root):
    """Hash of the project's files, so a result cannot outlive the build it tested."""
    h, count, links = hashlib.sha256(), 0, []
    for p in walk_files(root, links):
        try:
            st = p.stat()
            h.update(str(p.relative_to(root)).encode())
            if st.st_size <= 2_000_000 and count < 5000:
                h.update(sha(p.read_bytes()).encode())
            else:
                h.update(("%d:%d" % (st.st_size, int(st.st_mtime))).encode())
            count += 1
        except OSError:
            continue
    for link in links:
        # Where the link points is part of the build: pointing it elsewhere makes a PASS stale.
        h.update(("%s -> %s" % (link.relative_to(root), link_target(root, link)[0])).encode())
    return h.hexdigest()[:16]


def check_hash(c, hashes):
    """Identity of one check: id, text, command, and each declared test file with the hash it
    was locked at. Editing any of them makes it a new check that has never been seen failing."""
    files = {f: hashes.get(f) for f in c.get("files", [])}
    return sha(json.dumps([c["id"], c["text"], c["cmd"], files], sort_keys=True).encode())[:12]


def seal(record):
    body = {k: record[k] for k in ("build", "checks_sha", "results", "verdict")}
    if record.get("base_url"):
        body["base_url"] = record["base_url"]
    return sha(json.dumps(body, sort_keys=True).encode())[:16]


class Project:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.dir = self.root / ".compass"
        self.brief, self.checks = self.dir / "BRIEF.md", self.dir / "CHECKS.md"
        self.borrow = self.dir / "BORROW.md"
        self.lock, self.last = self.dir / "lock.json", self.dir / "last-run.json"
        self.red, self.blocked = self.dir / "seen-failing.json", self.dir / "BLOCKED.md"

    def checks_sha(self):
        return sha(self.checks.read_bytes())

    def file_sha(self, rel):
        """Hash of a declared file, or None when it is not there (or is a folder)."""
        try:
            return sha((self.root / rel).read_bytes())
        except OSError:
            return None

    def on_disk(self, checks):
        """{declared file: hash} for every declared test file that exists now."""
        found = {}
        for c in checks:
            for f in c["files"]:
                digest = self.file_sha(f)
                if digest:
                    found[f] = digest
        return found

    def identities(self, checks, hashes):
        return {c["id"]: check_hash(c, hashes) for c in checks}

    def new_checks(self, checks):
        """Checks that count against the slice cap: every check that was not there, word for
        word and with the same test files, at the last PASS. Returns (ids, True if a PASS exists)."""
        baseline = (load(self.lock) or {}).get("baseline") or {}
        if isinstance(baseline, list):                  # locks written before identities were kept
            baseline = {cid: "*" for cid in baseline}
        current = self.identities(checks, self.on_disk(checks))
        return [c["id"] for c in checks if baseline.get(c["id"]) not in ("*", current[c["id"]])], bool(baseline)

    def lock_problem(self):
        lock = load(self.lock)
        if not self.checks.is_file():
            return "no .compass/CHECKS.md (run: gate.py init)"
        if not lock:
            return "checks are not locked (run: gate.py lock)"
        if lock.get("sha256") != self.checks_sha():
            return 'CHECKS.md changed since lock (run: gate.py relock "why")'
        edited = sorted(f for f, digest in lock.get("files", {}).items()
                        if self.file_sha(f) not in (None, digest))
        gone = sorted(f for f in lock.get("files", {}) if self.file_sha(f) is None)
        if edited or gone:
            what = "; ".join(part for part in (
                "edited: " + ", ".join(edited) if edited else "",
                "deleted: " + ", ".join(gone) if gone else "") if part)
            return 'test files changed since lock (%s) (run: gate.py relock "why")' % what
        return None


def cmd_init(p, args):
    p.dir.mkdir(exist_ok=True)
    made = []
    for path, text in ((p.brief, BRIEF_TEMPLATE), (p.checks, CHECKS_TEMPLATE)):
        if path == p.brief and args.fix:
            continue
        if not path.exists():
            path.write_text(text, encoding="utf-8")
            made.append(path.name)
    print("created: " + (", ".join(made) or "nothing (files already exist)"))
    return 0


def check_problems(p, checks):
    """Problems inside single checks: a command the gate will not run, a declared folder."""
    problems = []
    for c in checks:
        for reason in command_problems(c["cmd"] or ""):
            problems.append("%s: %s; %s" % (c["id"], reason, USE_A_SCRIPT))
        for f in c["files"]:
            if (p.root / f).is_dir():
                problems.append("%s: `files:` names a folder (%s); list the files in it" % (c["id"], f))
    return problems


def caps_problems(p, command="relock", over_cap=False):
    problems = []
    if p.brief.is_file():
        text = p.brief.read_text(encoding="utf-8")
        words = len(text.split())
        if words > CAPS["brief_words"]:
            problems.append("brief is %d words (cap %d)" % (words, CAPS["brief_words"]))
        for f in FIELDS:
            m = re.search(r"^%s[ \t]*(\S.*)$" % re.escape(f), text, re.M)
            if not m:
                problems.append("brief has no `%s` line with content" % f)
        q = len(re.findall(r"^Q:", text, re.M))
        if q > CAPS["questions"]:
            problems.append("%d open questions (cap %d)" % (q, CAPS["questions"]))
    if p.borrow.is_file():
        words = len(p.borrow.read_text(encoding="utf-8").split())
        if words > CAPS["borrow_words"]:
            problems.append("borrow list is %d words (cap %d)" % (words, CAPS["borrow_words"]))
    if not p.checks.is_file():
        return problems + ["no .compass/CHECKS.md"]
    checks, errors = parse_checks(p.checks.read_text(encoding="utf-8"))
    problems += errors + check_problems(p, checks)
    if not checks:
        problems.append("no checks")
    # The cap is per slice. A check counts as new unless it was there, unchanged, at the last
    # PASS. Going over needs the person's yes, recorded with --over-cap.
    new, passed_before = p.new_checks(checks)
    allowed = max(CAPS["checks"], (load(p.lock) or {}).get("allow_new", 0))
    if len(new) > allowed and not over_cap:
        problems.append("%d %s (cap %d for one slice). With the person's yes: gate.py %s --over-cap \"why\"" % (
            len(new), "new checks since the last PASS" if passed_before else "checks", CAPS["checks"],
            command if load(p.lock) else "lock"))
    if not any(c["cmd"] for c in checks):
        problems.append("no check has a command; a manual check alone cannot pass the gate")
    if p.brief.is_file() and len(checks) >= 3 and not any(c["id"].startswith("F") for c in checks):
        problems.append("no F check (what happens when it goes wrong)")
    return problems


def cmd_caps(p, args):
    problems = caps_problems(p)
    for line in problems:
        print("CAP: " + line)
    print("caps: %s" % ("FAIL" if problems else "OK"))
    return 1 if problems else 0


def undeclared(checks):
    return [c["id"] for c in checks if c["cmd"] and not c["files"]]


def unseen_steps(checks):
    return ["%s (%s)" % (c["id"], ", ".join(blind_spots(c["cmd"])))
            for c in checks if c["cmd"] and blind_spots(c["cmd"])]


def print_limits(p, checks):
    """The lines every lock and every report carries: what this gate cannot see here."""
    if undeclared(checks):
        print("test files not declared (edits to the test cannot be detected): " + ", ".join(undeclared(checks)))
    if unseen_steps(checks):
        print("steps that can fail unseen (bash -e does not stop on them): " + "; ".join(unseen_steps(checks)))
    links = linked_folders(p.root)
    if links:
        print("linked folders not watched (edits through them cannot be detected): " + "; ".join(links))


def describe_lock(p, checks, files):
    """Say what the lock covers, so nobody has to guess which tests can still be edited."""
    print("locked %d checks and %d test file(s)%s" % (
        len(checks), len(files), (": " + ", ".join(sorted(files))) if files else ""))
    waiting = ["%s (%s)" % (c["id"], ", ".join(f for f in c["files"] if f not in files))
               for c in checks if any(f not in files for f in c["files"])]
    if waiting:
        print("declared but not written yet: %s (the check is not ready until the file exists; "
              "the gate locks it the first time it finds it)" % ", ".join(waiting))
    print_limits(p, checks)


def over_cap_entry(p, checks, reason):
    """The record of a yes to more than the cap, or None when the count is within it."""
    new, _ = p.new_checks(checks)
    if len(new) <= CAPS["checks"]:
        print("not over the cap (%d new checks, cap %d): --over-cap was not needed and is not recorded"
              % (len(new), CAPS["checks"]))
        return None
    return {"at": now(), "reason": reason, "new": len(new)}


def short_reason(reason, what):
    if len((reason or "").strip()) >= CAPS["relock_reason_chars"]:
        return False
    print("%s needs a real reason (%d+ characters), for example %s" % (
        what, CAPS["relock_reason_chars"],
        '"new slice: login"' if what == "relock" else '"owner said yes to 15 checks for checkout"'))
    return True


def cmd_lock(p, args):
    if args.over_cap is not None and short_reason(args.over_cap, "--over-cap"):
        return 2
    problems = caps_problems(p, "lock", over_cap=args.over_cap is not None)
    if problems:
        for line in problems:
            print("CAP: " + line)
        print("not locked: fix the lines above first")
        return 1
    if load(p.lock):
        print('already locked (to accept an edit: gate.py relock "why")')
        return 1
    checks, _ = parse_checks(p.checks.read_text(encoding="utf-8"))
    relocks = []
    if p.last.exists() or p.red.exists():
        # The lock vanished after checks had run. Recreate it, but leave a mark every later
        # report shows, and forget earlier runs so no old result vouches for the new checks.
        relocks.append({"at": now(),
                        "reason": "lock.json was missing after checks had already run; recreated",
                        "added": [], "removed": [], "changed": ["unknown"]})
        for stale in (p.last, p.red):
            if stale.exists():
                stale.unlink()
        print("WARNING: lock.json was missing after earlier runs; this is recorded in every report")
    files = p.on_disk(checks)
    lock = {"sha256": p.checks_sha(), "locked_at": now(), "checks": p.identities(checks, files),
            "files": files, "baseline": {}, "allow_new": 0, "over_cap": [], "relocks": relocks}
    entry = over_cap_entry(p, checks, args.over_cap.strip()) if args.over_cap is not None else None
    if entry:
        lock.update(over_cap=[entry], allow_new=entry["new"])
    save(p.lock, lock)
    describe_lock(p, checks, files)
    return 0


def cmd_relock(p, args):
    lock = load(p.lock)
    if not lock:
        print("nothing to relock (run: gate.py lock)")
        return 1
    reason = args.reason if args.reason is not None else args.over_cap
    if reason is None:
        print('relock needs a reason: gate.py relock "why"')
        return 2
    if short_reason(reason, "relock") or (args.over_cap is not None and short_reason(args.over_cap, "--over-cap")):
        return 2
    problems = caps_problems(p, "relock", over_cap=args.over_cap is not None)
    if problems:
        for line in problems:
            print("CAP: " + line)
        return 1
    checks, _ = parse_checks(p.checks.read_text(encoding="utf-8"))
    files = p.on_disk(checks)
    new, old, was = p.identities(checks, files), lock.get("checks", {}), lock.get("files", {})
    entry = {"at": now(), "reason": reason.strip(),
             "added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new)),
             "changed": sorted(k for k in new if k in old and new[k] != old[k]),
             "files": sorted(f for f in set(files) | set(was) if files.get(f) != was.get(f))}
    over = over_cap_entry(p, checks, args.over_cap.strip()) if args.over_cap is not None else None
    if over:
        lock.setdefault("over_cap", []).append(over)
        lock["allow_new"] = over["new"]
    lock.update(sha256=p.checks_sha(), checks=new, files=files)
    lock.setdefault("relocks", []).append(entry)
    save(p.lock, lock)
    print("relocked: added %s, removed %s, changed %s, test files %s" % tuple(
        entry[k] or "none" for k in ("added", "removed", "changed", "files")))
    if p.blocked.exists():
        # The recorded dead end described the old checks. It has to be stated again if it still holds.
        p.blocked.unlink()
        print("cleared BLOCKED: the checks changed; block again if the dead end still applies")
    describe_lock(p, checks, files)
    return 0


def run_one(p, c, timeout, bash):
    """Run one check command. Returns (exit code, output tail, seconds)."""
    start = time.time()
    posix = os.name != "nt"
    # pipefail: `failing-test | tee log` must fail. Plain sh would report tee's exit code.
    # -e: in `test-a; test-b` a failing test-a must fail the check, not only the last step.
    if bash:
        command = [bash, "-e", "-o", "pipefail", "-c", c["cmd"]]
    elif posix:
        command = [shutil.which("sh") or "/bin/sh", "-e", "-c", c["cmd"]]
    else:
        command = c["cmd"]
    proc = subprocess.Popen(command, shell=isinstance(command, str), cwd=str(p.root), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", start_new_session=posix)
    try:
        out, _ = proc.communicate(timeout=timeout)
        code, tail = proc.returncode, out[-300:]
    except subprocess.TimeoutExpired:
        # Kill the whole group so a hung server or watcher does not outlive the check.
        if posix:
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        proc.communicate()
        code, tail = 124, "timeout after %ds" % timeout
    return code, tail.strip(), round(time.time() - start, 1)


def run_all(p, checks, ids, timeout, seen_red):
    """Run every check that is ready. A check whose declared test file is missing is not run.
    A failure counts as "seen failing" only when the command ran and said no: a command that
    is not installed, or a pipe closed early, is a broken check, not a red one."""
    results = []
    bash = shutil.which("bash") if os.name != "nt" else None
    for c in checks:
        if not c["cmd"]:
            results.append({"id": c["id"], "status": "manual"})
            continue
        missing = [f for f in c["files"] if p.file_sha(f) is None]
        if missing:
            results.append({"id": c["id"], "hash": ids[c["id"]], "status": "not ready", "exit": None,
                            "seconds": 0.0, "tail": "declared test file missing: %s (not run; this "
                            "does not count as seeing the check fail)" % ", ".join(missing)})
            continue
        piped, note = bool(scan(c["cmd"])["pipes"]), None
        if piped and not bash:
            # Without pipefail the exit code of `failing-test | cat` is cat's: a silent pass.
            code, tail, seconds = 126, "", 0.0
            note = ("not run: no bash on this machine, so a failure before a `|` would be hidden; "
                    "rewrite the check without a pipe, for example as a small test file")
        else:
            code, tail, seconds = run_one(p, c, timeout, bash)
            if code == 0:
                pass
            elif code in NOT_FOUND or (code == 2 and DASH_NO_FILE_RE.search(tail)):
                note = ("command not found or not runnable; this does not count as seeing the "
                        "check fail")
            elif piped and (code in PIPE_EXITS or BROKEN_PIPE_RE.search(tail)):
                note = ("exit %d in a pipe: a reader such as `grep -q` or `head` closed it early, "
                        "which is not the check failing; use `grep PATTERN >/dev/null`" % code)
            else:
                seen_red.add(ids[c["id"]])
        if note:
            tail = (tail + "\n" if tail else "") + note
        results.append({"id": c["id"], "hash": ids[c["id"]],
                        "status": "pass" if code == 0 else "fail", "exit": code,
                        "seconds": seconds, "tail": tail})
    return results


def not_passing(results):
    return [r["id"] for r in results if r["status"] not in ("pass", "manual")]


def cmd_run(p, args):
    problem = p.lock_problem()
    if problem:
        print("FAIL: " + problem)
        return 1
    checks, errors = parse_checks(p.checks.read_text(encoding="utf-8"))
    errors = errors + check_problems(p, checks)
    if errors or not any(c["cmd"] for c in checks):
        print("FAIL: " + "; ".join(errors or ["no check has a command"]))
        return 1
    lock = load(p.lock)
    files = lock.setdefault("files", {})
    fresh = sorted(f for f, digest in p.on_disk(checks).items() if f not in files)
    if fresh:
        # A declared test file is accepted once, as it is the first time the gate finds it.
        # From here on an edit to it needs a relock, like an edit to the check line itself.
        files.update((f, p.file_sha(f)) for f in fresh)
        lock["checks"] = p.identities(checks, files)
        save(p.lock, lock)
        print("first sight, now locked: " + ", ".join(fresh))
    ids = p.identities(checks, files)
    seen_red = set(load(p.red, []))
    before = fingerprint(p.root)
    results = run_all(p, checks, ids, args.timeout, seen_red)
    if not not_passing(results) and fingerprint(p.root) != before:
        # The checks changed project files, so a later check may have undone an earlier pass.
        print("checks changed project files; running them a second time to confirm")
        results = run_all(p, checks, ids, args.timeout, seen_red)
    record = {"at": now(), "build": fingerprint(p.root), "checks_sha": p.checks_sha(),
              "results": results, "verdict": "FAIL" if not_passing(results) else "PASS"}
    if os.environ.get("BASE_URL"):
        record["base_url"] = os.environ["BASE_URL"]
    record["seal"] = seal(record)
    save(p.red, sorted(seen_red))
    save(p.last, record)
    if record["verdict"] == "PASS":
        # A PASS ends the slice: the next slice's cap counts only checks added or changed after this.
        lock.update(baseline=ids, allow_new=0)
        save(p.lock, lock)
        if p.blocked.exists():
            p.blocked.unlink()
    return report(p)


def cmd_block(p, args):
    reason = args.reason.strip()
    if len(reason) < CAPS["block_reason_chars"]:
        print("block needs a real reason (%d+ characters): what is missing, and what was tried"
              % CAPS["block_reason_chars"])
        return 2
    if not p.dir.is_dir():
        print("no .compass/ here (run: gate.py init)")
        return 1
    last = load(p.last) or {}
    p.blocked.write_text("# Blocked\n\nWhen: %s\nReason: %s\nChecks not passing: %s\n" % (
        now(), reason, ", ".join(not_passing(last.get("results", []))) or "not run"), encoding="utf-8")
    return report(p)


def cmd_unblock(p, args):
    if p.blocked.exists():
        p.blocked.unlink()
    return report(p)


def verdict(p):
    """Return (word, detail, record). The word is PASS, BLOCKED, FAIL, STALE or NOT RUN."""
    if p.blocked.is_file():
        m = re.search(r"^Reason: (.+)$", p.blocked.read_text(encoding="utf-8"), re.M)
        return "BLOCKED", m.group(1) if m else "no reason recorded", load(p.last)
    problem = p.lock_problem()
    if problem:
        return "FAIL", problem, None
    record = load(p.last)
    if not record:
        return "NOT RUN", "no run recorded (run: gate.py run)", None
    if record.get("seal") != seal(record):
        return "FAIL", "last-run.json was edited by hand (run: gate.py run)", None
    if record.get("checks_sha") != p.checks_sha() or record.get("build") != fingerprint(p.root):
        return "STALE", "files changed since the last run (run: gate.py run)", record
    failed = [r["id"] for r in record["results"] if r["status"] == "fail"]
    waiting = [r["id"] for r in record["results"] if r["status"] == "not ready"]
    detail = " | ".join(part for part in ("failing: " + ", ".join(failed) if failed else "",
                                          "not ready: " + ", ".join(waiting) if waiting else "") if part)
    return record["verdict"], detail, record


def report(p):
    word, detail, record = verdict(p)
    if record:
        seen_red = set(load(p.red, []))
        for r in record["results"]:
            extra = ""
            if r["status"] == "fail":
                extra = "  exit %s  %s" % (r["exit"], r["tail"].splitlines()[-1] if r["tail"] else "")
            elif r["status"] == "not ready":
                extra = "  " + r["tail"]
            print("  %-4s %s%s" % (r["id"], r["status"], extra))
        manual = [r["id"] for r in record["results"] if r["status"] == "manual"]
        never = [r["id"] for r in record["results"]
                 if r["status"] == "pass" and r.get("hash") not in seen_red]
        if manual:
            print("not verified (manual): " + ", ".join(manual))
        if never:
            print("never seen failing (may not test anything): " + ", ".join(never))
        if record.get("base_url"):
            print("run with BASE_URL=" + record["base_url"])
    print_limits(p, parse_checks(p.checks.read_text(encoding="utf-8"))[0] if p.checks.is_file() else [])
    lock = load(p.lock) or {}
    for e in lock.get("relocks", []):
        print("relock: %s | removed %s | changed %s%s" % (
            e["reason"], ",".join(e["removed"]) or "none", ",".join(e["changed"]) or "none",
            (" | test files " + ",".join(e["files"])) if e.get("files") else ""))
    for e in lock.get("over_cap", []):
        print("over cap: %d new checks in one slice (cap %d) | %s" % (e["new"], CAPS["checks"], e["reason"]))
    passed = sum(1 for r in (record or {}).get("results", []) if r["status"] == "pass")
    total = sum(1 for r in (record or {}).get("results", []) if r["status"] != "manual")
    line = "%s %d/%d" % (word, passed, total) if record and word in ("PASS", "FAIL") else word
    print("GATE: " + line + ((" | " + detail) if detail else ""))
    return 0 if word in ("PASS", "BLOCKED") else 1


def cmd_status(p, args):
    if not args.hook:
        return report(p)
    # Stop-hook mode: stay silent unless this project uses the gate and it is not passing.
    if not p.checks.is_file():
        return 0
    try:
        if not sys.stdin.isatty() and json.loads(sys.stdin.read() or "{}").get("stop_hook_active"):
            return 0
    except (ValueError, OSError):
        pass
    word, detail, _ = verdict(p)
    if word not in ("PASS", "BLOCKED"):
        print(json.dumps({"decision": "block", "reason":
              "Build Compass gate is %s (%s). Run gate.py run and fix what fails, or record an "
              'honest dead end with gate.py block "why".' % (word, detail)}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".", help="project root (default: current folder)")
    sub = ap.add_subparsers(dest="command")
    over = "record the person's yes to more than %d new checks in one slice" % CAPS["checks"]
    sub.add_parser("init").add_argument("--fix", action="store_true", help="checks only, no brief")
    sub.add_parser("caps")
    sub.add_parser("lock").add_argument("--over-cap", metavar="WHY", help=over)
    relock = sub.add_parser("relock")
    relock.add_argument("reason", nargs="?")
    relock.add_argument("--over-cap", metavar="WHY", help=over)
    sub.add_parser("run").add_argument("--timeout", type=int, default=300, help="seconds per check")
    sub.add_parser("block").add_argument("reason")
    sub.add_parser("unblock")
    sub.add_parser("status").add_argument("--hook", action="store_true")
    args = ap.parse_args(argv)
    if not args.command:
        ap.print_help()
        return 2
    return globals()["cmd_" + args.command](Project(args.project), args)


if __name__ == "__main__":
    sys.exit(main())
