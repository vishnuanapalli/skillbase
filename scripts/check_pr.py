#!/usr/bin/env python3
"""Check S9: a pull request that adds a skill touches one skill, in its author's own folder, from an account 30 days old or more.

  python3 scripts/check_pr.py --author <login> --created-at <date from GitHub> --paths-file <file>
  python3 scripts/check_pr.py --author <login> --account-days 400 community/<login>/<name>/SKILL.md ...

The changed paths come from `git diff --name-only --no-renames -z <base>...<head>`, or as arguments. The author can also come from
the event file GitHub gives a workflow (--event); that file does not hold the account's age. It reads names only: no file of the
pull request is opened or run. Prints one PASS or FAIL line with the reasons under it. Exit 0 or 1. Something not known is a FAIL.
"""
import argparse
import datetime
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("check_submission", Path(__file__).resolve().parent / "check_submission.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)
MIN_DAYS = 30


def skill_of(path):
    """<login>/<name> when the path is a file in a skill's folder or in its example's folder, else None."""
    parts = path.split("/")
    if len(parts) < 4 or parts[0] not in ("community", "evals") or "\\" in path or {"", ".", ".."} & set(parts):
        return None
    skill = "/".join(parts[1:3])
    return skill if checker.installer.COMMUNITY_ID.fullmatch(skill) else None


def author_in(event):
    try:
        login = json.loads(Path(event).read_text(encoding="utf-8"))["pull_request"]["user"]["login"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return login if isinstance(login, str) else None


def days_since(created):
    try:
        then = datetime.datetime.strptime(created or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds() / 86400


def problems(paths, author, days):
    """(what is wrong, the one skill this is about or None)."""
    out, skills = [], {skill_of(p) for p in paths}
    own = sorted(s for s in skills if s and s.split("/")[0] == author)
    if not paths:
        out.append("it changes no file")
    if not author:
        out.append("its author is not known")
    skill = own[0] if len(own) == 1 else None
    for path in paths:
        if skill_of(path) is None or skill_of(path) != skill:
            out.append("%s: a pull request may change one skill only, in community/%s/<name>/ and evals/%s/<name>/" % (
                path, author or "<login>", author or "<login>"))
        elif not all(checker.PLAIN_NAME.fullmatch(part) for part in path.split("/")):
            out.append("%s: a file name may hold only a to z, A to Z, 0 to 9, dot, _ and -, and no - in front" % path)
    if days is None:
        out.append("the account's age is not known, so this cannot pass")
    elif days < MIN_DAYS:
        out.append("the account is %d days old: it must be at least %d" % (max(0, days), MIN_DAYS))
    return out, skill


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="the changed paths")
    ap.add_argument("--paths-file", help="a file with the changed paths, one a line or split by NUL")
    ap.add_argument("--author", help="the GitHub login that opened the pull request")
    ap.add_argument("--event", help="GitHub's event file, to read the author from")
    ap.add_argument("--created-at", help="when the account was made, as GitHub writes it: 2020-01-31T10:00:00Z")
    ap.add_argument("--account-days", type=float, help="the account's age in days")
    ap.add_argument("--folder-file", help="write the one skill folder here, or nothing when there is not exactly one")
    args = ap.parse_args(argv)
    paths = list(args.paths)
    if args.paths_file:
        text = Path(args.paths_file).read_bytes().decode("utf-8", "replace")
        paths += [p for p in text.split("\0" if "\0" in text else "\n") if p]
    author = author_in(args.event) if args.event else args.author
    days = args.account_days if args.account_days is not None else days_since(args.created_at)
    found, skill = problems(paths, author, days)
    if args.folder_file:
        Path(args.folder_file).write_text("community/" + skill if skill else "", encoding="utf-8")
    print("%s  S9  One skill, in the author's own folder, from an account %d days old or more" % ("FAIL" if found else "PASS", MIN_DAYS))
    for why in found:
        print("      FAIL " + checker.clean(why, 400))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
