#!/usr/bin/env python3
"""Offline tests for scripts/record_review.py. Usage: python3 -I -B tests/submission/test_check_record_review.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = "octocat/meeting-notes"
_spec = importlib.util.spec_from_file_location("install", ROOT / "install.py")
installer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(installer)
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class Record(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / "repo"
        (self.repo / "scripts").mkdir(parents=True)
        for name in ("install.py", "scripts/build_skills_index.py", "scripts/check_submission.py", "scripts/record_review.py"):
            shutil.copyfile(ROOT / name, self.repo / name)
        for path in installer.SKILLS.values():
            shutil.copytree(ROOT / path, self.repo / path, ignore=shutil.ignore_patterns("__pycache__", "profile.md"))
        for part in ("community", "evals"):
            shutil.copytree(ROOT / "examples/add-a-skill" / part / "your-login", self.repo / part / "octocat")
        self.git("init", "-q", "-b", "main")
        self.commit()
        said = self.run_script("check_submission.py", "community/" + SKILL)[1]
        self.shas = [line.split(": ")[1] for line in said.splitlines() if line.startswith("SHA-256")]
        self.record = self.repo / "reviews" / (SKILL + ".json")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "core.hooksPath=/dev/null",
                               "-c", "commit.gpgsign=false", "-C", str(self.repo)] + list(args),
                              capture_output=True, text=True, env=CLEAN, check=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "all")

    def run_script(self, name, *args):
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "scripts" / name)] + list(args),
                              capture_output=True, text=True, cwd=self.repo, env=CLEAN)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def review(self, shas=None):
        skill, example = shas or self.shas
        return self.run_script("record_review.py", SKILL, "--skill-sha", skill, "--example-sha", example)

    def installs(self):
        home = self.repo.parent / "home"
        home.mkdir(exist_ok=True)
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "install.py"), SKILL, "claude", "--project", str(home)],
                              capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_a_read_skill_is_listed_and_installs_and_can_be_hidden(self):
        self.assertIn("no review on record", self.installs()[1])
        code, said = self.review()
        self.assertEqual(code, 0, said)
        record = json.loads(self.record.read_text())
        self.assertEqual((record["status"], record["commit"]), ("listed", self.git("rev-parse", "HEAD")))
        said = self.run_script("build_skills_index.py")[1]
        self.assertRegex(said, r"community  octocat/meeting-notes +listed, Not tested yet")
        self.assertEqual(self.installs()[0], 0)
        self.assertEqual(self.run_script("record_review.py", SKILL, "--hide")[0], 0)
        self.assertEqual(json.loads(self.record.read_text()), dict(record, status="hidden"))
        self.assertIn("not listed", self.installs()[1])

    def test_files_that_changed_after_the_reading_are_not_recorded(self):
        for path in ("community/%s/SKILL.md", "evals/%s/prompt.md"):
            with self.subTest(path=path):
                f = self.repo / (path % SKILL)
                before = f.read_bytes()
                f.write_bytes(before + b"One more line.\n")
                self.commit()
                code, said = self.review()
                self.assertEqual(code, 1, said)
                self.assertFalse(self.record.exists())
                f.write_bytes(before)
                self.commit()

    def test_what_is_not_committed_or_not_there_is_not_recorded(self):
        self.git("rm", "-rq", "--cached", "community")
        self.assertIn("not committed", self.review()[1])
        self.assertEqual(self.run_script("record_review.py", "octocat/other", "--hide")[0], 1)
        self.assertEqual(self.run_script("record_review.py", "../x", "--hide")[0], 1)
        self.assertEqual(self.run_script("record_review.py", SKILL)[0], 1)
        self.assertEqual(self.run_script("record_review.py", SKILL, "--hide")[0], 1)
        self.assertFalse(self.record.exists())


if __name__ == "__main__":
    unittest.main()
