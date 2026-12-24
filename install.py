#!/usr/bin/env python3
"""Put a skill where your agent looks for skills. One command, files only.

  python3 install.py                         list the skills and the agents
  python3 install.py my-voice claude         -> ~/.claude/skills/my-voice
  python3 install.py build-compass codex     -> ~/.agents/skills/build-compass
  python3 install.py build-compass cursor    -> ~/.cursor/skills/build-compass
  python3 install.py all all                 every skill, all three agents
  python3 install.py my-voice codex --project .   this project only (./.agents/skills/my-voice)
  python3 install.py my-voice claude --home /tmp/try   the same install under another folder; your own home is left alone
  python3 install.py octocat/pdf-forms claude          a community skill, from community/octocat/pdf-forms

Ordinary Claude chats (web, desktop, phone) keep no files, so My Voice or Research goes in as an upload:

  python3 install.py my-voice chat           -> ./my-voice.zip, to upload once in the app's skill settings
  python3 install.py my-voice chat --profile my-voice-profile.md
                                             the same zip with your profile inside (your account only)

No network, no settings changed, nothing replaced without --force. With --force the old copy is
moved to ~/.agent-skills-backup (or that folder in the project), and My Voice keeps its own
references/profile.md.

A community skill installs only while its files match the review on record in reviews/<login>/<name>.json.
The one exception is --home with a folder that neither holds your home nor lies in a git project: that is how a
submission is tested before its review.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS = {"build-compass": "skills/build-compass", "my-voice": "skills/my-voice", "research": "skills/research",
          "handoff": "skills/handoff"}
AGENTS = {"claude": ".claude/skills", "codex": ".agents/skills", "cursor": ".cursor/skills"}
CHAT_SKILLS = ("my-voice", "research")
SKIP = ("__pycache__", ".DS_Store")
PROFILE = "references/profile.md"
COMMUNITY_ID = re.compile(r"(?=.{1,39}/)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/(?=.{1,64}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")
NEXT = {"build-compass": 'open the agent in a project and say "build me a ..."',
        "handoff": 'say "save state" before a clear, or "resume" in a project that has a state file',
        "research": 'ask the agent to "research ..." any question; it asks once how deep to go',
        "my-voice": 'ask the agent to "set up my voice", then for any email or text'}


def skill_files(source):
    """Every file a skill ships, relative to its folder, in a fixed order. Never a personal profile.

    In a community skill, and in its evals, references/profile.md is an ordinary file its author sent in, so it counts.
    """
    rels = sorted(p.relative_to(source) for p in source.rglob("*") if p.is_file())
    own = any(source == ROOT / path for path in SKILLS.values())
    return [r for r in rels if not (own and (r.as_posix() == PROFILE or r.name == "my-voice-profile.md"))
            and not any(part in SKIP or part.endswith(".pyc") for part in r.parts)]


def tree_sha256(folder, rels):
    """One hash for a set of files: SHA-256 over "<path>\\0<SHA-256 of the file>\\n" for each, sorted by path."""
    whole = hashlib.sha256()
    for name in sorted(Path(rel).as_posix() for rel in rels):
        whole.update(("%s\0%s\n" % (name, hashlib.sha256((folder / name).read_bytes()).hexdigest())).encode("utf-8"))
    return whole.hexdigest()


def inside(path, folder):
    """True when path is folder or lies in it, however either is spelled (a link, other letter case, another mount path)."""
    for place in [path] + list(path.parents):
        try:
            if place.samefile(folder):
                return True
        except OSError:
            pass  # not there yet
    return False


def skill_path(skill):
    """Where a skill id lives in this repo: a first-party name, or <login>/<name> for a community skill."""
    return ROOT / (SKILLS[skill] if skill in SKILLS else "community/" + skill)


def community_ids():
    """Every community/<login>/<name>/ folder that holds a SKILL.md."""
    found = (p.parent.relative_to(ROOT / "community").as_posix() for p in (ROOT / "community").glob("*/*/SKILL.md"))
    return sorted(i for i in found if COMMUNITY_ID.fullmatch(i))


def unsafe_community(skill):
    """Why a community folder must not be copied anywhere, reviewed or not. None when it may be."""
    source = skill_path(skill)
    if source.name in SKILLS:
        return "its name is taken by a first-party skill"
    if any(p.is_symlink() for p in [source.parent.parent, source.parent, source] + list(source.rglob("*"))):
        return "it holds a link, and a link can point at files outside the skill"
    return None


def misnamed(skill):
    """Why the name inside SKILL.md is wrong: agents show and match that name, so it must be the folder's. None when right."""
    try:
        text = (skill_path(skill) / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "its SKILL.md cannot be read"
    names = re.findall(r"^name:[ \t]*[\"']?([^\"'\s]*)", text.split("\n---", 1)[0], re.M)
    return None if names == [skill.split("/")[-1]] else "the name in its SKILL.md is not its folder name"


def review_of(skill):
    """(record, problem). problem is None only when reviews/<login>/<name>.json matches the files as they are now."""
    try:
        record = json.loads((ROOT / "reviews" / (skill + ".json")).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "it has no review on record"
    except (OSError, ValueError):
        return None, "its review record cannot be read"
    if not isinstance(record, dict):
        return None, "its review record cannot be read"
    source, evals = skill_path(skill), ROOT / "evals" / skill
    if not skill_files(evals) or any(p.is_symlink() for p in [evals.parent, evals] + list(evals.rglob("*"))):
        return record, "its evals are missing, or hold a link"
    try:
        tree, worked = tree_sha256(source, skill_files(source)), tree_sha256(evals, skill_files(evals))
    except OSError as error:
        return record, "one of its files cannot be read: %s" % error
    if record.get("tree_sha256") != tree:
        return record, "its files differ from the ones that were reviewed"
    if record.get("evals_sha256") != worked:
        return record, "its evals differ from the ones that were reviewed"
    if record.get("status") != "listed":
        return record, "its status is %s, not listed" % json.dumps(record.get("status"))
    return record, None


def backup_path(base, agent, name):
    """The first free folder under <base>/.agent-skills-backup, outside every skills folder."""
    number = 1
    while True:
        path = base / ".agent-skills-backup" / ("%s-%s-%d" % (agent, name, number))
        if not path.exists():
            return path
        number += 1


def copy_skill(name, agent, source, base, force, confine=False):
    """Returns (ok, message). Builds the new copy first, then moves the old one aside. Deletes no old copy.

    With confine, a link under base that leads outside it is refused.
    """
    dest = base / AGENTS[agent] / name
    real = dest.resolve()
    if inside(real, source) or inside(source, real):
        return False, "%s is a link to this repo's own copy, so it is already up to date; nothing was changed" % dest
    if any(inside(real, ROOT / part) for part in ("skills", "community", "evals", "reviews")):
        return False, "%s is inside this repo's own skills; nothing was changed" % dest
    if confine:
        for path in (dest.parent, dest / PROFILE, base / ".agent-skills-backup", base / ".agent-skills-backup/.gitignore"):
            if base.resolve() not in path.resolve().parents:
                return False, "%s leads outside the --home folder; nothing was changed" % path
    if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
        return False, "%s is a link or a file, not a skill folder; move it away and run this again" % dest
    if dest.exists() and not force:
        return False, "already installed at %s (add --force to replace it)" % dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".%s-new-" % name, dir=str(dest.parent)))
    note = ""
    try:
        new = stage / name
        for rel in skill_files(source):
            target = new / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, target)
        if dest.exists():
            if name == "my-voice" and (dest / PROFILE).is_file():
                shutil.copyfile(dest / PROFILE, new / PROFILE)
                note = " (your profile inside it was kept)"
            backup = backup_path(base, agent, name)
            backup.parent.mkdir(parents=True, exist_ok=True)
            ignore = backup.parent / ".gitignore"  # old copies can hold a profile: keep them out of git
            if not ignore.exists():
                ignore.write_text("*\n", encoding="utf-8")
            dest.rename(backup)
            note += "; the old copy is in %s" % backup
            try:
                new.rename(dest)
            except OSError:
                backup.rename(dest)
                raise
        else:
            new.rename(dest)
    finally:
        shutil.rmtree(stage, ignore_errors=True)  # only this run's own temporary folder
    return True, "installed at %s%s" % (dest, note)


def has_profile(path, name):
    try:
        with zipfile.ZipFile(path) as archive:
            return "%s/%s" % (name, PROFILE) in archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def expand(text, home):
    """A path as typed. "~" means the --home folder when one was given, so the real home is never touched."""
    if home is None:
        return Path(text).expanduser()
    return home / text[2:] if text == "~" or text.startswith("~/") else Path(text)


def chat_zip(name, source, out, profile, force, home=None):
    """Write <out>/<name>.zip with the folder <name>/ at the top. Returns (ok, message)."""
    if name not in CHAT_SKILLS:
        return False, "%s needs a coding agent (it runs commands in a project); only %s works as a chat upload" % (
            name, ", ".join(CHAT_SKILLS))
    target = out / (name + ".zip")
    if out.resolve() == source or source in out.resolve().parents:
        return False, "choose an --out folder outside the skill folder"
    if target.exists() and not force:
        return False, "%s exists (add --force to replace it)" % target
    text = data = None
    if profile is not None:
        path = expand(profile, home)
        if not path.is_file():
            return False, "no profile file at %s" % path
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return False, "the profile at %s is not a plain text (UTF-8) file" % path
        if not text.strip():
            return False, "the profile at %s is empty" % path
    elif target.exists() and has_profile(target, name):
        return False, "%s has your profile inside and the new zip would not; add --profile <file>, or use another --out" % target
    out.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".%s-new-" % name, dir=str(out)))
    try:
        with zipfile.ZipFile(stage / target.name, "w", zipfile.ZIP_DEFLATED) as archive:
            def add(rel, content):
                # A fixed date keeps the zip the same from one run to the next.
                info = zipfile.ZipInfo("%s/%s" % (name, rel), date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, content)
            for rel in skill_files(source):
                add(rel.as_posix(), (source / rel).read_bytes())
            if data is not None:
                add(PROFILE, data)
        (stage / target.name).replace(target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)  # only this run's own temporary folder
    note = "wrote %s" % target
    if name != "my-voice":
        return True, note
    if text is None:
        return True, note + " (no profile inside: the skill will set one up in the chat)"
    if "```rules" not in text:
        note += " (warning: the profile has no ```rules block, so drafts will not be checked)"
    return True, note + " (your profile is inside: upload it to your own account only, do not share it)"


def listing():
    lines = ["Skills:"]
    lines += ["  %-14s %s" % (name, ROOT / path) for name, path in sorted(SKILLS.items())]
    lines += ["  %-14s %s" % (skill, skill_path(skill)) for skill in community_ids()]
    lines += ["Agents:"] + ["  %-14s ~/%s/<skill>" % (agent, sub) for agent, sub in sorted(AGENTS.items())]
    lines += ["  %-14s a zip to upload in Claude's skill settings (%s only)" % ("chat", ", ".join(CHAT_SKILLS)),
              "", "Example: python3 install.py my-voice claude", "Help:    python3 install.py --help"]
    return "\n".join(lines)


def skill_id(text):
    if text == "all" or text in SKILLS or COMMUNITY_ID.fullmatch(text):
        return text
    raise argparse.ArgumentTypeError("no skill called '%s' (choose from %s, or a community skill as <login>/<name>)" % (
        text, ", ".join(sorted(SKILLS) + ["all"])))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill", nargs="?", type=skill_id, metavar="skill",
                    help="%s, all (these four), or <login>/<name> for a community skill" % ", ".join(sorted(SKILLS)))
    ap.add_argument("agent", nargs="?", choices=sorted(AGENTS) + ["all", "chat"])
    ap.add_argument("--project", help="install into this project folder instead of the home folder")
    ap.add_argument("--profile", help="chat only: put this profile file inside the zip")
    ap.add_argument("--out", default=".", help="chat only: folder for the zip (default: here)")
    ap.add_argument("--force", action="store_true", help="replace an existing copy or zip")
    ap.add_argument("--home", help="use this folder as the home folder; nothing in your own home is read or written")
    args = ap.parse_args(argv)
    home = None
    if args.home is not None:
        if not args.home.strip() or not Path(args.home).is_dir():
            print("no folder at '%s' for --home (create it first, or check the spelling)" % args.home)
            return 2
        home = Path(args.home).resolve()
    if not args.skill:
        print(listing())
        return 0
    if not args.agent:
        print("Which agent? Add one of: %s. Example: python3 install.py %s claude" % (
            ", ".join(sorted(AGENTS) + ["all", "chat"]), args.skill))
        return 2
    names = sorted(SKILLS) if args.skill == "all" else [args.skill]
    missing = [n for n in names if not (skill_path(n) / "SKILL.md").is_file()]
    if missing:
        print("cannot find SKILL.md for: %s (run install.py from a full copy of the repo)" % ", ".join(missing))
        return 1
    if args.agent != "chat" and (args.profile is not None or args.out != "."):
        print("--profile and --out go with `chat` only")
        return 2
    if args.agent == "chat" and args.project is not None:
        print("--project does not go with `chat`; use --out to choose the folder for the zip")
        return 2
    if args.project is not None and (not args.project.strip() or not expand(args.project, home).is_dir()):
        print("no project folder at '%s' (create it first, or check the spelling)" % args.project)
        return 2
    if args.skill not in SKILLS and args.skill != "all":
        if args.agent == "chat":
            print("%s chat: community skills go into a coding agent only, not a chat upload" % args.skill)
            return 1
        problem = unsafe_community(args.skill) or misnamed(args.skill)
        # Before its review a skill may only go into a stand-in home, which is what the submission check does.
        # Not your home under another spelling, and not a git project: agents load skills from both.
        stand_in = (home is not None and args.project is None and not inside(Path("~").expanduser(), home)
                    and not any((folder / ".git").exists() for folder in [home] + list(home.parents)))
        if not problem and not stand_in:
            problem = review_of(args.skill)[1]
        if problem:
            print("%s: not installed, %s" % (args.skill, problem))
            return 1
    code = 0
    if args.agent == "chat":
        if args.skill == "all":
            for skipped in sorted(set(SKILLS) - set(CHAT_SKILLS)):
                print("%s chat: skipped, it needs a coding agent (it runs commands in a project)" % skipped)
            names = list(CHAT_SKILLS)
        for name in names:
            try:
                ok, message = chat_zip(name, ROOT / SKILLS[name], expand(args.out, home), args.profile, args.force, home)
            except OSError as error:
                ok, message = False, "could not write the zip: %s" % error
            print("%s chat: %s" % (name, message))
            code = code or (0 if ok else 1)
        if code == 0:
            print("Next: in Claude, open Plugins in the sidebar, Add, Upload plugin. If you see Customize instead: "
                  "Customize, Skills, +, Create skill, Upload a skill. Code execution must be on.")
            if args.profile is None and "my-voice" in names:
                print("Already uploaded a copy with your profile? Do not replace it with this one: run this again with --profile <file>.")
        return code
    base = expand(args.project, home).resolve() if args.project else home or Path.home()
    for name in names:
        for agent in (sorted(AGENTS) if args.agent == "all" else [args.agent]):
            try:
                ok, message = copy_skill(name.split("/")[-1], agent, skill_path(name), base, args.force,
                                         confine=home is not None and args.project is None)
            except OSError as error:
                ok, message = False, "could not install: %s" % error
            print("%s %s: %s" % (name, agent, message))
            code = code or (0 if ok else 1)
    if code == 0:
        for name in names:
            print("Next (%s): %s." % (name, NEXT.get(name, "start a new session and ask for what the skill does, or name it")))
        if args.agent in ("codex", "all"):
            print("We have not run these skills in Codex. If one does not start by itself, type $<skill>, "
                  "or set omit_skill_descriptions = false under [features] in ~/.codex/config.toml and restart Codex.")
    return code


if __name__ == "__main__":
    sys.exit(main())
