#!/usr/bin/env python3
"""Offline tests for scripts/build_skills_index.py. Usage: python3 -I -B tests/index/test_build_skills_index.py

Every test that plants something works in a throwaway copy of the repo. No git command runs in the real one.
"""
import hashlib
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
# Where each skill lies here. The index gives its place in the public repo, skills/<name>.
FIRST_PARTY = {"build-compass": "skills/build-compass", "handoff": "skills/handoff", "my-voice": "skills/my-voice",
               "research": "skills/research"}
LATER = ROOT / "scripts/not-public.txt"        # ours, and not public yet: the first word of each line. The public repo has no such file.
PUBLIC = set(FIRST_PARTY) - {line.split()[0] for line in (LATER.read_text(encoding="utf-8") if LATER.is_file() else "").splitlines() if line.strip()}
# Without GIT_DIR and the like, so that a git command here can only reach the throwaway repo.
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
# The agreed keys, in order.
TOP = ["repo_commit", "commit_date", "skills", "reasons"]
KEYS = ["id", "name", "description", "author", "first_party", "license", "source", "path", "tree_sha256", "reviewed", "agents",
        "install", "capabilities", "result", "status", "reasons"]
SKILL = """---
name: pdf-forms
description: "Fills PDF forms: reads the fields, asks, then writes."
license: MIT
metadata:
  agents: claude, codex
  source: https://github.com/octocat/pdf-forms
---
Read https://example.org/spec. Then run the script.
"""


def fingerprint(folder):
    """The documented tree hash, written again so that the script does not check itself."""
    whole = hashlib.sha256()
    for rel in sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()
                      and "__pycache__" not in p.parts and p.name != ".DS_Store"):
        if rel != "references/profile.md":
            whole.update(rel.encode() + b"\0" + hashlib.sha256(Path(folder, rel).read_bytes()).hexdigest().encode() + b"\n")
    return whole.hexdigest()


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.out = self.temp / "out/skills.json"

    def run_in(self, repo, *args):
        done = subprocess.run([sys.executable, "-I", "-B", str(repo / "scripts/build_skills_index.py")] + [str(a) for a in args],
                              capture_output=True, text=True, cwd=self.temp, env=dict(CLEAN, HOME=str(self.temp / "no-home")))
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def index(self):
        return json.loads(self.out.read_text(encoding="utf-8"))


class ThisRepo(Case):
    def test_the_four_skills_in_the_agreed_shape(self):
        code, text = self.run_in(ROOT, "--out", self.out)
        self.assertEqual(code, 0, text)
        index = self.index()
        self.assertEqual(list(index), TOP)
        ours = [s for s in index["skills"] if s["first_party"]]      # community/ holds other people's, once one is listed
        self.assertEqual({s["id"]: s["path"] for s in ours}, {name: "skills/" + name for name in PUBLIC})
        for skill in ours:
            with self.subTest(skill=skill["id"]):
                self.assertEqual(list(skill), KEYS)
                self.assertTrue(skill["first_party"])
                self.assertEqual(skill["tree_sha256"], fingerprint(ROOT / FIRST_PARTY[skill["id"]]))
                self.assertIn("description: " + skill["description"], (ROOT / FIRST_PARTY[skill["id"]] / "SKILL.md").read_text(encoding="utf-8"))
                self.assertEqual(skill["agents"], {"claude": "installs", "codex": "installs", "cursor": "installs"})
                self.assertEqual(skill["install"], "python3 install.py %s claude" % skill["id"])
                self.assertIsNone(skill["result"])
                self.assertEqual(skill["reasons"]["result"], "not computed: this script reads no results file yet")

    def test_our_own_skills_take_the_repos_licence_and_address(self):
        spec = importlib.util.spec_from_file_location("bsi_own", ROOT / "scripts/build_skills_index.py")
        bsi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bsi)
        with tempfile.TemporaryDirectory() as d:
            bsi.ROOT = Path(d)
            (bsi.ROOT / "scripts").mkdir()
            self.assertEqual((bsi.own_licence(), bsi.own_link(bsi.ROOT / "skills/x")), (None, None))
            (bsi.ROOT / "LICENSE").write_text("Some other licence\n", encoding="utf-8")
            self.assertIsNone(bsi.own_licence())
            (bsi.ROOT / "LICENSE").write_text("MIT License\n\nCopyright\n", encoding="utf-8")
            self.assertEqual(bsi.own_licence(), "MIT")
            address = bsi.ROOT / "scripts/public-repo.txt"
            address.write_text("https://github.com/octocat/skills\n", encoding="utf-8")
            self.assertEqual(bsi.own_link(bsi.ROOT / "skills/x"), "https://github.com/octocat/skills/tree/main/skills/x")
            for bad in ("", "http://github.com/a/b", "https://example.org/a/b", "https://github.com/a", "https://github.com/a/b\nmore"):
                with self.subTest(bad=bad):
                    address.write_text(bad, encoding="utf-8")
                    self.assertRaises(bsi.Unreadable, bsi.own_link, bsi.ROOT / "skills/x")

    def test_every_null_has_a_reason_and_every_reason_a_null(self):
        self.assertEqual(self.run_in(ROOT, "--out", self.out)[0], 0)
        index = self.index()
        for item in [index] + index["skills"]:
            nulls = {k for k, v in item.items() if v is None}
            nulls |= {"reviewed." + k for k, v in (item.get("reviewed") or {}).items() if v is None}
            self.assertEqual(nulls, set(item["reasons"]))
            self.assertTrue(all(item["reasons"].values()))

    def test_two_runs_give_the_same_bytes(self):
        self.run_in(ROOT, "--out", self.out)
        first = self.out.read_bytes()
        self.assertEqual(self.run_in(ROOT, "--out", self.out)[0], 0)
        self.assertEqual(self.out.read_bytes(), first)
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["skills.json"])

    def test_it_never_writes_into_a_worktree_or_a_skill(self):
        for place in (".claude/worktrees/any/site/data/skills.json", "skills/research/skills.json", "community/x.json", "site",
                      ".CLAUDE/worktrees/any/skills.json", "tests/triggers/new.json"):
            with self.subTest(place=place):
                self.assertEqual(self.run_in(ROOT, "--out", ROOT / place)[0], 2)
                self.assertFalse((ROOT / place).is_file())


class PlantedRepo(Case):
    ID = "octocat/pdf-forms"

    def setUp(self):
        super().setUp()
        self.repo = self.temp / "repo"
        for path in FIRST_PARTY.values():
            shutil.copytree(ROOT / path, self.repo / path, ignore=shutil.ignore_patterns("__pycache__", "profile.md"))
        (self.repo / "scripts").mkdir()
        for path in ("install.py", "scripts/build_skills_index.py"):
            shutil.copyfile(ROOT / path, self.repo / path)
        self.source, self.evals = self.repo / "community" / self.ID, self.repo / "evals" / self.ID
        (self.source / "scripts").mkdir(parents=True)
        self.evals.mkdir(parents=True)
        (self.source / "SKILL.md").write_text(SKILL, encoding="utf-8")
        (self.source / "scripts/fill.py").write_text("print('no calls')\n", encoding="utf-8")
        (self.evals / "example.md").write_text("prompt and output\n", encoding="utf-8")

    def review(self, **changes):
        record = {"tree_sha256": fingerprint(self.source), "evals_sha256": fingerprint(self.evals), "status": "listed",
                  "commit": "abc123", "date": "2026-12-30", "rubric_lines": [2, 2, 2, 1, 2, 2, 2]}
        path = self.repo / "reviews" / (self.ID + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(record, **changes)), encoding="utf-8")

    def build(self, *args):
        code, text = self.run_in(self.repo, "--out", self.out, *args)
        self.assertEqual(code, 0, text)
        return {s["id"]: s for s in self.index()["skills"]}, text

    def test_a_reviewed_community_skill(self):
        self.review()
        skill = self.build()[0][self.ID]
        self.assertEqual(skill.pop("tree_sha256"), fingerprint(self.source))
        self.assertEqual(skill, {
            "id": self.ID, "name": "pdf-forms", "description": "Fills PDF forms: reads the fields, asks, then writes.",
            "author": "octocat", "first_party": False, "license": "MIT", "source": "https://github.com/octocat/pdf-forms",
            "path": "community/octocat/pdf-forms",
            "reviewed": {"commit": "abc123", "date": "2026-12-30", "rubric_lines": [2, 2, 2, 1, 2, 2, 2]},
            "agents": {"claude": "installs", "codex": "installs"}, "install": "python3 install.py octocat/pdf-forms claude",
            "capabilities": {"scripts": 1, "network": False, "urls": ["https://example.org/spec", "https://github.com/octocat/pdf-forms"]},
            "result": None, "status": "listed",
            "reasons": {"result": "not computed: this script reads no results file yet"}})

    def test_unreviewed_or_changed_skills_are_left_out_and_named(self):
        found, text = self.build()
        self.assertEqual(sorted(found), sorted(FIRST_PARTY))
        self.assertIn("left out %s: it has no review on record" % self.ID, text)
        self.review()
        (self.source / "scripts/fill.py").write_text("print('changed')\n", encoding="utf-8")
        found, text = self.build()
        self.assertNotIn(self.ID, found)
        self.assertIn("files differ", text)

    def test_a_hidden_skill_stays_in_as_hidden(self):
        self.review(status="hidden")
        skill = self.build()[0][self.ID]
        self.assertEqual(skill["status"], "hidden")
        self.assertIsNone(skill["install"])                      # install.py refuses it, so no install line
        self.assertIsNotNone(skill["reviewed"])
        (self.source / "scripts/fill.py").write_text("print('changed')\n", encoding="utf-8")
        skill = self.build()[0][self.ID]
        self.assertIsNone(skill["reviewed"])
        self.assertIn("differ", skill["reasons"]["reviewed"])

    def test_a_skill_of_ours_that_is_not_public_yet_is_not_in_the_index(self):
        def ours():
            self.build()
            return {s["id"] for s in self.index()["skills"] if s["first_party"]}
        self.assertEqual(ours(), set(FIRST_PARTY))
        (self.repo / "scripts/not-public.txt").write_text("handoff scripts/any.py\n\n", encoding="utf-8")
        self.assertEqual(ours(), set(FIRST_PARTY) - {"handoff"})
        (self.repo / "scripts/not-public.txt").write_text("", encoding="utf-8")
        self.assertEqual(ours(), set(FIRST_PARTY))

    def test_a_folder_that_is_no_skill_is_named(self):
        (self.repo / "community/octocat/Bad_Name").mkdir()
        self.assertIn("left out octocat/Bad_Name", self.build()[1])

    def test_an_empty_licence_and_an_upper_case_script(self):
        (self.source / "SKILL.md").write_text(SKILL.replace("license: MIT", "license: # none yet"), encoding="utf-8")
        (self.source / "scripts/RUN.PY").write_text("print(1)\n", encoding="utf-8")
        self.review()
        skill = self.build()[0][self.ID]
        self.assertIsNone(skill["license"])
        self.assertEqual(skill["capabilities"]["scripts"], 2)

    def test_a_missing_review_field_is_null_with_a_reason(self):
        self.review(date=None)
        skill = self.build()[0][self.ID]
        self.assertIsNone(skill["reviewed"]["date"])
        self.assertIn("reviewed.date", skill["reasons"])

    def test_network_calls_are_found(self):
        for text in ("import requests\n", "curl https://example.org/x\n", "npx some-tool\n", "urllib.request.urlopen(x)\n",
                     "from urllib import request\n", "import os, socket\n", "const n = require('net')\n", "x\nscp a host:b\n"):
            with self.subTest(text=text):
                (self.source / "scripts/fill.py").write_text(text, encoding="utf-8")
                self.review()
                self.assertTrue(self.build()[0][self.ID]["capabilities"]["network"])

    def test_an_agent_that_cannot_install_is_only_declared(self):
        installer = self.repo / "install.py"
        text = installer.read_text(encoding="utf-8")
        broken = text.replace('    dest = base / AGENTS[agent] / name\n',
                              '    dest = base / AGENTS[agent] / name\n    if agent == "claude":\n        return False, "broken"\n')
        self.assertNotEqual(broken, text)
        installer.write_text(broken, encoding="utf-8")
        self.review()
        found = self.build()[0]
        self.assertEqual(found[self.ID]["agents"], {"claude": "declared", "codex": "installs"})
        self.assertEqual(found[self.ID]["install"], "python3 install.py octocat/pdf-forms codex")
        self.assertEqual(found["research"]["agents"], {"codex": "installs", "cursor": "installs"})

    def test_a_file_it_cannot_read_leaves_the_old_index(self):
        self.build()
        before = self.out.read_bytes()
        for text in ("no frontmatter\n", SKILL.replace("name: pdf-forms", "name: other"), SKILL.replace("claude, codex", "claude, toaster"),
                     SKILL.replace('description: "Fills', "description: >\n  Fills")):
            with self.subTest(text=text[:40]):
                (self.source / "SKILL.md").write_text(text, encoding="utf-8")
                self.review()
                code, said = self.run_in(self.repo, "--out", self.out)
                self.assertEqual(code, 1)
                self.assertIn("index not written", said)
                self.assertEqual(self.out.read_bytes(), before)

    def test_the_default_output_is_at_the_top_or_in_the_site_folder(self):
        self.review()
        code, said = self.run_in(self.repo)
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"community  octocat/pdf-forms +listed, Not tested yet")
        self.assertTrue((self.repo / "skills.json").is_file())
        (self.repo / "site").mkdir()
        self.assertEqual(self.run_in(self.repo)[0], 0)
        self.assertTrue((self.repo / "site/data/skills.json").is_file())

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_the_commit_is_read_on_request_and_only_when_it_is_true(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.org",
                                   "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"] + list(args),
                                  check=True, capture_output=True, text=True, env=CLEAN).stdout.strip()
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "x")
        self.build()
        self.assertIsNone(self.index()["repo_commit"])
        self.build("--git")
        self.assertEqual(self.index()["repo_commit"], git("rev-parse", "HEAD"))
        self.assertRegex(self.index()["commit_date"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(self.index()["reasons"], {})
        (self.repo / ".git/info/exclude").write_text("__pycache__/\n", encoding="utf-8")
        (self.repo / "skills/research/scripts/__pycache__").mkdir()
        (self.repo / "skills/research/scripts/__pycache__/x.pyc").write_bytes(b"x")
        self.build("--git")
        self.assertIsNotNone(self.index()["repo_commit"])        # a cache is not an edit
        (self.repo / "skills/research/SKILL.md").write_text("---\nname: research\ndescription: Edited.\n---\n", encoding="utf-8")
        self.build("--git")
        self.assertIsNone(self.index()["repo_commit"])
        self.assertIn("not all committed", self.index()["reasons"]["repo_commit"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
