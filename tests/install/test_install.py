#!/usr/bin/env python3
"""Offline tests for the repo's install.py, in throwaway folders. Usage: python3 -I -B tests/install/test_install.py"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = {"claude": ".claude/skills", "codex": ".agents/skills", "cursor": ".cursor/skills"}
SKILLS = {"build-compass": ROOT / "skills/build-compass", "my-voice": ROOT / "skills/my-voice",
          "research": ROOT / "skills/research", "handoff": ROOT / "skills/handoff"}
PROFILE = "# Voice profile\n## Rules\n```rules\ncontractions = always\n```\n"


def install(*args, cwd=None):
    done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "install.py")] + [str(a) for a in args],
                          capture_output=True, text=True, cwd=cwd)
    return done.returncode, done.stdout + done.stderr


def tree(folder):
    return sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store")


class AgentInstall(unittest.TestCase):
    def test_every_skill_lands_whole_in_every_agents_folder(self):
        for skill, source in SKILLS.items():
            for agent, sub in AGENTS.items():
                with self.subTest(skill=skill, agent=agent), tempfile.TemporaryDirectory() as home:
                    code, out = install(skill, agent, "--home", home)
                    self.assertEqual(code, 0, out)
                    dest = Path(home, sub, skill)
                    self.assertEqual(tree(dest), tree(source))
                    for rel in tree(source):
                        self.assertEqual((dest / rel).read_bytes(), (source / rel).read_bytes(), rel)
                    self.assertEqual([p.name for p in Path(home).iterdir()], [sub.split("/")[0]])

    def test_installed_scripts_run_from_their_new_place(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(install("all", "claude", "--home", home)[0], 0)
            base = Path(home, ".claude/skills")
            gate = subprocess.run([sys.executable, "-I", "-B", str(base / "build-compass/scripts/gate.py"),
                                   "--project", home, "status"], capture_output=True, text=True)
            self.assertIn("GATE:", gate.stdout)
            profile, draft = Path(home, "profile.md"), Path(home, "draft.txt")
            profile.write_text(PROFILE, encoding="utf-8")
            draft.write_text("I do not know.\n", encoding="utf-8")
            check = subprocess.run([sys.executable, "-I", "-B", str(base / "my-voice/scripts/check_draft.py"), "check",
                                    "--profile", str(profile), "--kind", "email", str(draft)], capture_output=True, text=True)
            self.assertIn("contractions", check.stdout + check.stderr)
            self.assertNotEqual(check.returncode, 0)

    def test_all_all_installs_six_copies(self):
        with tempfile.TemporaryDirectory() as home:
            code, out = install("all", "all", "--home", home)
            self.assertEqual(code, 0, out)
            for skill in SKILLS:
                for sub in AGENTS.values():
                    self.assertTrue(Path(home, sub, skill, "SKILL.md").is_file())

    def test_nothing_is_replaced_without_force(self):
        with tempfile.TemporaryDirectory() as home:
            install("my-voice", "claude", "--home", home)
            marker = Path(home, ".claude/skills/my-voice/SKILL.md")
            marker.write_text("edited by the user")
            code, out = install("my-voice", "claude", "--home", home)
            self.assertEqual(code, 1)
            self.assertIn("--force", out)
            self.assertEqual(marker.read_text(), "edited by the user")
            self.assertEqual(install("my-voice", "claude", "--home", home, "--force")[0], 0)
            self.assertNotEqual(marker.read_text(), "edited by the user")

    def test_force_keeps_a_profile_inside_my_voice(self):
        with tempfile.TemporaryDirectory() as home:
            install("my-voice", "claude", "--home", home)
            kept = Path(home, ".claude/skills/my-voice/references/profile.md")
            kept.write_text(PROFILE, encoding="utf-8")
            code, out = install("my-voice", "claude", "--home", home, "--force")
            self.assertEqual(code, 0, out)
            self.assertIn("profile inside it was kept", out)
            self.assertEqual(kept.read_text(encoding="utf-8"), PROFILE)

    def test_project_install(self):
        with tempfile.TemporaryDirectory() as project:
            self.assertEqual(install("build-compass", "codex", "--project", project)[0], 0)
            self.assertTrue(Path(project, ".agents/skills/build-compass/SKILL.md").is_file())

    def test_no_arguments_lists_and_installs_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            code, out = install("--home", home)
            self.assertEqual(code, 0)
            for word in ("build-compass", "my-voice", "claude", "codex", "cursor", "chat"):
                self.assertIn(word, out)
            self.assertEqual(list(Path(home).iterdir()), [])

    def test_chat_options_are_refused_for_an_agent(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(install("my-voice", "claude", "--home", home, "--profile", "x.md")[0], 2)
            self.assertEqual(list(Path(home).iterdir()), [])


class ChatZip(unittest.TestCase):
    def names(self, path):
        with zipfile.ZipFile(path) as archive:
            return sorted(archive.namelist())

    def test_zip_has_the_skill_folder_at_the_top_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as out:
            code, text = install("my-voice", "chat", "--out", out)
            self.assertEqual(code, 0, text)
            self.assertEqual(self.names(Path(out, "my-voice.zip")), ["my-voice/" + rel for rel in tree(SKILLS["my-voice"])
                                                                     if rel != "references/profile.md"])
            self.assertIn("no profile inside", text)
            with zipfile.ZipFile(Path(out, "my-voice.zip")) as archive:
                self.assertEqual(archive.read("my-voice/SKILL.md"), (SKILLS["my-voice"] / "SKILL.md").read_bytes())

    def test_zip_with_a_profile_is_a_personal_copy(self):
        with tempfile.TemporaryDirectory() as out:
            profile = Path(out, "my-voice-profile.md")
            profile.write_text(PROFILE, encoding="utf-8")
            code, text = install("my-voice", "chat", "--out", out, "--profile", profile)
            self.assertEqual(code, 0, text)
            self.assertIn("your own account only", text)
            with zipfile.ZipFile(Path(out, "my-voice.zip")) as archive:
                self.assertEqual(archive.read("my-voice/references/profile.md").decode("utf-8"), PROFILE)

    def test_the_same_input_gives_the_same_zip(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            install("my-voice", "chat", "--out", one)
            install("my-voice", "chat", "--out", two)
            digest = [hashlib.sha256(Path(d, "my-voice.zip").read_bytes()).hexdigest() for d in (one, two)]
            self.assertEqual(digest[0], digest[1])

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as out:
            self.assertEqual(install("build-compass", "chat", "--out", out)[0], 1)          # needs a coding agent
            self.assertEqual(list(Path(out).iterdir()), [])
            self.assertEqual(install("my-voice", "chat", "--out", out, "--profile", Path(out, "none.md"))[0], 1)
            empty = Path(out, "empty.md")
            empty.write_text("  \n")
            self.assertEqual(install("my-voice", "chat", "--out", out, "--profile", empty)[0], 1)
            self.assertEqual(sorted(p.name for p in Path(out).iterdir()), ["empty.md"])
            self.assertEqual(install("my-voice", "chat", "--out", out)[0], 0)
            code, text = install("my-voice", "chat", "--out", out)                             # exists already
            self.assertEqual(code, 1)
            self.assertIn("--force", text)
            self.assertEqual(install("my-voice", "chat", "--out", SKILLS["my-voice"] / "references")[0], 1)
            self.assertFalse((SKILLS["my-voice"] / "references" / "my-voice.zip").exists())

    def test_a_profile_without_a_rules_block_is_named(self):
        with tempfile.TemporaryDirectory() as out:
            profile = Path(out, "p.md")
            profile.write_text("# Voice profile\nNo rules here.\n", encoding="utf-8")
            code, text = install("my-voice", "chat", "--out", out, "--profile", profile)
            self.assertEqual(code, 0)
            self.assertIn("no ```rules block", text)

    def test_project_install_keeps_a_profile_out_of_git(self):
        with tempfile.TemporaryDirectory() as proj:
            code, text = install("my-voice", "claude", "--project", proj)
            self.assertEqual(code, 0, text)
            skill = Path(proj) / ".claude/skills/my-voice"
            self.assertEqual((skill / ".gitignore").read_text(encoding="utf-8"), "references/profile.md\n")
            (skill / "references/profile.md").write_text("# Voice profile\nprivate\n", encoding="utf-8")
            code, text = install("my-voice", "claude", "--project", proj, "--force")
            self.assertEqual(code, 0, text)
            self.assertEqual((Path(proj) / ".agent-skills-backup/.gitignore").read_text(encoding="utf-8"), "*\n")
            self.assertTrue((skill / ".gitignore").is_file())
            self.assertTrue((skill / "references/profile.md").is_file())

    def test_all_chat_makes_only_the_chat_skills(self):
        with tempfile.TemporaryDirectory() as out:
            code, text = install("all", "chat", "--out", out)
            self.assertEqual(code, 0, text)
            self.assertEqual(sorted(p.name for p in Path(out).iterdir()), ["my-voice.zip", "research.zip"])
            self.assertIn("build-compass chat: skipped", text)
            self.assertIn("handoff chat: skipped", text)
            self.assertNotIn("profile", [l for l in text.splitlines() if l.startswith("research chat")][0])


class NothingIsLost(unittest.TestCase):
    """These need a copy of the repo, because each one damages or links the source."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo, self.home = Path(temp.name, "repo"), Path(temp.name, "home")
        self.home.mkdir()
        for path in ("skills/build-compass", "skills/my-voice"):
            shutil.copytree(ROOT / path, self.repo / path)
        shutil.copyfile(ROOT / "install.py", self.repo / "install.py")
        self.source = self.repo / "skills/my-voice"
        self.dest = self.home / ".claude/skills/my-voice"

    def run_copy(self, *args):
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "install.py")] + [str(a) for a in args],
                              capture_output=True, text=True, cwd=self.home)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def test_a_link_to_the_repo_never_empties_the_repo(self):
        before = tree(self.source)
        self.dest.parent.parent.mkdir()
        self.dest.parent.symlink_to(self.repo / "skills")            # the whole skills folder is a link
        self.assertEqual(self.run_copy("my-voice", "claude", "--home", self.home, "--force")[0], 1)
        self.assertEqual(tree(self.source), before)
        self.dest.parent.unlink()
        self.dest.parent.mkdir()
        self.dest.symlink_to(self.source)                            # only the skill is a link
        self.assertEqual(self.run_copy("my-voice", "claude", "--home", self.home, "--force")[0], 1)
        self.assertEqual(tree(self.source), before)

    def test_a_link_in_other_letter_case_is_still_this_repo(self):
        other = Path(str(self.repo / "skills").swapcase())
        if not other.is_dir():
            self.skipTest("letter case counts on this disk")
        self.dest.parent.parent.mkdir()
        self.dest.parent.symlink_to(other)
        note = self.source / "note.md"
        note.write_text("mine", encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "install.py"), "my-voice", "claude", "--force"],
                              capture_output=True, text=True, cwd=self.home, env=dict(os.environ, HOME=str(self.home)))
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertTrue(note.is_file())

    def test_a_home_inside_a_skill_is_refused(self):
        before = tree(self.source)
        self.assertEqual(self.run_copy("build-compass", "claude", "--home", self.source)[0], 1)
        self.assertEqual(tree(self.source), before)

    def test_a_failed_replace_leaves_the_old_copy_and_profile(self):
        self.run_copy("my-voice", "claude", "--home", self.home)
        (self.dest / "references/profile.md").write_text(PROFILE, encoding="utf-8")
        before = tree(self.dest)
        blocked = self.source / "scripts/check_draft.py"
        blocked.chmod(0)
        try:
            code, out = self.run_copy("my-voice", "claude", "--home", self.home, "--force")
        finally:
            blocked.chmod(0o644)
        self.assertEqual(code, 1, out)
        self.assertEqual(tree(self.dest), before)
        self.assertEqual([p.name for p in self.dest.parent.iterdir()], ["my-voice"])

    def test_force_moves_the_old_copy_aside(self):
        self.run_copy("my-voice", "claude", "--home", self.home)
        (self.dest / "my-notes.md").write_text("mine")
        for number in (1, 2):
            code, out = self.run_copy("my-voice", "claude", "--home", self.home, "--force")
            self.assertEqual(code, 0, out)
            self.assertTrue((self.home / (".agent-skills-backup/claude-my-voice-%d" % number)).is_dir())
        self.assertEqual((self.home / ".agent-skills-backup/claude-my-voice-1/my-notes.md").read_text(), "mine")

    def test_a_profile_left_in_the_repo_is_never_shipped(self):
        (self.source / "references/profile.md").write_text(PROFILE, encoding="utf-8")
        (self.source / "my-voice-profile.md").write_text(PROFILE, encoding="utf-8")
        self.assertEqual(self.run_copy("my-voice", "claude", "--home", self.home)[0], 0)
        self.assertFalse((self.dest / "my-voice-profile.md").exists())
        self.assertFalse((self.dest / "references/profile.md").exists())
        self.assertEqual(self.run_copy("my-voice", "chat", "--out", self.home)[0], 0)
        with zipfile.ZipFile(self.home / "my-voice.zip") as archive:
            self.assertNotIn("my-voice/references/profile.md", archive.namelist())

    def test_a_failed_zip_leaves_the_old_zip(self):
        self.run_copy("my-voice", "chat", "--out", self.home)
        before = (self.home / "my-voice.zip").read_bytes()
        blocked = self.source / "scripts/check_draft.py"
        blocked.chmod(0)
        try:
            self.assertEqual(self.run_copy("my-voice", "chat", "--out", self.home, "--force")[0], 1)
        finally:
            blocked.chmod(0o644)
        self.assertEqual((self.home / "my-voice.zip").read_bytes(), before)
        self.assertEqual([p.name for p in self.home.iterdir()], ["my-voice.zip"])

    def test_a_zip_with_a_profile_is_not_replaced_by_one_without(self):
        profile = self.home / "p.md"
        profile.write_text(PROFILE, encoding="utf-8")
        self.run_copy("my-voice", "chat", "--out", self.home, "--profile", profile)
        before = (self.home / "my-voice.zip").read_bytes()
        code, out = self.run_copy("my-voice", "chat", "--out", self.home, "--force")
        self.assertEqual(code, 1)
        self.assertIn("--profile", out)
        self.assertEqual((self.home / "my-voice.zip").read_bytes(), before)

    def test_bad_paths_get_a_sentence_and_install_nothing(self):
        (self.home / "file").write_text("x")
        (self.home / "binary").write_bytes(b"\xff\xfe\x00")
        for args in (("my-voice", "claude", "--project", ""), ("my-voice", "claude", "--project", self.home / "typo"),
                     ("my-voice", "claude", "--project", self.home / "file"), ("my-voice", "chat", "--out", self.home / "file"),
                     ("my-voice", "chat", "--project", self.home), ("my-voice", "chat", "--profile", self.home),
                     ("my-voice", "chat", "--profile", ""), ("my-voice", "chat", "--profile", self.home / "binary")):
            with self.subTest(args=args):
                # --home as well, so that a broken check can never reach the real home folder.
                self.assertIn(self.run_copy(*args, "--home", self.home)[0], (1, 2))
                self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["binary", "file"])

    def test_a_partly_refused_install_does_not_exit_0(self):
        self.run_copy("my-voice", "claude", "--home", self.home)
        code, out = self.run_copy("my-voice", "all", "--home", self.home)   # claude is refused, the rest succeed
        self.assertEqual(code, 1)
        self.assertNotIn("Next", out)
        self.assertTrue((self.home / ".cursor/skills/my-voice/SKILL.md").is_file())

    def test_a_missing_agent_is_asked_for(self):
        code, out = self.run_copy("my-voice")
        self.assertEqual(code, 2)
        self.assertIn("Which agent?", out)

    def test_a_partial_copy_of_the_repo_is_named(self):
        shutil.rmtree(self.source)
        code, out = self.run_copy("my-voice", "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("full copy of the repo", out)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_out_is_refused_for_an_agent(self):
        self.assertEqual(self.run_copy("my-voice", "claude", "--home", self.home, "--out", "x")[0], 2)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_cache_files_are_never_shipped(self):
        (self.source / "scripts/__pycache__").mkdir()
        (self.source / "scripts/__pycache__/x.pyc").write_bytes(b"x")
        (self.source / ".DS_Store").write_bytes(b"x")
        self.assertEqual(self.run_copy("my-voice", "claude", "--home", self.home)[0], 0)
        self.assertEqual([p.name for p in self.dest.rglob("*") if p.name in ("__pycache__", "x.pyc", ".DS_Store")], [])

    def test_force_replaces_a_zip(self):
        old = self.home / "my-voice.zip"
        old.write_bytes(b"old")
        self.assertEqual(self.run_copy("my-voice", "chat", "--out", self.home, "--force")[0], 0)
        self.assertTrue(zipfile.is_zipfile(old))


# Runs install.py with every file event Python makes written down, so a test can see what was touched.
WATCH = """
import os, runpy, sys
log, script, args = sys.argv[1], sys.argv[2], sys.argv[3:]
seen, out = [], open(log, "w", encoding="utf-8")
def hook(event, values):
    if event == "open" or event.startswith(("os.", "shutil.", "tempfile.")):
        for value in values:
            if isinstance(value, (str, bytes)) or hasattr(value, "__fspath__"):
                seen.append(os.path.abspath(os.fsdecode(value)))
sys.addaudithook(hook)
sys.argv = [script] + args
try:
    runpy.run_path(script, run_name="__main__")
finally:
    out.write("\\n".join(list(seen)))
    out.close()
"""


class AnotherHome(unittest.TestCase):
    """--home <dir>: the real home folder is neither read nor written."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.home, self.real = self.temp / "stand-in", self.temp / "real"
        self.home.mkdir()
        for sub in AGENTS.values():
            (self.real / sub / "my-voice").mkdir(parents=True)
            (self.real / sub / "my-voice/SKILL.md").write_text("the real one", encoding="utf-8")

    def watched(self, *args, home_env):
        log = self.temp / "log"
        done = subprocess.run([sys.executable, "-I", "-B", "-c", WATCH, str(log), str(ROOT / "install.py")] + [str(a) for a in args],
                              capture_output=True, text=True, cwd=self.temp, env=dict(os.environ, HOME=str(home_env)))
        return done.returncode, done.stdout + done.stderr, [Path(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def under(self, folder, paths):
        return [p for p in paths if p == folder or folder in p.parents]

    def test_a_locked_real_home_is_never_needed(self):
        before = tree(self.real)
        self.real.chmod(0)                      # any look inside, even a stat, now fails
        try:
            for extra in ((), ("--force",)):
                code, out, paths = self.watched("all", "all", "--home", self.home, *extra, home_env=self.real)
                self.assertEqual(code, 0, out)
                self.assertEqual(self.under(self.real, paths), [])
                self.assertTrue(self.under(self.home, paths))
        finally:
            self.real.chmod(0o755)
        self.assertEqual(tree(self.real), before)
        self.assertTrue((self.home / ".agent-skills-backup").is_dir())

    def test_the_watcher_does_see_the_home_folder(self):
        """The control: without --home the same watcher reports the (pretend) home, so the test above can fail."""
        code, out, paths = self.watched("research", "claude", home_env=self.real)
        self.assertEqual(code, 0, out)
        self.assertTrue(self.under(self.real, paths))
        self.assertTrue((self.real / ".claude/skills/research/SKILL.md").is_file())

    def test_this_accounts_agent_folders_are_never_touched(self):
        account = Path.home().resolve()
        code, out, paths = self.watched("all", "all", "--home", self.home, home_env=account)
        self.assertEqual(code, 0, out)
        for name in (".claude", ".agents", ".codex", ".cursor", ".agent-skills-backup"):
            self.assertEqual(self.under(account / name, [p for p in paths if ROOT not in p.parents]), [])

    def test_a_tilde_means_the_stand_in_home(self):
        (self.home / "proj").mkdir()
        code, out = install("my-voice", "claude", "--project", "~/proj", "--home", self.home)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.home / "proj/.claude/skills/my-voice/SKILL.md").is_file())
        self.assertEqual(install("my-voice", "chat", "--out", "~/zips", "--home", self.home)[0], 0)
        self.assertTrue((self.home / "zips/my-voice.zip").is_file())

    def test_a_link_out_of_the_stand_in_home_is_refused(self):
        before = tree(self.real)
        (self.home / ".claude").symlink_to(self.real / ".claude")
        code, out = install("research", "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("outside the --home folder", out)
        (self.home / ".claude").unlink()
        self.assertEqual(install("research", "claude", "--home", self.home)[0], 0)
        (self.home / ".agent-skills-backup").symlink_to(self.real)
        self.assertEqual(install("research", "claude", "--home", self.home, "--force")[0], 1)
        self.assertEqual(tree(self.real), before)

    def test_links_inside_a_copy_do_not_lead_out_of_the_stand_in_home(self):
        self.assertEqual(install("my-voice", "claude", "--home", self.home)[0], 0)
        profile = self.home / ".claude/skills/my-voice/references/profile.md"
        profile.symlink_to(self.real / ".claude/skills/my-voice/SKILL.md")
        self.assertIn("outside the --home folder", install("my-voice", "claude", "--home", self.home, "--force")[1])
        profile.unlink()
        (self.home / ".agent-skills-backup").mkdir()
        (self.home / ".agent-skills-backup/.gitignore").symlink_to(self.real / "planted")
        self.assertEqual(install("my-voice", "claude", "--home", self.home, "--force")[0], 1)
        self.assertFalse((self.real / "planted").exists())

    def test_an_empty_or_missing_home_is_refused(self):
        for value in ("", "  ", self.temp / "typo"):
            with self.subTest(value=value):
                code, out = install("my-voice", "claude", "--home", value, cwd=self.temp)
                self.assertEqual(code, 2)
                self.assertIn("--home", out)
        self.assertEqual(sorted(p.name for p in self.temp.iterdir()), ["real", "stand-in"])


def fingerprint(folder):
    """The documented tree hash, written again here so that install.py does not check itself."""
    whole = hashlib.sha256()
    for rel in tree(folder):
        whole.update(rel.encode() + b"\0" + hashlib.sha256(Path(folder, rel).read_bytes()).hexdigest().encode() + b"\n")
    return whole.hexdigest()


class CommunitySkill(unittest.TestCase):
    ID = "octocat/pdf-forms"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.repo, self.home, self.own = self.temp / "repo", self.temp / "stand-in", self.temp / "own"
        self.home.mkdir()
        self.own.mkdir()
        self.source, self.evals = self.repo / "community" / self.ID, self.repo / "evals" / self.ID
        for folder in (self.source / "scripts", self.source / "references", self.evals):
            folder.mkdir(parents=True)
        shutil.copyfile(ROOT / "install.py", self.repo / "install.py")
        (self.source / "SKILL.md").write_text("---\nname: pdf-forms\ndescription: Fills forms.\n---\nDo it.\n", encoding="utf-8")
        (self.source / "scripts/fill.py").write_text("print(1)\n", encoding="utf-8")
        (self.source / "references/profile.md").write_text("A page about form profiles.\n", encoding="utf-8")
        (self.evals / "example.md").write_text("prompt and output\n", encoding="utf-8")

    def run_it(self, *args):
        """HOME is a throwaway folder too, so a run without --home cannot reach the real one."""
        done = subprocess.run([sys.executable, "-I", "-B", str(self.repo / "install.py")] + [str(a) for a in args],
                              capture_output=True, text=True, cwd=self.temp, env=dict(os.environ, HOME=str(self.own)))
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def review(self, **changes):
        record = {"tree_sha256": fingerprint(self.source), "evals_sha256": fingerprint(self.evals), "status": "listed"}
        path = self.repo / "reviews" / (self.ID + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(record, **changes)), encoding="utf-8")

    def test_s8_every_agent_gets_an_equal_copy_before_any_review(self):
        for agent, sub in AGENTS.items():
            with self.subTest(agent=agent):
                code, out = self.run_it(self.ID, agent, "--home", self.home)
                self.assertEqual(code, 0, out)
                self.assertEqual(fingerprint(self.home / sub / "pdf-forms"), fingerprint(self.source))
        self.assertEqual(list(self.own.iterdir()), [])

    def test_your_own_home_needs_a_matching_review(self):
        def refused(word, *where):
            code, out = self.run_it(self.ID, "claude", *where)
            self.assertEqual(code, 1, out)
            self.assertIn(word, out)
            self.assertEqual(list(self.own.iterdir()), [])
        refused("no review on record")
        refused("no review on record", "--home", self.own)       # naming your own home is not a way round
        refused("no review on record", "--project", self.home, "--home", self.home)
        other = Path(str(self.own).swapcase())                   # the same folder where letter case does not count
        if other.is_dir():
            refused("no review on record", "--home", other)
        refused("no review on record", "--home", self.temp)      # holds your own home
        (self.home / ".git").mkdir()
        refused("no review on record", "--home", self.home)      # a project: agents load its skills
        (self.home / ".git").rmdir()
        self.review(status="hidden")
        refused("hidden")
        self.review(tree_sha256="0" * 64)
        refused("files differ")
        self.review(evals_sha256="0" * 64)
        refused("evals differ")
        (self.repo / "reviews" / (self.ID + ".json")).write_text("[", encoding="utf-8")
        refused("cannot be read")
        self.review()
        code, out = self.run_it(self.ID, "claude")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.own / ".claude/skills/pdf-forms/SKILL.md").is_file())
        (self.source / "SKILL.md").write_text("changed after the review", encoding="utf-8")
        self.assertEqual(self.run_it(self.ID, "cursor")[0], 1)

    def test_force_and_backup_work_as_for_any_skill(self):
        self.run_it(self.ID, "claude", "--home", self.home)
        code, out = self.run_it(self.ID, "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("--force", out)
        self.assertEqual(self.run_it(self.ID, "claude", "--home", self.home, "--force")[0], 0)
        self.assertTrue((self.home / ".agent-skills-backup/claude-pdf-forms-1/SKILL.md").is_file())

    def test_a_link_inside_is_refused(self):
        secret = self.temp / "secret"
        secret.write_text("private", encoding="utf-8")
        (self.source / "references/notes.md").symlink_to(secret)
        code, out = self.run_it(self.ID, "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("link", out)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_a_name_that_is_not_the_folder_name_is_refused(self):
        for name in ("my-voice", "pdf-forms\nname: my-voice"):
            (self.source / "SKILL.md").write_text("---\nname: %s\ndescription: x\n---\n" % name, encoding="utf-8")
            self.review()
            for where in ((), ("--home", self.home)):
                code, out = self.run_it(self.ID, "claude", *where)
                self.assertEqual(code, 1, out)
                self.assertIn("not its folder name", out)

    def test_the_review_covers_every_evals_file(self):
        self.review()
        (self.evals / "references").mkdir()
        (self.evals / "references/profile.md").write_text("added after the review", encoding="utf-8")
        self.assertIn("evals differ", self.run_it(self.ID, "claude")[1])
        shutil.rmtree(self.evals)
        self.assertIn("evals are missing", self.run_it(self.ID, "claude")[1])

    def test_a_file_that_cannot_be_read_gets_a_sentence(self):
        self.review()
        blocked = self.source / "scripts/fill.py"
        blocked.chmod(0)
        try:
            self.assertEqual(self.run_it(self.ID, "claude")[0], 1)      # run_it fails on a traceback
        finally:
            blocked.chmod(0o644)

    def test_a_first_party_name_cannot_be_taken(self):
        shutil.copytree(self.source, self.repo / "community/octocat/my-voice")
        code, out = self.run_it("octocat/my-voice", "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("taken", out)

    def test_ids_that_are_not_login_slash_name_are_refused(self):
        for bad in ("../pdf-forms", "octocat/..", "octocat/../../skills", "octocat/pdf-forms/scripts", "/etc", "octocat/PDF",
                    "octocat/", "-o/pdf-forms", "octocat/pdf--forms", "octocat/" + "a" * 65, "o" * 40 + "/pdf-forms", "nope"):
            with self.subTest(bad=bad):
                self.assertEqual(self.run_it("--home", self.home, "--", bad, "claude")[0], 2)
        code, out = self.run_it("octocat/not-here", "claude", "--home", self.home)
        self.assertEqual(code, 1)
        self.assertIn("cannot find SKILL.md", out)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_community_skills_are_listed_and_refused_for_chat(self):
        self.assertIn(self.ID, self.run_it()[1])
        code, out = self.run_it(self.ID, "chat", "--out", self.home)
        self.assertEqual(code, 1)
        self.assertIn("coding agent only", out)
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
