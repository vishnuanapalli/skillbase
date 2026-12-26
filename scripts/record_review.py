#!/usr/bin/env python3
"""For the owner of this repo: lists a community skill after its pull request is merged, or hides one.

  python3 scripts/record_review.py octocat/pdf-forms --skill-sha <SHA-256> --example-sha <SHA-256>
  python3 scripts/record_review.py octocat/pdf-forms --hide

The two SHA-256 are the ones scripts/check_submission.py printed when a person read the files. If the merged files give
others, something changed after the reading and nothing is written. The record goes to reviews/<login>/<name>.json. Until
it is there, install.py refuses the skill and the list of skills leaves it out. It commits nothing.

A result on someone else's skill is no part of this: a newly listed skill is "No result here yet".
"""
import argparse
import datetime
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("check_submission", ROOT / "scripts/check_submission.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)
installer = checker.installer


def git(*args):
    done = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def write(skill, record):
    path = ROOT / "reviews" / (skill + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print("wrote %s: %s" % (path.relative_to(ROOT), record["status"]))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill", help="<login>/<name>")
    ap.add_argument("--skill-sha", help="SHA-256 of the skill, as printed when it was read")
    ap.add_argument("--example-sha", help="SHA-256 of the example, as printed when it was read")
    ap.add_argument("--hide", action="store_true", help="take the skill off the list; its files stay until you delete them")
    args = ap.parse_args(argv)
    if not installer.COMMUNITY_ID.fullmatch(args.skill) or not (ROOT / "community" / args.skill / "SKILL.md").is_file():
        print("no skill at community/%s" % args.skill)
        return 1
    if args.hide:
        record = installer.review_of(args.skill)[0]
        if not record:
            print("%s has no review on record, so it is not listed" % args.skill)
            return 1
        return write(args.skill, dict(record, status="hidden"))
    places = ["community/" + args.skill, "evals/" + args.skill]
    sent = checker.Submission(str(ROOT / places[0]))
    now = dict(sent.hashes())
    for label, read in (("skill", args.skill_sha), ("example", args.example_sha)):
        if not read or now.get(label) != read:
            print("not written: the SHA-256 of the %s is %s, you gave %s" % (label, now.get(label), read))
            return 1
    commit = git("log", "-1", "--format=%H", "--", *places)
    if not commit or git("status", "--porcelain", "--", *places) != "":
        print("not written: the two folders are not committed here, so there is no commit to name. Pull main first")
        return 1
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    return write(args.skill, {"tree_sha256": now["skill"], "evals_sha256": now["example"], "commit": commit, "date": today, "status": "listed"})


if __name__ == "__main__":
    sys.exit(main())
