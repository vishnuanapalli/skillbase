#!/usr/bin/env python3
"""Writes the list of skills that the site reads, and prints it.

  python3 -I -B scripts/build_skills_index.py                     -> skills.json (site/data/skills.json where there is a site folder)
  python3 -I -B scripts/build_skills_index.py --out <file> --git  another file, with the commit filled in

Every value is computed from files in this repo. One that cannot be computed is null, and "reasons" beside it
says why. "path" and "source" are the skill's place in the public repo.

A community skill is in the index only while its review record matches its files (or says "hidden"); any other is
left out and named on stderr. One of ours that scripts/not-public.txt names is left out too.
Needs only the standard library; runs install.py into a temporary folder.
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("skill_installer", ROOT / "install.py")
installer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(installer)

LIST = ROOT / ("site/data/skills.json" if (ROOT / "site").is_dir() else "skills.json")
SCRIPT_TYPES = (".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".ps1", ".php", ".lua",
                ".bat", ".cmd", ".fish", ".tsx", ".jsx", ".applescript")
# A text match over every file, instructions included: it can say "network" for a mere mention, and it can be evaded.
NETWORK = re.compile(r"\b(?:curl|wget|Invoke-WebRequest|XMLHttpRequest|WebFetch|WebSearch)\b"
                     r"|\burllib\.request\b|\burlopen\b|\bhttp\.client\b|\bimport (?:socket|requests|httpx|aiohttp|ftplib|smtplib)\b"
                     r"|\bfrom (?:socket|requests|httpx|aiohttp|ftplib|smtplib)\b|\bfetch\(|\brequire\(['\"](?:node:)?https?['\"]\)"
                     r"|\bfrom urllib import\b|\burllib3\b|\bimport (?:[\w.]+, *)+(?:socket|requests|httpx|aiohttp|ftplib|smtplib)\b"
                     r"|\baxios\b|(?:\brequire\(|\bfrom )['\"](?:node:)?(?:https?|net|tls|dgram)['\"]|/dev/tcp/|(?m:^\s*(?:nc|ncat|ssh|scp|sftp|rsync)\s+\S)"
                     r"|\bgit clone\b|\b(?:pip3?|npm|pnpm|yarn|brew|cargo|gem) (?:install|add)\b|\bnpx\b|\buvx\b")
URL = re.compile(r"https?://[A-Za-z0-9][A-Za-z0-9-]*(?:\.[A-Za-z0-9-]+)*(?::\d+)?(?:/[^\s\"'`<>()\[\]{}|\\]*)?")


class Unreadable(Exception):
    """A file is not in the form this script reads, so the index is not written."""


def scalar(text, where):
    text = text.strip()
    if text.startswith('"'):
        try:
            return json.loads(text)
        except ValueError:
            raise Unreadable("%s: cannot read the quoted value %s" % (where, text[:40]))
    if text.startswith("'"):
        if len(text) < 2 or not text.endswith("'"):
            raise Unreadable("%s: cannot read the quoted value %s" % (where, text[:40]))
        return text[1:-1].replace("''", "'")
    if text.startswith("#"):
        return ""
    if text[:1] in ("|", ">", "&", "*", "!", "{"):
        raise Unreadable("%s: this script reads one-line values only, not %s" % (where, text[:40]))
    return re.sub(r"\s+#.*$", "", text)


def frontmatter(path):
    """The top-level keys of SKILL.md, and one level of keys under a map such as metadata. Strict: else Unreadable."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise Unreadable("%s: no frontmatter between two --- lines" % path)
    found, parent = {}, None
    for line in lines[1:lines.index("---", 1)]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_-]+):(?:\s+(.*))?$", line)
        if not match:
            raise Unreadable("%s: cannot read the frontmatter line %r" % (path, line[:60]))
        indent, key, text = match.group(1), match.group(2), (match.group(3) or "").strip()
        home = found if not indent else found.get(parent)
        if not isinstance(home, dict) or key in home:
            raise Unreadable("%s: cannot read the frontmatter line %r" % (path, line[:60]))
        if not indent:
            parent = key
        home[key] = scalar(text, path) if text else {}
    return found


def text_of(path):
    return path.read_bytes().decode("utf-8", "replace")


def capabilities(source, rels):
    texts = [text_of(source / rel) for rel in rels]
    scripts = [rel for rel, text in zip(rels, texts) if rel.suffix.lower() in SCRIPT_TYPES or text.startswith("#!")]
    urls = {found.rstrip(".,;:!?*") for text in texts for found in URL.findall(text)}
    return {"scripts": len(scripts), "network": any(NETWORK.search(text) for text in texts), "urls": sorted(urls)}


def installs(skill, agent, expected):
    """True when install.py puts an equal copy into an empty stand-in home."""
    with tempfile.TemporaryDirectory() as home:
        done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "install.py"), skill, agent, "--home", home],
                              capture_output=True, text=True)
        copy = Path(home) / installer.AGENTS[agent] / skill.split("/")[-1]
        return done.returncode == 0 and installer.tree_sha256(copy, [p.relative_to(copy) for p in copy.rglob("*") if p.is_file()]) == expected


def entry(skill, record=None):
    first_party = skill in installer.SKILLS
    source = installer.skill_path(skill)
    rels = installer.skill_files(source)
    meta = frontmatter(source / "SKILL.md")
    folder = skill.split("/")[-1]
    if meta.get("name") != folder:
        raise Unreadable("%s: name is %r but the folder is %r" % (source / "SKILL.md", meta.get("name"), folder))
    if not isinstance(meta.get("description"), str) or not meta["description"]:
        raise Unreadable("%s: no description" % (source / "SKILL.md"))
    extra = meta["metadata"] if isinstance(meta.get("metadata"), dict) else {}
    reasons = {}

    def known(key, value, why):
        if value is None:
            reasons[key] = why
        return value

    digest = installer.tree_sha256(source, rels)
    declared = extra.get("agents")
    declared = [a for a in re.split(r"[\s,\[\]\"']+", declared) if a] if isinstance(declared, str) else []
    unknown = sorted(set(declared) - set(installer.AGENTS))
    if unknown:
        raise Unreadable("%s: metadata.agents names %s; known are %s" % (
            source / "SKILL.md", ", ".join(unknown), ", ".join(sorted(installer.AGENTS))))
    agents = {}
    # Our own skills are tried in every agent folder. A community skill only where its author says it works.
    for agent in sorted(installer.AGENTS):
        if first_party or agent in declared:
            if installs(skill, agent, digest):
                agents[agent] = "installs"
            elif agent in declared:
                agents[agent] = "declared"
    ready = [agent for agent in sorted(agents) if agents[agent] == "installs"]
    reviewed = None
    matches = record is not None and record.get("tree_sha256") == digest
    if matches:
        reviewed = {key: known("reviewed." + key, record.get(key), "not in the review record")
                    for key in ("commit", "date", "rubric_lines")}
    no_record = "only a community skill has a review record"
    hidden = record is not None and record.get("status") != "listed"
    text_or_none = lambda value: value if isinstance(value, str) and value else None
    licence, licence_missing = text_or_none(meta.get("license")), "SKILL.md has no license line"
    link = text_or_none(extra.get("source")) or own_link(source)     # the reviewed folder, when its author names no other place
    if first_party:     # ours: the repo's own licence, and the folder in the public repo once its address is on file
        licence, licence_missing = licence or own_licence(), "this repo has no licence file that this script knows"
    return {
        "id": skill,
        "name": folder,
        "description": meta["description"],
        "author": known("author", None if first_party else skill.split("/")[0], "a first-party folder path holds no login"),
        "first_party": first_party,
        "license": known("license", licence, licence_missing),
        "source": known("source", link, "the public repo has no address yet (scripts/public-repo.txt)"),
        "path": public_path(source),
        "tree_sha256": digest,
        "reviewed": known("reviewed", reviewed, no_record if first_party else "its files differ from the ones that were reviewed"),
        "agents": agents,
        "install": known("install", "python3 install.py %s %s" % (skill, ready[0]) if ready and not hidden else None,
                         "its status is not listed, so install.py refuses it" if hidden else "it installs for no agent"),
        "capabilities": capabilities(source, rels),
        "result": known("result", None, "not computed: this script reads no results file yet"),
        "status": known("status", record.get("status") if record else None, no_record),
        "reasons": reasons,
    }


def own_licence():
    """MIT when the repo's LICENSE is the MIT text, else None: any other licence is for a person to name."""
    f = ROOT / "LICENSE"
    return "MIT" if f.is_file() and f.read_text(encoding="utf-8").startswith("MIT License\n") else None


def own_link(source):
    """The skill's folder in the public repo. The address is one line, https://github.com/<login>/<repo>."""
    f = ROOT / "scripts/public-repo.txt"
    if not f.is_file():
        return None
    address = f.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+", address):
        raise Unreadable("%s does not hold one GitHub repo address" % f)
    return "%s/tree/main/%s" % (address, public_path(source))


def public_path(source):
    """Where the folder lies in the public repo: ours in skills/<name>, a community skill where it is here."""
    rel = source.relative_to(ROOT).as_posix()
    return rel if rel.startswith("community/") else "skills/" + source.name


def head(read_git, paths):
    """(commit, date, reason). Null unless asked for, and null when the indexed files differ from the commit."""
    if not read_git:
        return None, None, "git was not read: run with --git"

    def git(*args):
        done = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True,
                              env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        return done.stdout.strip() if done.returncode == 0 else None
    try:
        state = git("status", "--porcelain", "--ignored", "--", *paths)
        # Python's caches and Finder's files are never indexed, so they do not count.
        if state is None or [line for line in state.splitlines() if not re.search(r"^!! .*(?:__pycache__/|\.pyc|\.DS_Store)$", line)]:
            return None, None, "the indexed files are not all committed, or git could not be read"
        line = git("log", "-1", "--format=%H %cs")
    except OSError:
        line = None
    if not line:
        return None, None, "git could not be read"
    return tuple(line.split()) + (None,)


def not_public():
    """Our own skills that are not public yet: the first word of each line of the list, where there is one."""
    f = ROOT / "scripts/not-public.txt"
    return {line.split()[0] for line in f.read_text(encoding="utf-8").splitlines() if line.strip()} if f.is_file() else set()


def build(read_git=False):
    """(index, notes). notes name the community skills that were left out, and why."""
    skills, notes = [entry(skill) for skill in sorted(set(installer.SKILLS) - not_public())], []
    for skill in installer.community_ids():
        problem = installer.unsafe_community(skill)
        record = None
        if not problem:
            record, problem = installer.review_of(skill)
            if problem and record and record.get("status") == "hidden":
                problem = None   # hidden stays in, so its page can say how to delete a copy
        if problem:
            notes.append("left out %s: %s" % (skill, problem))
        else:
            skills.append(entry(skill, record))
    seen = set(installer.community_ids())
    present = {p.relative_to(ROOT / "community").as_posix() for p in (ROOT / "community").glob("*/*") if p.is_dir()}
    recorded = {p.relative_to(ROOT / "reviews").as_posix()[:-5] for p in (ROOT / "reviews").glob("*/*.json")}
    notes += ["left out %s: not a <login>/<name> folder with a SKILL.md" % skill for skill in sorted((present | recorded) - seen)]
    used = [s["path"] for s in skills] + ["install.py", "scripts/build_skills_index.py"]
    used += [p for p in ("community", "reviews", "evals") if (ROOT / p).exists()]
    commit, date, why = head(read_git, used)
    return {"repo_commit": commit, "commit_date": date, "skills": skills,
            "reasons": {"repo_commit": why, "commit_date": why} if why else {}}, notes


def refuse_out(out):
    """Why this output path is not allowed, or None."""
    if installer.inside(out, ROOT) and out != LIST and ROOT / "site/data" not in out.parents:
        return "inside this repo only %s may be written" % LIST.relative_to(ROOT).as_posix()
    if out.suffix != ".json" or out.is_dir():
        return "it is not a .json file"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(LIST), help="the file to write (default: %s)" % LIST.relative_to(ROOT).as_posix())
    ap.add_argument("--git", action="store_true", help="read the commit and its date with git (read-only)")
    args = ap.parse_args(argv)
    out = Path(args.out).resolve()
    problem = refuse_out(out)
    if problem:
        print("not written to %s: %s" % (out, problem), file=sys.stderr)
        return 2
    try:
        index, notes = build(args.git)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".skills-index-", dir=str(out.parent)) as stage:
            new = Path(stage) / out.name
            new.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            new.replace(out)
    except (Unreadable, OSError, UnicodeDecodeError) as error:
        print("index not written: %s" % error, file=sys.stderr)
        return 1
    for note in notes:
        print(note, file=sys.stderr)
    for skill in index["skills"]:
        if not skill["first_party"]:
            print("community  %-40s %s, %s" % (skill["id"], skill["status"], "tested" if skill["result"] else "Not tested yet"))
    print("wrote %s: %d skills, %d left out" % (out, len(index["skills"]), len(notes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
