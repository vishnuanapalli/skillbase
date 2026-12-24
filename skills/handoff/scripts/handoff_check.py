#!/usr/bin/env python3
"""Check a project's state file before a clear, a compact or a model switch, and again on resume.

  handoff_check.py [FILE] [--root DIR] [--max-lines N] [--max-words N]
                   [--ignore PATTERN]... [--newer-than PATH]...

FILE defaults to STATUS.md in the root. The root defaults to FILE's folder, or to the current
folder when no FILE is given.

A gate, not a judge. It checks what a script can check:

  H1  the file is there, is text (UTF-8, or UTF-16 with its mark) and is not empty
  H2  six `##` sections, once each, each with something in it:
        Decided, Method, Done, Not done, Blocked, Not verified
      A heading may say more after the name: `## Not done (in order)` counts.
  H3  no section holds only a placeholder (TODO, TBD, ...), and only Blocked may say just "None"
  H4  a date (YYYY-MM-DD) stands above the first `##` section, is a real day, and is not later
      than the file's own last change. Decided carries a date too
  H5  every item under Done names its proof in backticks: a file in the project that is not
      empty, or a command to rerun. Output in a folder named proof, or ending .log or .out, is
      not older than the other files its item names
  H6  Not done is a numbered list: 1, 2, 3, with no step that only says "continue" or "TODO",
      and no second section for what comes next
  H7  every path named in backticks is on disk, unless its line says "(not made yet)". That mark
      right after a path that is on disk fails
  H8  the file is newer than the work it describes (see "Stale" below)
  H9  the file has at most 80 lines and 1,200 words (and 10 characters a word), so it can be
      read first, whole
  H10 no line looks like a password or a key. A net with holes, not a scanner
  H11 no "yesterday" or "last week" outside a quote on a line without a date

Done, Not done and Decided may say "Nothing yet: <why>".

It cannot tell whether the words are true, whether a proof shows what the item says, or an
edit from a `touch`. A PASS means the form is sound and nothing it points to is missing.

Paths. A backticked token with a space in it is a command, unless it ends like a file and its
folder is on disk (`docs/my plan.md`). A token with no space reads as a path when it
starts with `~/`, `./`, `../`, a drive or a root with two parts (`/usr/bin`, not `/clear`);
ends in `/`; has a known file ending (`plan.md`); or has a `/` and its first part is a folder of the
project. Paths are looked up from the root, then from the state file's folder. A bare file
name (`plan.md`) also passes when a file of that name is anywhere under the root, skipped
folders aside. Not looked at: commands (anything with a space), web addresses, version
numbers, site names, and tokens with `<>*?{}$=()[]` or `...`. Text inside code fences is
skipped. Names such as `os.path` and `node.js` are not files and pass. So does `docs/login`
after the word "branch".

Stale. The state file's change time is compared with every file under the root. Skipped:
names that start with a dot (`.git`, `.venv`, `.DS_Store`), the folders node_modules,
__pycache__, venv, dist and build, Thumbs.db, and files ending .pyc, .log, .swp or ~. `--ignore PATTERN`
skips more (a name such as `data` or `*.png`, or a path from the root such as `docs/old`).
`--newer-than PATH` compares with those files or folders only, in place of the whole root.
After a fresh clone every file carries the clone's time. When the whole project was written
within one minute the check says "staleness not checked" on the PASS line and does not guess. A
slower clone still fails as stale: compare with git, then save again there.

Settings can live in `.handoff.json` in the root, so every chat runs the same check:
  {"state": "docs/STATE.md", "max_lines": 80, "max_words": 1200,
   "ignore": ["data"], "newer_than": ["src", "docs"]}
Paths in it are from the root. Flags win over the file; `--ignore` adds to its list.

Output: `FAIL ...` lines and `HANDOFF FAIL: ...`, or the single line `HANDOFF PASS (...)`.
Exit codes: 0 = pass. 1 = fail, which includes a missing, empty or unreadable file.
2 = the command or `.handoff.json` is wrong. No output at all also counts as a fail.

Standard library only. Reads files and writes nothing. Python 3.8+.
"""
import argparse
import datetime
import json
import os
import re
import sys
import unicodedata
from fnmatch import fnmatch

EXIT_FAIL, EXIT_USAGE = 1, 2
SECTIONS = ("Decided", "Method", "Done", "Not done", "Blocked", "Not verified")
MAY_SAY_NONE = ("Blocked",)
STATE_NAME, CONFIG_NAME = "STATUS.md", ".handoff.json"
MAX_LINES, MAX_WORDS = 80, 1200
MAX_BYTES = 1000000        # a state file is a page, not a megabyte
MAX_FILES = 50000          # files compared before the check gives up
MAX_FAIL_LINES = 25
NOT_YET = "not made yet"
IGNORE_DIRS = ("node_modules", "__pycache__", "venv", "dist", "build")
IGNORE_FILES = ("*.pyc", "*.log", "*.swp", "*~", "Thumbs.db")
CONFIG_KEYS = {"state": str, "max_lines": int, "max_words": int, "ignore": list, "newer_than": list}
NONE_WORDS = {"none", "none yet", "nothing", "nothing yet", "n/a", "na", "n.a", "nil", "no",
              "not applicable"}
PLACEHOLDERS = {"", "tbd", "todo", "to do", "pending", "fill in", "xxx"}
SITE_ENDINGS = {"com", "org", "net", "io", "dev", "ai", "app", "edu", "gov", "co", "example"}
# A bare name with one of these endings is a file. `os.path` and `user.name` are not.
FILE_ENDINGS = set("""md markdown mdx mdc txt rst adoc pdf doc docx xls xlsx ppt pptx csv tsv json jsonl
    yaml yml toml ini cfg conf env lock xml html htm css scss sass less svg png jpg jpeg gif webp ico mp4
    mov mp3 wav woff woff2 ttf otf zip gz tar py pyi ipynb js jsx mjs cjs ts tsx vue svelte astro sh bash
    zsh ps1 bat rb php go rs java kt swift c h cc cpp hpp cs m mm r jl lua pl ex exs erl hs scala clj dart
    sql db sqlite graphql proto tf gradle plist storyboard xcodeproj log out diff patch""".split())
LIBRARIES = {"node.js", "next.js", "vue.js", "react.js", "three.js", "express.js", "nuxt.js", "d3.js"}
ONE_WORD_COMMANDS = {"pytest", "make", "tox", "nox", "jest", "vitest", "mypy", "ruff", "rspec", "phpunit",
                     "gradle", "mvn", "ctest", "rake", "just"}
PROOF_FOLDERS = {"proof", "proofs", "evidence"}
MAY_BE_EMPTY = {"__init__.py", "py.typed"}
COPY_SECONDS = 60          # every file written inside this span: a clone or a copy, not work

FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^\s{0,3}##(?!#)\s*(.*?)\s*#*\s*$")
COMMENT = re.compile(r"<!--.*?-->")
ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+\S")
TOKEN = re.compile(r"`([^`\r\n]+)`")
DATE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
ENDING = re.compile(r"[^./]\.([A-Za-z][A-Za-z0-9_-]{0,9})$")
DOTFILE = re.compile(r"^\.[A-Za-z][\w.-]*$")
VERSION = re.compile(r"^v?\d+(\.(\d+|x))*$", re.I)
DRIVE = re.compile(r"^[A-Za-z]:/")
BAD_CHARS = set("<>*?|{}$=;,()[]\"'@%&!^+")
MARKED = re.compile(r"`([^`\r\n]+)`\s*\(not made yet\)", re.I)
COMMIT = re.compile(r"^(?=.*\d)[0-9a-f]{7,40}$")
RUNS_SCRIPT = re.compile(r"^(?:python3?|node|bash|sh|zsh|ruby|perl)(?:\s+-\S+)*\s+([^\s-]\S*\.(?:py|js|mjs|cjs|ts|sh|rb|pl))(?:\s|$)")
NOTHING = re.compile(r"^\W*(nothing|none)\b", re.I)
VAGUE = re.compile(r"^(?:just )?(?:continue|keep going|carry on|resume|proceed|finish)(?: (?:on|with|the|this|that|it|"
                   r"work|working|building|rest|everything|remaining|project|tasks?|up|from here|where we left off|"
                   r"as planned|as discussed))*$")
NEXT_TITLE = re.compile(r"^(?:the )?(?:next(?: steps?| up| actions?)?|to-?\s?do)$")
RELATIVE = re.compile(r"\b(yesterday|last night|earlier today|this morning|last week)\b", re.I)
QUOTED = re.compile("\"[^\"]*\"|\u201c[^\u201d]*\u201d|`[^`]*`")
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|://[^\s/:@<>$]+:[^\s/@<>$]+@|\bAKIA[0-9A-Z]{16}\b|\bAIza[\w-]{35}|"
    r"\b(?:sk|rk|pk)[-_](?=[\w-]*\d)(?=[\w-]*[A-Za-z0-9]{12})[\w-]{20,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bglpat-[\w-]{20,}|"
    r"\bxox[abprs]-[\w-]{10,}|"
    r"\b(?i:password|passwd|secret|api[ _-]?key|access[ _-]?token)\s*[:=]\s*[`\"']?(?=[^\s/]*\d)(?=[^\s/]*[a-z])"
    r"[^\s/<>$`\"']{8,}(?![^\s]*/)")


class UsageError(Exception):
    """The command or the settings file is wrong."""


class StateError(Exception):
    """The state file cannot be read at all."""


def emit(line, stream=None):
    """Print a line even when the console cannot show one of its characters."""
    stream = stream or sys.stdout
    try:
        stream.write(line + "\n")
    except UnicodeEncodeError:
        codec = getattr(stream, "encoding", None) or "ascii"
        stream.write(line.encode(codec, "backslashreplace").decode(codec) + "\n")


def read_state(path):
    if os.path.isdir(path):
        raise StateError("%s is a folder, not a state file" % path)
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise StateError("%s is too big to be a state file (over %d bytes)" % (path, MAX_BYTES))
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as error:
        if not os.path.exists(path):
            raise StateError("no state file at %s" % path)
        raise StateError("cannot read %s: %s" % (path, error.strerror or error))
    codec = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = raw.decode(codec)
    except UnicodeDecodeError:
        raise StateError("%s is not readable text: save it as UTF-8" % path)
    if "\x00" in text:
        raise StateError("%s is not a text file" % path)
    if not text.strip():
        raise StateError("%s is empty" % path)
    return text


def split_lines(text):
    lines = re.split(r"\r\n|\r|\n", text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def parse(lines):
    """Split into the lines above the first `##`, the sections, and every line outside a fence."""
    header, sections, plain = [], [], []
    fence, fence_line, current = None, 0, None
    for number, line in enumerate(lines, 1):
        mark = FENCE.match(line)
        if mark:
            if fence is None:
                fence, fence_line = mark.group(1), number
            elif mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence):
                fence = None
            continue
        if fence is not None:
            continue
        plain.append((number, line))
        found = HEADING.match(line)
        if found:
            current = {"title": found.group(1), "line": number, "body": []}
            sections.append(current)
        elif current is None:
            header.append((number, line))
        else:
            current["body"].append((number, line))
    return header, sections, plain, (fence_line if fence is not None else 0)


def role_of(title):
    """Which required section a heading is, or None. `Not done (in order)` is Not done."""
    plain = re.sub(r"^[\W\d_]+", "", re.sub(r"[*_`]", "", title))
    plain = " ".join(plain.split()).casefold()
    for name in sorted(SECTIONS, key=len, reverse=True):
        key = name.casefold()
        if plain.startswith(key) and not plain[len(key):len(key) + 1].isalnum():
            return name
    return None


def content(body):
    """The lines of a section that say something: not blank, not only a comment."""
    kept = []
    for number, line in body:
        text = COMMENT.sub("", line).strip()
        if text:
            kept.append((number, text))
    return kept


def bare(text):
    """A line without list marks, emphasis and end punctuation, for spotting `None.` and `TODO`."""
    return re.sub(r"^[\W_\d]+|[\W_]+$", "", text).casefold()


def top_items(body):
    """The top-level list items of a section: (line number, marker, the item with its sub-lines)."""
    starts = []
    for index, (number, line) in enumerate(body):
        found = ITEM.match(line.expandtabs(4))
        if found:
            starts.append((index, number, len(found.group(1)), found.group(2)))
    if not starts:
        return []
    base = min(start[2] for start in starts)
    top = [start for start in starts if start[2] <= base + 1]
    items = []
    for place, (index, number, _, marker) in enumerate(top):
        end = top[place + 1][0] if place + 1 < len(top) else len(body)
        items.append((number, marker, "\n".join(line for _, line in body[index:end])))
    return items


def real_dates(text):
    """The valid YYYY-MM-DD dates in a text, and the first one that is not a real day."""
    good, wrong = [], None
    for found in DATE.finditer(text):
        try:
            good.append(datetime.date(*(int(part) for part in found.groups())))
        except ValueError:
            wrong = wrong or found.group(0)
    return good, wrong


def as_path(token):
    """(path, kind) when a backticked token reads as a path, else None.

    kind: `sure` is looked up as written; `bare` is a file name that may sit anywhere under the
    root; `maybe` has a slash but no ending, and counts only if its first part is a real folder.
    """
    if "..." in token or "\u2026" in token:
        return None
    text = re.sub(r"(:\d+){1,2}$", "", token.strip().rstrip(".,:"))
    if "#" in text and not text.startswith("#"):
        text = text.split("#", 1)[0]
    if not text or text[0] in "-#" or re.search(r"\s", text):
        return None
    if "://" in text or text.lower().startswith(("www.", "mailto:")):
        return None
    if BAD_CHARS & set(text):
        return None
    norm = text.replace("\\", "/")
    drive = DRIVE.match(norm)
    if ":" in (norm[2:] if drive else norm):
        return None
    if drive or norm.startswith(("~/", "./", "../")):
        return norm, "sure"
    if norm.startswith("/"):
        return (norm, "sure") if "/" in norm.strip("/") else None
    last = norm.rstrip("/").rsplit("/", 1)[-1]
    ending = ENDING.search(last)
    if "/" in norm:
        return (norm, "sure") if norm.endswith("/") or ending else (norm, "maybe")
    if VERSION.match(last) or (ending and ending.group(1).lower() in SITE_ENDINGS):
        return None
    if last.lower() in LIBRARIES:
        return None
    if DOTFILE.match(last) or (ending and ending.group(1).lower() in FILE_ENDINGS):
        return norm, "bare"
    return None


def from_root(path, root):
    """The path as written from the root, with forward slashes. Another drive: the path itself."""
    try:
        return os.path.relpath(path, root).replace(os.sep, "/")
    except ValueError:
        return path


def exists(path):
    for form in (path, unicodedata.normalize("NFC", path), unicodedata.normalize("NFD", path)):
        if os.path.exists(form):
            return True
    return False


def on_disk(norm, bases):
    if norm.startswith("~/"):
        return exists(os.path.expanduser(norm))
    if os.path.isabs(norm) or DRIVE.match(norm):
        return exists(norm)
    return any(exists(os.path.join(base, norm)) for base in bases)


def skipped(name, relative, patterns, is_dir):
    if name.startswith("."):
        return True
    if is_dir and name in IGNORE_DIRS:
        return True
    if not is_dir and any(fnmatch(name, pattern) for pattern in IGNORE_FILES):
        return True
    return any(fnmatch(name, pattern) or fnmatch(relative, pattern) for pattern in patterns)


def scan(top, root, patterns, limit):
    """Files under `top` that are not skipped: [(full path, path from the root)], and whether all fit."""
    found = []
    if os.path.isfile(top):
        return [(top, from_root(top, root))], True
    for base, dirs, files in os.walk(top):
        prefix = from_root(base, root)
        prefix = "" if prefix == "." else prefix + "/"
        dirs[:] = sorted(name for name in dirs if not skipped(name, prefix + name, patterns, True))
        for name in sorted(files):
            if skipped(name, prefix + name, patterns, False):
                continue
            if len(found) >= limit:
                return found, False
            found.append((os.path.join(base, name), prefix + name))
    return found, True


def how_much_later(seconds):
    for size, word in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return "%d %s%s later" % (count, word, "" if count == 1 else "s")
    return "seconds later"


def check_sections(sections, problems):
    """H2, H3, H5, H6 and the date under Decided. Returns the sections by name."""
    found = {}
    for section in sections:
        name = role_of(section["title"])
        if name is None:
            if NEXT_TITLE.match(bare(section["title"])):
                problems.append('line %d: "%s" is a second list of what comes next: move it into "Not done"'
                                % (section["line"], section["title"]))
            continue
        if name in found:
            problems.append('line %d: the section "%s" appears twice: keep one' % (section["line"], name))
            continue
        found[name] = section
    for name in SECTIONS:
        if name not in found:
            problems.append("missing section: ## %s" % name)
            continue
        section = found[name]
        lines = content(section["body"])
        if not lines:
            problems.append('line %d: the section "%s" is empty' % (section["line"], name))
            continue
        words = [bare(text) for _, text in lines]
        if all(word in PLACEHOLDERS for word in words):
            problems.append('line %d: the section "%s" holds only a placeholder: fill it in'
                            % (section["line"], name))
            continue
        if all(word in NONE_WORDS or word in PLACEHOLDERS for word in words):
            if name not in MAY_SAY_NONE:
                problems.append('line %d: the section "%s" says only "%s": say what is there, or '
                                'why there is nothing' % (section["line"], name, lines[0][1]))
            continue
        items = top_items(section["body"])
        if name in ("Decided", "Done", "Not done") and len(items) < 2 and NOTHING.match(lines[0][1]):
            continue        # "Nothing yet: the work starts today" is an honest section
        if name == "Decided":
            dates, _ = real_dates(section["title"] + "\n" + "\n".join(text for _, text in lines))
            if not dates:
                problems.append('line %d: "Decided" carries no date: put the day beside each '
                                "decision (YYYY-MM-DD)" % section["line"])
            elif not real_dates(section["title"])[0] and not any(
                    real_dates(text)[0] for _, text in lines if not ITEM.match(text)):
                # a day on a line of its own covers the decisions under it, so then this is not asked
                for number, _, text in items:
                    if not real_dates(text)[0]:
                        problems.append("line %d: this decision carries no date: put the day beside it" % number)
        elif name == "Not done":
            for number, _, text in items:
                said = " ".join(bare(text).split())
                if said in PLACEHOLDERS or VAGUE.match(said):
                    problems.append('line %d: this step does not say what to do: name the file, the change '
                                    "and how to tell it worked" % number)
            numbers = [int(marker[:-1]) for _, marker, _ in items if marker[0].isdigit()]
            bullets = [number for number, marker, _ in items if not marker[0].isdigit()]
            if not numbers:
                problems.append('line %d: "Not done" is not a numbered list: number the steps 1, 2, 3 '
                                "so the next chat knows what comes first" % section["line"])
            elif bullets:
                problems.append('line %d: a bullet among the numbered steps of "Not done": give it '
                                "its number" % bullets[0])
            elif numbers != list(range(1, len(numbers) + 1)):
                problems.append('line %d: "Not done" is numbered %s: number it 1, 2, 3 in the order '
                                "to do it" % (section["line"], ", ".join(str(n) for n in numbers[:8])))
    return found


def on_disk_at(norm, bases):
    """The real place of a path that is on disk, or None."""
    if norm.startswith("~/"):
        tries = [os.path.expanduser(norm)]
    else:
        tries = [os.path.join(base, norm) for base in bases]      # an absolute path wins the join
    for path in tries:
        for form in (path, unicodedata.normalize("NFC", path), unicodedata.normalize("NFD", path)):
            if os.path.exists(form):
                return os.path.realpath(form)
    return None


def check_done(section, root, bases, names, state_time, copied, problems):
    """H5. Every Done item needs one proof that is in the project and not empty, or a command."""
    lines = content(section["body"])
    items = top_items(section["body"])
    if all(bare(text) in NONE_WORDS or bare(text) in PLACEHOLDERS for _, text in lines):
        return              # already named by check_sections
    if len(items) < 2 and NOTHING.match(lines[0][1]):
        return
    if not items:
        items = [(lines[0][0], "", "\n".join(text for _, text in lines))]
    real_root = os.path.realpath(root)
    for number, _, text in items:
        good, why, outputs, others = False, "", [], []
        for token in TOKEN.findall(text):
            token = token.strip()
            script = RUNS_SCRIPT.match(token)
            if script and not on_disk(script.group(1), bases):
                why = "the command runs %s, which is not on disk" % script.group(1)
                continue
            if (re.search(r"\s", token) or "://" in token or COMMIT.match(token)
                    or token.lower() in ONE_WORD_COMMANDS):
                good = True
                continue
            read = as_path(token)
            if read is None:
                continue
            norm, kind = read
            place = on_disk_at(norm, bases)
            if place is None:
                if kind == "bare" and unicodedata.normalize("NFC", norm) in names:
                    good = True
                elif NOT_YET in text.casefold():
                    why = why or "%s is not made yet" % token
                elif kind != "maybe":
                    good = True     # a dead path: check_paths names it
                continue
            if os.path.normcase(place) != os.path.normcase(real_root) and not os.path.normcase(place).startswith(
                    os.path.normcase(real_root).rstrip(os.sep) + os.sep):
                why = "%s is outside the project: copy it in" % token
                continue
            if os.path.isfile(place):
                name = os.path.basename(place)
                if os.path.getsize(place) == 0 and name not in MAY_BE_EMPTY and not name.startswith("."):
                    problems.append("line %d: this Done item points to an empty file: %s" % (number, token))
                folders = set(norm.lower().split("/")[:-1])
                is_output = folders & PROOF_FOLDERS or name.lower().endswith((".log", ".out"))
                changed = os.stat(place).st_mtime
                if is_output:
                    outputs.append((changed, token))
                elif changed <= state_time:         # later than the save is the stale rule's job
                    others.append((changed, token))
            good = True
        if not good:
            problems.append("line %d: this Done item names no proof%s: add the file, or the command to "
                            "rerun, in backticks" % (number, " (%s)" % why if why else ""))
        if outputs and others and not copied and max(others)[0] > max(outputs)[0]:
            problems.append("line %d: the proof %s is older than %s: run it again and save the new output"
                            % (number, max(outputs)[1], max(others)[1]))


def check_words(lines, plain, problems):
    """H10 and H11: keys, and days that mean nothing in the next chat."""
    for number, line in enumerate(lines, 1):
        if SECRET.search(line):     # never print the line itself
            problems.append("line %d looks like it holds a password or a key: take it out, say where it is "
                            "kept, and change it if this file was shared" % number)
    for number, line in plain:
        found = RELATIVE.search(QUOTED.sub("", line))
        if found and not DATE.search(line):
            problems.append('line %d says "%s": write the day (YYYY-MM-DD), the next chat cannot tell when '
                            "that was" % (number, found.group(1)))


def check_date(header, state_time, problems):
    """H4. Returns the save date, or None."""
    dates, wrong = real_dates("\n".join(line for _, line in header))
    if not dates:
        if wrong:
            problems.append('the save date "%s" is not a real day' % wrong)
        else:
            problems.append('no save date: write "Saved: YYYY-MM-DD" above the first "##" section, '
                            "so the next chat can tell how old this is")
        return None
    saved = max(dates)
    try:
        changed = datetime.date.fromtimestamp(state_time)
    except (OverflowError, OSError, ValueError):
        return saved
    if (saved - changed).days > 1:     # a day of slack for time zones
        problems.append("the save date %s is later than the file's own last change (%s): fix the date"
                        % (saved.isoformat(), changed.isoformat()))
    return saved


def spaced_path(token, bases):
    """A path with a space in it (`docs/my plan.md`), told from a command by its folder being real."""
    norm = token.strip().replace("\\", "/")
    folder, _, last = norm.rpartition("/")
    ending = ENDING.search(last)
    if (not folder or not re.search(r"\s", norm) or BAD_CHARS & set(norm) or "://" in norm
            or not ending or ending.group(1).lower() not in FILE_ENDINGS):
        return None
    if on_disk(norm, bases):
        return norm, "sure"
    if on_disk(norm.split()[0], bases) or not on_disk(folder, bases):
        return None                 # `bin/tool notes.md` is a command
    return norm, "sure"


def check_paths(plain, bases, names, names_complete, problems):
    """H7. Returns (paths found on disk, paths excused as not made yet)."""
    there, excused, dead = 0, 0, []
    for number, line in plain:
        not_yet = NOT_YET in line.casefold()
        seen = set()
        for token in MARKED.findall(line):
            read = as_path(token)
            if read is not None and on_disk(read[0], bases):
                problems.append('line %d: %s is marked "(not made yet)" but it is on disk: say what state it '
                                "is in and take the mark off" % (number, token.strip()))
        for match in TOKEN.finditer(line):
            token = match.group(1)
            read = as_path(token) or spaced_path(token, bases)
            if read and read[1] == "maybe" and re.search(r"\bbranch\W*$", line[:match.start()], re.I):
                continue
            if read is None or read[0] in seen:
                continue
            norm, kind = read
            seen.add(norm)
            if kind == "maybe" and not any(os.path.isdir(os.path.join(base, norm.split("/", 1)[0]))
                                           for base in bases):
                continue
            if on_disk(norm, bases):
                there += 1
            elif kind == "bare" and (unicodedata.normalize("NFC", norm) in names or not names_complete):
                there += 1
            elif not_yet:
                excused += 1
            else:
                dead.append("line %d names a path that is not on disk: %s" % (number, token.strip()))
    if dead:    # the way out is said once, on the first line
        dead[0] += (' (fix the name, write it from the project root, mark the line "(not made yet)", '
                    "or drop the backticks if it is not a file)")
    problems.extend(dead)
    return there, excused


def looks_copied(files, state_time):
    """True when the whole project was written in one short burst, as a clone or an unzip does."""
    times = [state_time]
    for path, _ in files:
        try:
            times.append(os.stat(path).st_mtime)
        except OSError:
            continue
    return len(times) > 1 and max(times) - min(times) <= COPY_SECONDS


def check_stale(files, state, state_time, label, problems):
    """H8. Returns how many files the state file was compared with."""
    state_real = os.path.normcase(os.path.realpath(state))
    state_name = os.path.normcase(os.path.basename(state))
    compared, later = 0, []
    for path, relative in files:
        if (os.path.normcase(os.path.basename(path)) == state_name
                and os.path.normcase(os.path.realpath(path)) == state_real):
            continue
        try:
            changed = os.stat(path).st_mtime
        except OSError:
            continue
        compared += 1
        if changed > state_time:
            later.append((changed, relative))
    if later:
        newest = max(later)
        problems.append("stale: %d file%s changed after %s was written, newest %s (%s): bring the state "
                        "file up to date, then rerun" % (len(later), "" if len(later) == 1 else "s", label,
                                                         newest[1], how_much_later(newest[0] - state_time)))
    return compared


def check(state, root, options):
    """Run every rule. Returns (problems, summary)."""
    label = from_root(state, root)
    if label.startswith("../"):
        label = state
    try:
        text = read_state(state)
        state_time = os.stat(state).st_mtime
    except StateError as error:
        return [str(error)], label
    except OSError as error:
        return ["cannot read %s: %s" % (state, error.strerror or error)], label

    problems = []
    lines = split_lines(text)
    words = len(text.split())
    header, sections, plain, open_fence = parse(lines)
    if open_fence:
        problems.append("line %d opens a code fence that never closes: what follows it is not read"
                        % open_fence)
    found = check_sections(sections, problems)
    saved = check_date(header, state_time, problems)
    check_words(lines, plain, problems)
    if saved and "Decided" in found:
        days = [min(real_dates(text)[0]) for _, _, text in top_items(found["Decided"]["body"])
                if real_dates(text)[0]]
        if days and max(days) > saved:
            problems.append("a decision is dated %s but the save date says %s: bring the save date up to date"
                            % (max(days).isoformat(), saved.isoformat()))

    bases = [root]
    if os.path.normcase(os.path.dirname(state)) != os.path.normcase(root):
        bases.append(os.path.dirname(state))
    files, complete = scan(root, root, options["ignore"], MAX_FILES)
    names = {unicodedata.normalize("NFC", relative.rsplit("/", 1)[-1]) for _, relative in files}
    there, excused = check_paths(plain, bases, names, complete, problems)
    copied = looks_copied(files, state_time)
    if "Done" in found and content(found["Done"]["body"]):
        check_done(found["Done"], root, bases, names, state_time, copied, problems)

    if options["newer_than"]:
        files, complete = [], True
        for top in options["newer_than"]:
            part, whole = scan(top, root, options["ignore"], MAX_FILES - len(files))
            files.extend(part)
            complete = complete and whole
    compared = 0 if copied else check_stale(files, state, state_time, label, problems)
    if not complete:
        problems.append("more than %d files to compare: narrow it with --ignore or --newer-than"
                        % MAX_FILES)

    if len(lines) > options["max_lines"]:
        problems.append("too long to read first: %d lines, the cap is %d (move detail to the "
                        "project's docs and point to it)" % (len(lines), options["max_lines"]))
    if words > options["max_words"]:
        problems.append("too long to read first: %d words, the cap is %d (move detail to the "
                        "project's docs and point to it)" % (words, options["max_words"]))
    elif len(text) > options["max_words"] * 10:     # one endless line, or a script without spaces
        problems.append("too long to read first: %d characters, the cap is %d (move detail to the "
                        "project's docs and point to it)" % (len(text), options["max_words"] * 10))

    summary = "%s: %d lines, %d words" % (label, len(lines), words)
    if saved:
        summary += ", saved %s" % saved.isoformat()
    summary += ", %d path%s on disk" % (there, "" if there == 1 else "s")
    if excused:
        summary += ", %d not made yet" % excused
    if copied:
        summary += ", staleness not checked: every file was written within a minute, as a fresh copy is"
    else:
        summary += ", newer than %d file%s" % (compared, "" if compared == 1 else "s")
    return problems, summary


def positive(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a whole number" % value)
    if number < 1:
        raise argparse.ArgumentTypeError("%r must be 1 or more" % value)
    return number


def load_config(root):
    path = os.path.join(root, CONFIG_NAME)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "rb") as handle:
            config = json.loads(handle.read().decode("utf-8-sig"))
    except (OSError, ValueError) as error:
        raise UsageError("%s cannot be read: %s" % (path, error))
    if not isinstance(config, dict):
        raise UsageError("%s must hold one JSON object" % path)
    for key, value in config.items():
        kind = CONFIG_KEYS.get(key)
        if kind is None:
            raise UsageError("%s: unknown key %r (known: %s)" % (path, key, ", ".join(sorted(CONFIG_KEYS))))
        wrong = not isinstance(value, kind) or isinstance(value, bool)
        if kind is list:
            wrong = wrong or not all(isinstance(item, str) and item for item in value)
        elif kind is int:
            wrong = wrong or value < 1
        elif kind is str:
            wrong = wrong or not value
        if wrong:
            raise UsageError("%s: %r has the wrong kind of value" % (path, key))
    return config


def settle(args):
    """Work out the root, the state file and the options from the flags and `.handoff.json`."""
    if args.root is not None:
        root = os.path.abspath(args.root)
        if not os.path.isdir(root):
            raise UsageError("--root %s is not a folder" % args.root)
    elif args.file is not None:
        root = os.path.dirname(os.path.abspath(args.file))
    else:
        try:
            root = os.getcwd()
        except OSError:
            raise UsageError("the current folder is gone: pass --root")
    config = load_config(root) if os.path.isdir(root) else {}
    if args.file is not None:
        state = os.path.abspath(args.file)
    else:
        state = os.path.abspath(os.path.join(root, config.get("state", STATE_NAME)))
    if args.newer_than:
        newer = [os.path.abspath(path) for path in args.newer_than]
    else:
        newer = [os.path.abspath(os.path.join(root, path)) for path in config.get("newer_than", [])]
    for path in newer:
        if not os.path.exists(path):
            raise UsageError("--newer-than %s is not on disk" % path)
    patterns = [pattern.replace("\\", "/").strip("/") for pattern in
                list(config.get("ignore", [])) + list(args.ignore or [])]
    options = {
        "max_lines": args.max_lines or config.get("max_lines", MAX_LINES),
        "max_words": args.max_words or config.get("max_words", MAX_WORDS),
        "ignore": [pattern for pattern in patterns if pattern],
        "newer_than": newer,
    }
    return root, state, options


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="handoff_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", help="the state file. Default: STATUS.md in the root")
    parser.add_argument("--root", metavar="DIR",
                        help="the project folder: paths are looked up from here and its files are "
                             "compared. Default: the state file's folder")
    parser.add_argument("--max-lines", metavar="N", type=positive, help="line cap. Default: %d" % MAX_LINES)
    parser.add_argument("--max-words", metavar="N", type=positive, help="word cap. Default: %d" % MAX_WORDS)
    parser.add_argument("--ignore", metavar="PATTERN", action="append",
                        help="a name or a path from the root to leave out of the comparison, such as "
                             "`data` or `*.png`. Can repeat")
    parser.add_argument("--newer-than", metavar="PATH", action="append",
                        help="compare the state file with these files or folders only, in place of "
                             "the whole root. Can repeat")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else 0
    try:
        root, state, options = settle(args)
    except UsageError as error:
        emit("handoff_check: %s" % error, sys.stderr)
        return EXIT_USAGE

    try:
        problems, summary = check(state, root, options)
    except (OSError, ValueError) as error:     # a folder that vanished mid-run, a path no system takes
        problems, summary = ["cannot finish the check: %s" % error], state
    for line in problems[:MAX_FAIL_LINES]:
        emit("FAIL " + line)
    if len(problems) > MAX_FAIL_LINES:
        emit("FAIL and %d more" % (len(problems) - MAX_FAIL_LINES))
    if problems:
        emit("HANDOFF FAIL: %d problem%s (%s)" % (len(problems), "" if len(problems) == 1 else "s", summary))
        return EXIT_FAIL
    emit("HANDOFF PASS (%s)" % summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
