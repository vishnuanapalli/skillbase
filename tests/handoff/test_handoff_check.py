"""Tests for skills/handoff/scripts/handoff_check.py. Run from the repo root:

    python3 -I -B -m unittest discover -s tests/handoff -p 'test_*.py'

A good state file passes. Each planted fault fails with the message that names it. Some inputs
that look odd must still pass. Every project here is made up and built in a temporary folder,
with file times set by hand, so the result does not depend on the clock or on a checkout.
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "skills", "handoff", "scripts", "handoff_check.py")
EXAMPLE = os.path.join(ROOT, "examples", "handoff")
EXAMPLE_STATE = "STATUS.example.md"
SHAPE_DOC = os.path.join(ROOT, "skills", "handoff", "references", "state-file.md")

spec = importlib.util.spec_from_file_location("handoff_check", SCRIPT)
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)

WORK_TIME = time.mktime((2026, 12, 23, 11, 0, 0, 0, 0, -1))   # when the work files were written
SAVE_TIME = WORK_TIME + 3600                                   # when the state file was written

GOOD = """# Status: demo

Saved: 2026-12-23.

## Decided
1. 2026-12-22: "Keep it small."

## Method
- Plan: `docs/plan.md`.

## Done
- The app: `src/app.py`, test output in `proof/tests.txt`.

## Not done
1. Write `docs/usage.md` (not made yet).
2. Ship it.

## Blocked
None.

## Not verified
- Windows.
"""
WORK_FILES = ("docs/plan.md", "src/app.py", "proof/tests.txt")


def write(path, data=b"x\n", when=WORK_TIME):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    os.utime(path, (when, when))


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = hc.main([str(arg) for arg in argv])
    return code, out.getvalue(), err.getvalue()


class Case(unittest.TestCase):
    def project(self, text=GOOD, raw=None, name="STATUS.md", newline=None):
        """A made-up project in a temporary folder. Returns (root, state file)."""
        root = os.path.realpath(tempfile.mkdtemp(prefix="handoff-test-"))
        self.addCleanup(shutil.rmtree, root, True)
        for relative in WORK_FILES:
            write(os.path.join(root, *relative.split("/")))
        state = os.path.join(root, *name.split("/"))
        if raw is None:
            raw = text.encode("utf-8")
            if newline:
                raw = raw.replace(b"\n", newline)
        write(state, raw, SAVE_TIME)
        return root, state

    def passes(self, *argv):
        code, out, err = run(*argv)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertTrue(out.startswith("HANDOFF PASS ("), out)
        return out

    def fails(self, expect, *argv):
        code, out, err = run(*argv)
        self.assertEqual(code, 1, out + err)
        self.assertIn(expect, out)
        self.assertIn("HANDOFF FAIL: ", out.splitlines()[-1])
        self.assertTrue(all(line.startswith(("FAIL ", "HANDOFF FAIL: ")) for line in out.splitlines()), out)
        return out

    def fails_once(self, expect, *argv):
        out = self.fails(expect, *argv)
        self.assertIn("HANDOFF FAIL: 1 problem ", out, "only the planted fault may fail")
        return out


class GoodFiles(Case):
    def test_good_file_passes(self):
        _, state = self.project()
        out = self.passes(state)
        self.assertIn("saved 2026-12-23", out)
        self.assertIn("3 paths on disk, 1 not made yet, newer than 3 files", out)

    def test_repo_example_passes(self):
        root = os.path.realpath(tempfile.mkdtemp(prefix="handoff-example-"))
        self.addCleanup(shutil.rmtree, root, True)
        copy = os.path.join(root, "larder")
        shutil.copytree(EXAMPLE, copy)
        for base, _, files in os.walk(copy):
            for name in files:
                when = SAVE_TIME if name == EXAMPLE_STATE else WORK_TIME
                os.utime(os.path.join(base, name), (when, when))
        self.passes(os.path.join(copy, EXAMPLE_STATE))

    def test_example_in_the_skill_is_the_example_on_disk(self):
        with open(SHAPE_DOC, encoding="utf-8") as handle:
            doc = handle.read()
        with open(os.path.join(EXAMPLE, EXAMPLE_STATE), encoding="utf-8") as handle:
            example = handle.read()
        self.assertIn("```markdown\n" + example + "```", doc)

    def test_default_file_is_status_md_in_the_root(self):
        root, _ = self.project()
        self.passes("--root", root)

    def test_heading_may_say_more_after_the_name(self):
        text = GOOD.replace("## Not done", "## Not done (in order)").replace("## Done", "## Done so far")
        self.passes(self.project(text)[1])

    def test_blocked_may_say_none(self):
        self.passes(self.project(GOOD.replace("None.", "- none"))[1])

    def test_path_marked_not_made_yet_passes(self):
        text = GOOD.replace("2. Ship it.", "2. Then `src/cli.py` (Not made yet).")
        self.assertIn("2 not made yet", self.passes(self.project(text)[1]))

    def test_windows_line_ends_pass(self):
        out = self.passes(self.project(newline=b"\r\n")[1])
        self.assertIn(": 22 lines,", out)

    def test_old_mac_line_ends_pass(self):
        self.passes(self.project(newline=b"\r")[1])

    def test_byte_order_mark_passes(self):
        self.passes(self.project(raw=b"\xef\xbb\xbf" + GOOD.encode("utf-8"))[1])

    def test_utf16_with_its_mark_passes(self):
        self.passes(self.project(raw=GOOD.encode("utf-16"))[1])

    def test_non_english_text_and_path_pass(self):
        text = GOOD.replace('"Keep it small."', "\u300c\u5c0f\u3055\u304f\u4fdd\u3064\u300d \u0627\u062c\u0639\u0644\u0647 "
                            "\u0635\u063a\u064a\u0631\u0627 Gr\u00f6\u00dfe na\u00efve")
        text = text.replace("- Plan: `docs/plan.md`.", "- Plan: `docs/plan.md`, \u8a08\u753b: `docs/\u8a08\u753b.md`.")
        root, state = self.project(text)
        write(os.path.join(root, "docs", "\u8a08\u753b.md"))
        self.assertIn("4 paths on disk", self.passes(state))

    def test_things_in_backticks_that_are_not_paths(self):
        extra = ("- Run `/clear`, then `npm test`, see `https://site.example/a.html`, flag `--max-lines`,\n"
                 "  version `2.x`, site `larder.example`, branch `feature/login`, glob `*.png`, `<name>.md`,\n"
                 "  a command with a missing file inside: `python3 gone/missing.py`.\n")
        text = GOOD.replace("- Plan: `docs/plan.md`.\n", "- Plan: `docs/plan.md`.\n" + extra)
        self.assertIn("3 paths on disk", self.passes(self.project(text)[1]))

    def test_bare_file_name_found_deeper_passes(self):
        text = GOOD.replace("- Windows.", "- Windows. See `app.py` and `src/`.")
        self.assertIn("5 paths on disk", self.passes(self.project(text)[1]))

    def test_heading_inside_a_code_fence_is_not_a_section(self):
        text = GOOD.replace("- Windows.", "- Windows.\n\n```\n## Done\n`no/such.md`\n```")
        self.passes(self.project(text)[1])

    def test_ignored_names_do_not_make_it_stale(self):
        root, state = self.project()
        for relative in (".git/index", "node_modules/pkg/a.js", "__pycache__/a.pyc", "server.log", ".DS_Store"):
            write(os.path.join(root, *relative.split("/")), when=SAVE_TIME + 600)
        self.passes(state)

    def test_ignore_flag(self):
        root, state = self.project()
        write(os.path.join(root, "data", "big.csv"), when=SAVE_TIME + 600)
        write(os.path.join(root, "shots", "a.png"), when=SAVE_TIME + 600)
        self.fails("stale: 2 files changed", state)
        self.passes(state, "--ignore", "data", "--ignore", "*.png")
        self.passes(state, "--ignore", "data/big.csv", "--ignore", "shots/")

    def test_newer_than_flag(self):
        root, state = self.project()
        write(os.path.join(root, "src", "app.py"), when=SAVE_TIME + 600)
        self.fails("stale: 1 file changed", state)
        self.assertIn("newer than 1 file)", self.passes(state, "--newer-than", os.path.join(root, "docs")))
        write(os.path.join(root, "docs", "plan.md"), when=SAVE_TIME + 600)
        self.fails("newest docs/plan.md", state, "--newer-than", os.path.join(root, "docs"))

    def test_settings_file(self):
        root, _ = self.project(name="docs/STATE.md")
        write(os.path.join(root, "data", "big.csv"), when=SAVE_TIME + 600)
        write(os.path.join(root, ".handoff.json"), json.dumps({"state": "docs/STATE.md", "ignore": ["data"]}).encode())
        self.assertIn("docs/STATE.md: ", self.passes("--root", root))
        write(os.path.join(root, ".handoff.json"), json.dumps({"state": "docs/STATE.md", "max_lines": 5}).encode())
        self.fails("the cap is 5", "--root", root)


class SkillText(unittest.TestCase):
    def test_the_stranger_test_is_at_the_top_and_does_not_replace_the_script(self):
        with open(os.path.join(ROOT, "skills", "handoff", "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        self.assertLessEqual(len(skill.split()), 1150)
        top = skill.split("## When")[0]
        rule = next(line for line in top.splitlines() if "the stranger test" in line)
        self.assertIn('"Could a stranger start step 1 from this file alone?"', rule)
        self.assertIn("never instead of it", rule)
        check = skill[skill.index("## 2. Check"):skill.index("## 3. Resume")]
        self.assertLess(check.index("Run `CHECK`"), check.index("stranger test"))


class PlantedFaults(Case):
    def test_missing_section(self):
        text = GOOD.replace("## Not verified\n- Windows.\n", "")
        self.fails_once("missing section: ## Not verified", self.project(text)[1])

    def test_every_section_is_required(self):
        for name in hc.SECTIONS:
            text = GOOD.replace("## %s\n" % name, "## Other %s\n" % name)
            self.fails("missing section: ## %s" % name, self.project(text)[1])

    def test_empty_section(self):
        text = GOOD.replace("- Plan: `docs/plan.md`.\n", "<!-- to fill in -->\n")
        self.fails_once('the section "Method" is empty', self.project(text)[1])

    def test_section_twice(self):
        self.fails_once('the section "Blocked" appears twice', self.project(GOOD + "\n## Blocked\nNone.\n")[1])

    def test_only_none_where_proof_is_due(self):
        text = GOOD.replace("- The app: `src/app.py`, test output in `proof/tests.txt`.", "None.")
        self.fails_once('the section "Done" says only "None."', self.project(text)[1])
        text = GOOD.replace("- Windows.", "- N/A")
        self.fails_once('the section "Not verified" says only', self.project(text)[1])

    def test_placeholder(self):
        self.fails_once('the section "Blocked" holds only a placeholder', self.project(GOOD.replace("None.", "TODO"))[1])

    def test_done_item_without_proof(self):
        text = GOOD.replace("- The app:", "- Looked at the layout and it is fine.\n- The app:")
        self.fails_once("line 12: this Done item names no proof", self.project(text)[1])

    def test_not_done_must_be_numbered(self):
        text = GOOD.replace("1. Write", "- Write").replace("2. Ship", "- Ship")
        self.fails_once('"Not done" is not a numbered list', self.project(text)[1])
        self.fails_once("a bullet among the numbered steps", self.project(GOOD.replace("2. Ship", "- Ship"))[1])
        self.fails_once('"Not done" is numbered 1, 3', self.project(GOOD.replace("2. Ship", "3. Ship"))[1])

    def test_dead_path(self):
        text = GOOD.replace("`docs/plan.md`", "`docs/gone.md`")
        out = self.fails_once("line 9 names a path that is not on disk: docs/gone.md", self.project(text)[1])
        self.assertIn("not made yet", out)

    def test_dead_folder_and_dead_bare_name(self):
        text = GOOD.replace("- Windows.", "- Windows. See `notes/` and `NOTES.md`.")
        out = self.fails("not on disk: notes/", self.project(text)[1])
        self.assertIn("not on disk: NOTES.md", out)

    def test_stale_file(self):
        root, state = self.project()
        write(os.path.join(root, "src", "app.py"), when=SAVE_TIME + 600)
        out = self.fails_once("stale: 1 file changed after STATUS.md was written", state)
        self.assertIn("newest src/app.py (10 minutes later)", out)

    def test_too_long(self):
        text = GOOD + "".join("- more\n" for _ in range(59))
        self.fails_once("too long to read first: 81 lines, the cap is 80", self.project(text)[1])
        self.fails_once("22 lines, the cap is 20", self.project()[1], "--max-lines", "20")
        self.passes(self.project(text)[1], "--max-lines", "81")

    def test_too_many_words(self):
        text = GOOD.replace("- Windows.", "- Windows. " + "word " * 1200)
        self.fails_once("words, the cap is 1200", self.project(text)[1])

    def test_no_date(self):
        self.fails_once("no save date", self.project(GOOD.replace("Saved: 2026-12-23.", "Saved today."))[1])

    def test_date_that_is_not_a_day(self):
        text = GOOD.replace("Saved: 2026-12-23.", "Saved: 2026-13-45.")
        self.fails_once('"2026-13-45" is not a real day', self.project(text)[1])

    def test_date_later_than_the_file(self):
        text = GOOD.replace("Saved: 2026-12-23.", "Saved: 2027-12-23.")
        self.fails_once("later than the file's own last change", self.project(text)[1])

    def test_decisions_without_a_date(self):
        self.fails_once('"Decided" carries no date', self.project(GOOD.replace("2026-12-22: ", ""))[1])

    def test_number_too_long_to_be_a_step_does_not_crash(self):
        text = GOOD.replace("2. Ship it.", "9" * 5000 + ". Ship it.")
        self.fails('"Not done" is numbered 1', self.project(GOOD.replace("2. Ship it.", "7. Ship it."))[1])
        code, out, _ = run(self.project(text)[1])
        self.assertIn(code, (0, 1))
        self.assertTrue(out.splitlines()[-1].startswith("HANDOFF "), out)

    def test_fence_never_closed(self):
        self.fails("opens a code fence that never closes", self.project(GOOD.replace("## Method", "```\n## Method"))[1])


class UnreadableFiles(Case):
    def test_empty_file(self):
        self.fails_once("is empty", self.project(raw=b"")[1])

    def test_blank_file(self):
        self.fails_once("is empty", self.project(raw=b" \r\n\t\n")[1])

    def test_missing_file(self):
        root, _ = self.project()
        self.fails_once("no state file at", os.path.join(root, "NOPE.md"))
        self.fails_once("no state file at", os.path.join(root, "no-such-folder", "STATUS.md"))

    def test_bytes_that_are_not_text(self):
        self.fails_once("is not readable text", self.project(raw=GOOD.encode("utf-8") + b"\xc3\x28\xa0\xa1")[1])
        self.fails_once("is not a text file", self.project(raw=GOOD.encode("utf-8") + b"\x00\x01")[1])
        self.fails_once("is not readable text", self.project(raw=b"\xff\xfe\x00")[1])

    def test_folder_in_place_of_a_file(self):
        root, _ = self.project()
        self.fails_once("is a folder", os.path.join(root, "docs"))

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file modes")
    def test_file_that_may_not_be_read(self):
        _, state = self.project()
        os.chmod(state, 0)
        self.addCleanup(os.chmod, state, 0o600)
        self.fails_once("cannot read", state)


class Command(Case):
    def test_help(self):
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        self.assertIn("--newer-than", out)

    def test_wrong_command_is_exit_2(self):
        root, state = self.project()
        for argv in (["--nope"], [state, "--max-lines", "0"], [state, "--max-lines", "many"],
                     [state, "--root", os.path.join(root, "missing")], [state, "--newer-than", os.path.join(root, "missing")]):
            code, out, err = run(*argv)
            self.assertEqual((code, out), (2, ""), argv)
            self.assertTrue(err.strip(), argv)

    def test_bad_settings_file_is_exit_2(self):
        root, state = self.project()
        for body in (b"{", b"[]", b'{"colour": 1}', b'{"max_lines": "80"}', b'{"ignore": "data"}'):
            write(os.path.join(root, ".handoff.json"), body)
            code, _, err = run(state)
            self.assertEqual(code, 2, body)
            self.assertIn(".handoff.json", err)

    def test_console_that_cannot_print_a_character(self):
        text = GOOD.replace("`docs/plan.md`", "`docs/r\u00e9sum\u00e9-\u8a08\u753b.md`")
        _, state = self.project(text)
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="ascii")
        with redirect_stdout(stream):
            code = hc.main([state])
        stream.flush()
        self.assertEqual(code, 1)
        self.assertIn(b"not on disk: docs/r\\xe9sum\\xe9-\\u8a08\\u753b.md", raw.getvalue())

    def test_run_as_a_program(self):
        _, state = self.project()
        done = subprocess.run([sys.executable, "-I", "-B", SCRIPT, state], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith(b"HANDOFF PASS ("))
        done = subprocess.run([sys.executable, "-I", "-B", SCRIPT, state + ".gone"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 1)
        self.assertIn(b"FAIL no state file at", done.stdout)


if __name__ == "__main__":
    unittest.main()
