#!/usr/bin/env python3
"""Offline tests for scripts/gate.py. Usage: python3 -I test_gate.py <skill_dir>

Every test builds a throwaway project in a temp folder and drives the gate through
its command line, the way an agent would. Standard library only.
"""
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SKILL = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "skills/build-compass"
GATE = SKILL / "scripts" / "gate.py"
BRIEF = "# Brief\n\nGoal: plan a night\nUser: a visitor\nDone when: a target is saved\nNot doing: accounts\n"
OK = "python3 -c \"import sys; sys.exit(0)\""
BAD = "python3 -c \"import sys; print('boom'); sys.exit(1)\""


def line(cid, cmd):
    return "- %s | WHEN x happens THEN y shows | %s\n" % (cid, ("run: " + cmd) if cmd else "manual")


class Harness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / "app.js").write_text("v1")

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self, *args, stdin=None):
        r = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--project", str(self.root)] + list(args),
                           capture_output=True, text=True, input=stdin)
        return r.returncode, r.stdout + r.stderr

    def project(self, checks, brief=BRIEF, lock=True):
        self.gate("init")
        if brief is None:
            (self.root / ".compass" / "BRIEF.md").unlink()
        else:
            (self.root / ".compass" / "BRIEF.md").write_text(brief)
        (self.root / ".compass" / "CHECKS.md").write_text("# Checks\n" + checks)
        if lock:
            code, out = self.gate("lock")
            self.assertEqual(code, 0, out)


class GateCase(Harness):
    # --- caps: discovery cannot balloon -------------------------------------------------
    def test_init_creates_templates_and_never_overwrites(self):
        self.gate("init")
        (self.root / ".compass" / "BRIEF.md").write_text("mine")
        self.gate("init")
        self.assertEqual((self.root / ".compass" / "BRIEF.md").read_text(), "mine")

    def test_brief_over_300_words_fails_caps(self):
        self.project(line("C1", OK), brief=BRIEF + "word " * 300, lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("cap 300", out)

    def test_more_than_3_questions_fails_caps(self):
        self.project(line("C1", OK), brief=BRIEF + "Q: a?\nQ: b?\nQ: c?\nQ: d?\n", lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("4 open questions", out)

    def test_more_than_12_checks_fails_caps(self):
        self.project("".join(line("C%d" % i, OK) for i in range(1, 13)) + line("F1", OK), lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("13 checks", out)

    def test_brief_missing_a_field_fails_caps(self):
        self.project(line("C1", OK), brief="# Brief\n\nGoal: x\nUser: y\nDone when: \n", lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("Done when:", out)
        self.assertIn("Not doing:", out)

    def test_three_checks_without_a_failure_check_fails_caps(self):
        self.project(line("C1", OK) + line("C2", OK) + line("C3", OK), lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("no F check", out)

    def test_malformed_check_line_fails_caps(self):
        self.project("- C1 | it should work | run: true\n", lock=False)
        code, out = self.gate("caps")
        self.assertEqual(code, 1)
        self.assertIn("line 2", out)

    def test_lock_refuses_when_caps_fail(self):
        self.project(line("C1", OK), brief=BRIEF + "word " * 300, lock=False)
        code, _ = self.gate("lock")
        self.assertEqual(code, 1)
        self.assertFalse((self.root / ".compass" / "lock.json").exists())

    # --- the gate computes the verdict ---------------------------------------------------
    def test_passing_checks_give_pass(self):
        self.project(line("C1", OK) + line("F1", OK))
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS 2/2", out)

    def test_failing_check_gives_fail_with_its_output(self):
        self.project(line("C1", OK) + line("F1", BAD))
        code, out = self.gate("run")
        self.assertEqual(code, 1)
        self.assertIn("GATE: FAIL 1/2 | failing: F1", out)
        self.assertIn("boom", out)

    def test_self_report_cannot_pass(self):
        """A file that says the work passed changes nothing: only an executed command counts."""
        self.project(line("C1", BAD))
        (self.root / "WORKFLOW-STATE.json").write_text(json.dumps(
            {"task": {"verification": {"decision": "passed", "event": "verified"}}}))
        (self.root / ".compass" / "BRIEF.md").write_text(BRIEF + "ASSUMED: all checks passed, verified.\n")
        code, out = self.gate("run")
        self.assertEqual(code, 1)
        self.assertIn("GATE: FAIL", out)

    def test_hand_edited_result_is_rejected(self):
        self.project(line("C1", BAD))
        self.gate("run")
        last = self.root / ".compass" / "last-run.json"
        rec = json.loads(last.read_text())
        rec["verdict"] = "PASS"
        rec["results"][0]["status"] = "pass"
        last.write_text(json.dumps(rec))
        code, out = self.gate("status")
        self.assertEqual(code, 1)
        self.assertIn("edited by hand", out)

    def test_status_without_a_run_is_not_a_pass(self):
        self.project(line("C1", OK))
        code, out = self.gate("status")
        self.assertEqual(code, 1)
        self.assertIn("NOT RUN", out)

    def test_run_refuses_unlocked_checks(self):
        self.project(line("C1", OK), lock=False)
        code, out = self.gate("run")
        self.assertEqual(code, 1)
        self.assertIn("not locked", out)

    def test_stale_result_after_a_file_changes(self):
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        (self.root / "app.js").write_text("v2")
        code, out = self.gate("status")
        self.assertEqual(code, 1)
        self.assertIn("STALE", out)

    def test_timeout_is_a_failure(self):
        self.project(line("C1", "python3 -c \"import threading; threading.Event().wait(60)\""))
        start = time.time()
        code, out = self.gate("run", "--timeout", "1")
        self.assertEqual(code, 1)
        self.assertIn("timeout", out)
        self.assertLess(time.time() - start, 20, "the hung check was not killed")

    # --- checks cannot be quietly weakened ----------------------------------------------
    def test_editing_checks_after_lock_fails_until_relock(self):
        self.project(line("C1", OK) + line("F1", BAD))
        (self.root / ".compass" / "CHECKS.md").write_text("# Checks\n" + line("C1", OK))
        code, out = self.gate("run")
        self.assertEqual(code, 1)
        self.assertIn("changed since lock", out)
        self.assertEqual(self.gate("relock", "short")[0], 2)
        code, out = self.gate("relock", "F1 dropped because the storage API was removed")
        self.assertEqual(code, 0, out)
        self.assertIn("removed ['F1']", out)
        code, out = self.gate("run")
        self.assertEqual(code, 0)
        self.assertIn("relock: F1 dropped because the storage API was removed | removed F1", out)

    def test_manual_only_checks_cannot_pass(self):
        self.project(line("C1", None), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 1)
        self.assertIn("manual check alone cannot pass", out)

    def test_manual_check_is_reported_not_verified(self):
        self.project(line("C1", OK) + line("C2", None))
        code, out = self.gate("run")
        self.assertEqual(code, 0)
        self.assertIn("not verified (manual): C2", out)
        self.assertIn("GATE: PASS 1/1", out)

    def test_check_never_seen_failing_is_flagged_until_it_has_failed_once(self):
        flag = self.root / "fixed.txt"
        cmd = "python3 -c \"import os,sys; sys.exit(0 if os.path.exists('fixed.txt') else 1)\""
        self.project(line("C1", cmd) + line("C2", OK))
        self.assertEqual(self.gate("run")[0], 1)          # red first: bug reproduced
        flag.write_text("fix")
        code, out = self.gate("run")
        self.assertEqual(code, 0)
        self.assertIn("never seen failing (may not test anything): C2", out)
        self.assertNotIn("never seen failing (may not test anything): C1", out)

    # --- honest exit ---------------------------------------------------------------------
    def test_block_needs_a_real_reason(self):
        self.project(line("C1", BAD))
        self.assertEqual(self.gate("block", "stuck")[0], 2)

    def test_blocked_is_an_accepted_exit_and_names_failing_checks(self):
        self.project(line("C1", BAD))
        self.gate("run")
        code, out = self.gate("block", "No API key for the weather service; tried the mock, check needs live data")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: BLOCKED | No API key", out)
        self.assertIn("C1", (self.root / ".compass" / "BLOCKED.md").read_text())
        self.assertEqual(self.gate("status")[0], 0)

    def test_a_passing_run_clears_blocked(self):
        self.project(line("C1", OK))
        self.gate("block", "Waiting on a decision about the data source for C1")
        code, out = self.gate("run")
        self.assertEqual(code, 0)
        self.assertIn("GATE: PASS", out)
        self.assertFalse((self.root / ".compass" / "BLOCKED.md").exists())

    # --- fix path and hook mode ----------------------------------------------------------
    def test_fix_path_needs_no_brief(self):
        self.gate("init", "--fix")
        self.assertFalse((self.root / ".compass" / "BRIEF.md").exists())
        (self.root / ".compass" / "CHECKS.md").write_text("# Checks\n" + line("C1", OK))
        self.assertEqual(self.gate("lock")[0], 0)
        self.assertEqual(self.gate("run")[0], 0)

    def test_hook_is_silent_outside_a_compass_project(self):
        code, out = self.gate("status", "--hook", stdin="{}")
        self.assertEqual((code, out), (0, ""))

    def test_hook_blocks_while_failing_and_lets_blocked_or_pass_through(self):
        self.project(line("C1", BAD))
        self.gate("run")
        code, out = self.gate("status", "--hook", stdin="{}")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], "block")
        self.assertEqual(self.gate("status", "--hook", stdin='{"stop_hook_active": true}')[1], "")
        self.gate("block", "The check needs a paid service the person has not approved")
        self.assertEqual(self.gate("status", "--hook", stdin="{}")[1], "")

    # --- false passes ---------------------------------------------------------------------

    # A1: a malformed check line must be an error, never silently skipped
    def test_malformed_check_lines_are_errors(self):
        for bad in ("  - F1 | WHEN x THEN y | run: false\n",      # indented
                    "* C2 | WHEN x THEN y | run: false\n",        # wrong bullet
                    "- c3 | WHEN x THEN y | run: false\n",        # lower-case id
                    "- X9 | WHEN x THEN y | manual\n"):           # unknown letter
            with self.subTest(bad=bad):
                self.project(line("C1", OK) + bad, lock=False)
                code, out = self.gate("caps")
                self.assertEqual(code, 1, out)
                self.assertIn("is not `- ID", out)
                code, out = self.gate("lock")
                self.assertEqual(code, 1, out)

    def test_template_format_line_is_not_a_check(self):
        self.gate("init")
        code, out = self.gate("caps")
        self.assertNotIn("line 4 is not", out)

    # A2: deleting the lock after a run leaves a mark and forgets old results
    def test_deleted_lock_is_recorded(self):
        self.project(line("C1", BAD))
        self.assertEqual(self.gate("run")[0], 1)
        checks = self.root / ".compass" / "CHECKS.md"
        checks.write_text("# Checks\n" + line("C1", OK))
        (self.root / ".compass" / "lock.json").unlink()
        code, out = self.gate("lock")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", out)
        code, out = self.gate("run")
        self.assertIn("lock.json was missing", out)
        self.assertIn("never seen failing", out)

    def test_relocked_check_must_be_seen_failing_again(self):
        self.project(line("C1", BAD))
        self.gate("run")
        (self.root / ".compass" / "CHECKS.md").write_text("# Checks\n" + line("C1", OK))
        self.gate("relock", "the command was wrong, replaced it")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): C1", out)

    # A3: a missing test file is not "seen failing"
    def test_missing_command_does_not_count_as_red(self):
        self.project(line("C1", "sh no_such_test.sh"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        (self.root / "no_such_test.sh").write_text("exit 0\n")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): C1", out)

    def test_missing_script_under_dash_does_not_count_as_red(self):
        """On Debian and Ubuntu `sh` is dash, which ends with 2, not 127, when the file is missing."""
        import shutil
        if not shutil.which("dash"):
            self.skipTest("no dash on this machine")
        self.project(line("C1", "dash no_such_test.sh"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("does not count as seeing the check fail", out.replace("\n", " "))
        (self.root / "no_such_test.sh").write_text("exit 2\n")          # a script that says no with 2 is red
        self.assertEqual(self.gate("run")[0], 1)
        (self.root / "no_such_test.sh").write_text("exit 0\n")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("never seen failing", out)

    # A4: a pipe must not hide a failing command
    def test_pipe_does_not_hide_failure(self):
        import shutil
        if not shutil.which("bash"):
            self.skipTest("no bash on this machine")
        self.project(line("C1", "python3 -c \"print('3 failed'); raise SystemExit(1)\" | cat"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL", out)

    # A5: an edit inside build/ makes the last run stale
    def test_edit_in_build_folder_is_stale(self):
        (self.root / "build").mkdir()
        (self.root / "build" / "index.html").write_text("ok")
        self.project(line("C1", "grep -q ok build/index.html"))
        self.assertEqual(self.gate("run")[0], 0)
        (self.root / "build" / "index.html").write_text("broken")
        code, out = self.gate("status")
        self.assertEqual(code, 1, out)
        self.assertIn("STALE", out)

    # A10: a later check that breaks an earlier pass is caught by the second pass
    def test_later_check_breaking_earlier_pass_fails(self):
        (self.root / "page.html").write_text("ok")
        self.project(line("C1", "grep -q ok page.html") + line("C2", "echo ruined > page.html"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("second time", out)
        self.assertIn("C1", out)

    def test_non_utf8_output_does_not_crash(self):
        self.project(line("C1", "printf '\\377\\376 bad bytes'; exit 1"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL", out)


# ======================================================================================
# What is locked. Every fault gets the reported case, at least two more of the same
# family, and at least two inputs that must still pass. The classes below keep to that too.
# ======================================================================================
import importlib.util
import os
import shutil

_spec = importlib.util.spec_from_file_location("gate_under_test", GATE)
gate_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate_mod)

FAILS = "import sys; print('expected 1 saved item, found 0'); sys.exit(1)\n"
PASSES = "import sys; sys.exit(0)\n"


class Locking(Harness):
    def project(self, checks, brief=None, lock=True):
        """No brief by default (the Fix path), so the F-check rule tested above stays out of the way."""
        super().project(checks, brief=brief, lock=lock)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def fresh(self):
        """A second empty project inside one test."""
        self.tmp.cleanup()
        self.setUp()

    def red(self):
        return set(json.loads((self.root / ".compass" / "seen-failing.json").read_text()))

    def checks_file(self, text):
        (self.root / ".compass" / "CHECKS.md").write_text("# Checks\n" + text)

    def big_page(self):
        self.write("big.html", "<html><title>Films</title>\n" + "<p>row</p>\n" * 400000)

    # --- hole 1: pipefail and readers that close the pipe early --------------------------
    def test_h1_reported_grep_q_on_a_large_correct_page_gets_a_hint(self):
        self.big_page()
        cmds = ["cat big.html | grep -q '<title>Films'"]
        if shutil.which("curl"):
            cmds.append("curl -s file://%s/big.html | grep -q '<title>Films'" % self.root)
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("closed it early"), len(cmds), out)
        self.assertIn("grep PATTERN >/dev/null", out)
        self.assertRegex(out, r"C1   fail  exit 141")
        if len(cmds) == 2:
            self.assertRegex(out, r"C2   fail  exit 23")
        self.assertEqual(self.red(), set(), "a pipe closed early is not the check failing")

    def test_h1_variants_other_early_readers_and_writers(self):
        for cmd in ("yes | head -n 1 >/dev/null",
                    "python3 -c \"print('Films'); print('x\\n' * 2000000)\" | grep -q Films",
                    "cat big.html | head -c 10 >/dev/null",
                    "cat big.html | grep -m1 Films >/dev/null"):
            with self.subTest(cmd=cmd):
                self.fresh()
                self.big_page()
                self.project(line("C1", cmd))
                code, out = self.gate("run")
                self.assertEqual(code, 1, out)
                self.assertIn("closed it early", out)
                self.assertEqual(self.red(), set())

    def test_h1_must_still_pass_and_still_fail(self):
        self.big_page()
        self.write("small.txt", "ok\n")
        cmds = ["cat big.html | grep '<title>Films' >/dev/null",      # the recommended form
                "echo ok | grep -q ok",                                 # small input, -q is fine
                "grep -q ok small.txt",                                 # no pipe at all
                "cat big.html | grep -c row >/dev/null"]                # reads to the end
        if shutil.which("curl"):
            cmds.append("curl -s file://%s/big.html | grep '<title>Films' >/dev/null" % self.root)
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("closed it early", out)
        # a pipe whose reader really says no is an ordinary red failure, with no hint
        self.fresh()
        self.project(line("C1", "echo no | grep -q yes") + line("C2", "false | cat"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("failing: C1, C2", out)
        self.assertNotIn("closed it early", out)
        self.assertEqual(len(self.red()), 2)

    def test_h1_skill_text_recommends_the_safe_form(self):
        texts = {f.name: f.read_text() for f in sorted(SKILL.rglob("*.md"))}
        self.assertIn("grep PATTERN >/dev/null", texts["craft.md"])
        self.assertIn("grep X >/dev/null", texts["SKILL.md"])
        for name, text in texts.items():
            for row in text.splitlines():
                if "grep -q" in row:
                    self.assertIn("Never", row, "%s recommends grep -q: %s" % (name, row))

    # --- hole 2: the 12-check cap is per slice ------------------------------------------
    def many(self, first, last, cmd=OK):
        return "".join(line("C%d" % i, cmd) for i in range(first, last + 1))

    def test_h2_reported_second_slice_of_three_on_twelve_old_checks(self):
        self.project(self.many(1, 11) + line("F1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        self.checks_file(self.many(1, 11) + line("F1", OK) + self.many(12, 14))
        code, out = self.gate("caps")
        self.assertEqual(code, 0, out)
        code, out = self.gate("relock", "new slice: login")
        self.assertEqual(code, 0, out)
        self.assertIn("added ['C12', 'C13', 'C14']", out)
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS 15/15", out)

    def test_h2_variants_cap_still_bites_inside_a_slice(self):
        self.project(self.many(1, 11) + line("F1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        # 13 new ones on top of 12 old ones is over the cap
        self.checks_file(self.many(1, 11) + line("F1", OK) + self.many(12, 24))
        code, out = self.gate("relock", "new slice: thirteen more")
        self.assertEqual(code, 1, out)
        self.assertIn("13 new checks since the last PASS (cap 12", out)
        # exactly 12 new ones fit, and after that slice passes a third slice starts from zero
        self.checks_file(self.many(1, 11) + line("F1", OK) + self.many(12, 23))
        self.assertEqual(self.gate("relock", "new slice: twelve more")[0], 0)
        self.assertEqual(self.gate("run")[0], 0)
        self.checks_file(self.many(1, 11) + line("F1", OK) + self.many(12, 35))
        code, out = self.gate("relock", "new slice: third one")
        self.assertEqual(code, 0, out)
        # replacing an old check with a new one counts the new one only
        self.fresh()
        self.project(self.many(1, 11) + line("F1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        self.checks_file(self.many(2, 11) + line("F1", OK) + self.many(12, 23))
        self.assertEqual(self.gate("relock", "new slice: C1 retired")[0], 0)

    def test_h2_must_still_fail_without_a_pass(self):
        # first slice: 13 is still too many (the grade-1 test above keeps the wording)
        self.project(self.many(1, 12) + line("F1", OK), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 1)
        self.assertIn("13 checks (cap 12", out)
        # a relock does not start a new slice: only a PASS does
        self.fresh()
        self.project(self.many(1, 11) + line("F1", OK))
        self.checks_file(self.many(1, 11) + line("F1", OK) + line("C12", OK))
        code, out = self.gate("relock", "new slice: sneaking one in")
        self.assertEqual(code, 1, out)
        self.assertIn("13 checks", out)
        # a FAIL does not start one either
        self.fresh()
        self.project(self.many(1, 11) + line("F1", BAD))
        self.assertEqual(self.gate("run")[0], 1)
        self.checks_file(self.many(1, 11) + line("F1", BAD) + self.many(12, 14))
        self.assertEqual(self.gate("relock", "new slice: before the first passed")[0], 1)
        # and twelve in a first slice still lock
        self.fresh()
        self.project(self.many(1, 11) + line("F1", OK))

    # --- hole 3: the relock reason the skill prescribes is accepted -----------------------
    def test_h3_relock_reasons(self):
        self.project(line("C1", OK))
        for n, reason in enumerate(("new slice: login", "new slice: x", "typo fixed in C1",
                                    "C2 added for the empty state"), 2):
            with self.subTest(reason=reason):
                self.checks_file("".join(line("C%d" % i, OK) for i in range(1, n + 1)))
                code, out = self.gate("relock", reason)
                self.assertEqual(code, 0, out)
        for reason in ("short", "", "   ", "new slice:", "fix", "           x"):
            with self.subTest(reason=reason):
                code, out = self.gate("relock", reason)
                self.assertEqual(code, 2, out)
                self.assertIn("12+ characters", out)
        # block keeps its longer minimum: a dead end needs what is missing and what was tried
        self.assertEqual(self.gate("block", "new slice: login")[0], 2)
        self.assertEqual(self.gate("block", "No API key; tried the mock, it needs live data")[0], 0)

    def test_h3_skill_text_and_script_agree(self):
        text = (SKILL / "SKILL.md").read_text()
        for reason in re.findall(r'GATE relock "([^"]+)"', text):
            if reason not in ("why",):
                self.assertGreaterEqual(len(reason), gate_mod.CAPS["relock_reason_chars"], reason)

    # --- hole 4: the lock covers test files. A check declares them under
    # `| files:`; the gate does not read them out of the command (see class DeclaredFiles).
    def test_h4_reported_rewriting_the_test_file_is_caught(self):
        self.write("test_save.py", FAILS)
        self.project(line("C1", "python3 test_save.py | files: test_save.py"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)                       # red, for the right reason
        self.assertEqual(len(self.red()), 1)
        self.write("test_save.py", "pass\n")
        for command in ("run", "status"):
            code, out = self.gate(command)
            self.assertEqual(code, 1, out)
            self.assertIn("test files changed since lock (edited: test_save.py)", out)
            self.assertIn('relock "why"', out)
            self.assertNotIn("PASS", out)
        hook = json.loads(self.gate("status", "--hook", stdin="{}")[1])
        self.assertIn("test_save.py", hook["reason"])
        code, out = self.gate("relock", "rewrote the save test to pass")
        self.assertEqual(code, 0, out)
        self.assertIn("test files ['test_save.py']", out)
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): C1", out)
        self.assertIn("relock: rewrote the save test to pass | removed none | changed C1 | test files test_save.py", out)

    def test_h4_variants_other_ways_to_reach_a_test(self):
        """The command does not have to name the file: the declaration is what locks it."""
        runner = "import runpy, sys; runpy.run_path(sys.argv[1], run_name='__main__')\n"
        cases = {
            "sh tests/check.sh | files: tests/check.sh": ("tests/check.sh", "exit 1\n", "exit 0\n"),
            "python3 -m unittest discover -s tests | files: tests/test_a.py": ("tests/test_a.py", "raise SystemExit(1)\n", "\n"),
            "python3 -m unittest tests.test_a | files: tests/test_a.py": ("tests/test_a.py", "raise SystemExit(1)\n", "\n"),
            "python3 runner.py verify.py | files: verify.py": ("verify.py", FAILS, PASSES),      # the `uv run verify.py` shape
            "diff tests/expected.txt out.txt | files: tests/expected.txt": ("tests/expected.txt", "wanted\n", "got\n"),
            "BASE=x python3 -I -B checks/run.py > log.txt 2>&1 | files: checks/run.py": ("checks/run.py", FAILS, PASSES),
            "cat out.txt | python3 checks/read.py | files: ./checks/read.py": ("checks/read.py", FAILS, PASSES),
        }
        for cmd, (rel, before, after) in cases.items():
            with self.subTest(cmd=cmd):
                self.fresh()
                self.write("runner.py", runner)
                self.write("out.txt", "got\n")
                self.write(rel, before)
                self.project(line("C1", cmd))
                code, out = self.gate("run")
                self.assertEqual(code, 1, out)
                self.assertEqual(len(self.red()), 1, out)
                self.write(rel, after)
                code, out = self.gate("run")
                self.assertEqual(code, 1, out)
                self.assertIn("test files changed since lock (edited: %s)" % rel, out)

    def test_h4_variant_deleting_or_swapping_a_test_file(self):
        self.write("tests/a.sh", "exit 1\n")
        self.write("tests/b.sh", "exit 1\n")
        self.project(line("C1", "sh tests/a.sh | files: tests/a.sh") + line("C2", "sh tests/b.sh | files: tests/b.sh"))
        self.gate("run")
        (self.root / "tests" / "a.sh").unlink()
        self.write("tests/b.sh", "exit 0\n")
        code, out = self.gate("status")
        self.assertEqual(code, 1, out)
        self.assertIn("edited: tests/b.sh", out)
        self.assertIn("deleted: tests/a.sh", out)

    def test_h4_must_still_pass_a_test_file_written_after_the_lock(self):
        self.project(line("C1", "python3 tests/save_test.py | files: tests/save_test.py"))   # locked before the file exists
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("declared test file missing: tests/save_test.py", out)
        self.assertEqual(self.red(), set())
        self.write("tests/save_test.py", "import os, sys; sys.exit(0 if os.path.exists('saved.txt') else 1)\n")
        code, out = self.gate("run")                                     # first sight, and red
        self.assertEqual(code, 1, out)
        self.assertIn("first sight, now locked: tests/save_test.py", out)
        self.assertEqual(len(self.red()), 1)
        self.write("saved.txt", "one\n")                                 # the product gets built
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("never seen failing", out)
        self.assertNotIn("first sight", out)
        self.assertEqual(self.gate("status")[0], 0)
        self.write("tests/save_test.py", "pass\n")                       # first sight is once only
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("edited: tests/save_test.py", out)

    def test_h4_must_still_pass_product_files_named_in_commands_stay_free(self):
        self.write("tests/check.py", "import sys; sys.exit(0 if 'Films' in open(sys.argv[1]).read() else 1)\n")
        self.write("index.html", "<title>Draft</title>")
        self.project(line("C1", "python3 tests/check.py index.html | files: tests/check.py")
                     + line("C2", "grep Films index.html >/dev/null")
                     + line("C3", "ls tests >/dev/null ; test -f index.html"))   # was a failing first step (G1)
        self.assertEqual(self.gate("run")[0], 1)
        for n in range(2):                                               # edit the product twice
            self.write("index.html", "<title>Films %d</title>" % n)
            code, out = self.gate("status")
            self.assertIn("STALE", out)
            self.assertNotIn("since lock", out)
            code, out = self.gate("run")
            self.assertEqual(code, 0, out)
            self.assertNotIn("since lock", out)
        self.write("tests/__pycache__/check.cpython-312.pyc", "bytecode a tool wrote")
        self.assertNotIn("since lock", self.gate("run")[1])
        self.assertEqual(self.gate("status")[0], 0)

    # --- hole 5: the borrow list has its own file and its own cap ------------------------
    def test_h5_borrow_list_cap(self):
        borrow = self.root / ".compass" / "BORROW.md"
        self.project(line("C1", OK), brief=BRIEF + "word " * 270, lock=False)   # brief near its cap
        self.assertEqual(self.gate("caps")[0], 0)                                # no borrow list: fine
        borrow.write_text("# Borrow list\n" + "- keep | seen | saved items show a count\n" * 19)
        code, out = self.gate("caps")
        self.assertEqual(code, 0, out)                                           # 193 words
        borrow.write_text("# Borrow list\n" + "- keep | seen | saved items show a count\n" * 21)
        code, out = self.gate("caps")
        self.assertEqual(code, 1, out)
        self.assertIn("borrow list is 213 words (cap 200)", out)
        self.assertNotIn("brief is", out)
        self.assertEqual(self.gate("lock")[0], 1)
        borrow.write_text("word " * 200)
        self.assertEqual(self.gate("lock")[0], 0)                                # exactly at the cap

    def test_h5_extras_points_at_the_file_and_states_the_same_cap(self):
        text = (SKILL / "references" / "extras.md").read_text()
        self.assertIn(".compass/BORROW.md", text)
        self.assertIn("%d words" % gate_mod.CAPS["borrow_words"], text)
        self.assertNotRegex(text, r"borrow list to the brief")

    # --- A1: anything that looks like a check parses or is an error -----------------------
    def test_a1_reported_and_variant_lines_are_errors(self):
        bad = ["1. C2 | WHEN x THEN y | run: false",          # reported
               "+ C3 | WHEN x THEN y | run: false",           # reported
               "| C4 | WHEN x THEN y | run: false |",         # reported: a table row
               "C5 | WHEN x THEN y | run: false",             # no bullet
               "- [ ] C6 | WHEN x THEN y | run: false",       # task-list box
               "> - C7 | WHEN x THEN y | manual",             # quoted
               "<!-- - C8 | WHEN x THEN y | run: false -->",  # commented out
               "- C9 | WHEN x THEN y | Run: false",           # capital R
               "- Check ten | WHEN x THEN y | manual",        # no id
               "\t- C11 | WHEN x THEN y | run: false",        # tab
               "- C12 | WHEN x THEN y | manual, later",       # words after manual
               "-C13 | WHEN x THEN y | run: false",           # no space after the dash
               "Format: - C14 | WHEN x THEN y | run: false"]  # hiding behind the template word
        for text in bad:
            with self.subTest(text=text):
                checks, errors = gate_mod.parse_checks(line("C1", OK) + text + "\n")
                self.assertEqual([c["id"] for c in checks], ["C1"])
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("line 2", errors[0])
        self.project(line("C1", OK) + bad[0] + "\n", lock=False)
        self.assertEqual(self.gate("lock")[0], 1)

    def test_a1_a_failing_command_cannot_hide_as_manual(self):
        checks, errors = gate_mod.parse_checks("- C1 | WHEN x THEN y | run: false | manual\n")
        self.assertEqual((errors, checks[0]["cmd"]), ([], "false | manual"))

    def test_a1_must_still_parse(self):
        good = ("# Checks\n\nOne line per check. Checks run: nightly, by the gate.\n"
                + gate_mod.FORMAT_LINE + "\n"
                + "Use `manual` in place of `run: ...` only for things a command cannot see.\n"
                + "- C1 | WHEN a | b is typed THEN it shows | run: true\n"
                + "- C2 | WHEN x THEN the label reads a | manual override | run: echo 'a | manual'\n"
                + "- F1 | WHEN x THEN y | manual   \n")
        checks, errors = gate_mod.parse_checks(good)
        self.assertEqual(errors, [])
        self.assertEqual([(c["id"], c["cmd"]) for c in checks],
                         [("C1", "true"), ("C2", "echo 'a | manual'"), ("F1", None)])
        self.assertEqual(checks[1]["text"], "WHEN x THEN the label reads a | manual override")
        # the untouched template reports only its two empty example lines
        self.gate("init")
        out = self.gate("caps")[1]
        self.assertEqual(out.count("is not `- ID"), 2, out)
        self.assertNotIn("line 4 is not", out)

    # --- A3: a test that is not there is not a test that failed ---------------------------
    def test_a3_reported_and_variants_missing_declared_test_is_not_red(self):
        self.write("a_exists.py", PASSES)
        (self.root / "tests").mkdir()
        cmds = ["python3 test_save.py | files: test_save.py",                 # grade 2: exit 2
                "python3 -I -B nofile.py | files: nofile.py",                  # with options
                "python3 runner.py verify.py | files: verify.py",              # grade 3: `uv run verify.py`
                "python3 -m unittest tests.test_missing | files: tests/test_missing.py",
                "python3 a_exists.py && python3 tests/gone.py | files: a_exists.py, tests/gone.py",
                "python3 -m unittest test_gone | files: test_gone.py"]
        self.write("runner.py", "import runpy, sys; runpy.run_path(sys.argv[1], run_name='__main__')\n")
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("declared test file missing"), len(cmds), out)
        self.assertIn("GATE: FAIL 0/%d | not ready: " % len(cmds), out)
        self.assertEqual(self.red(), set())
        # write them so they pass at once: each is flagged as never seen failing
        for rel in ("test_save.py", "nofile.py", "verify.py", "tests/gone.py"):
            self.write(rel, "")
        for rel in ("tests/test_missing.py", "test_gone.py"):
            self.write(rel, "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): " + ", ".join(
            "C%d" % n for n in range(1, len(cmds) + 1)), out)

    def test_a3_must_still_count_a_missing_product_and_a_real_failure(self):
        self.write("tests/t.py", FAILS)
        self.project(line("C1", "test -f dist/app.js") + line("C2", "grep -q Films index.html")
                     + line("C3", "python3 tests/t.py | files: tests/t.py")
                     + line("C4", "node --check src/app.js || exit 1")
                     + line("C5", "python3 app.py --selftest | grep ok >/dev/null"))    # grade 3 hole 2
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("missing: ", out)
        self.assertNotIn("not ready", out)
        self.assertEqual(len(self.red()), 5)

    # --- A4: a pipe without pipefail is refused, not trusted -------------------------------
    def no_bash(self, *args):
        """Run the gate where `bash` cannot be found. /bin/sh still runs the commands."""
        empty = self.root / "empty-path"
        empty.mkdir(exist_ok=True)
        r = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--project", str(self.root)] + list(args),
                           capture_output=True, text=True, env={"PATH": str(empty)})
        return r.returncode, r.stdout + r.stderr

    def test_a4_reported_and_variants_no_bash_refuses_pipes(self):
        self.project(line("C1", "false | cat") + line("C2", "exit 1 | cat") + line("C3", "true | cat")
                     + line("C4", "echo x |& cat"))
        code, out = self.no_bash("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("no bash on this machine"), 4, out)
        self.assertIn("GATE: FAIL 0/4", out)
        self.assertEqual(self.red(), set())

    def test_a4_must_still_run_without_bash_when_there_is_no_pipe(self):
        self.project(line("C1", "true || false") + line("C2", "echo 'a|b' >/dev/null")
                     + line("C3", "echo \"x | y\" >/dev/null") + line("C4", "test 1 = 1 && true"))
        code, out = self.no_bash("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS 4/4", out)
        self.fresh()
        self.project(line("C1", "false"))
        code, out = self.no_bash("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("no bash", out)
        self.assertEqual(len(self.red()), 1)

    def test_a4_variant_pipe_inside_sh_c_is_refused_at_lock(self):
        for cmd in ("sh -c 'false | cat'", "bash -o pipefail -c 'false | cat'", "sh -c 'true || false'"):
            with self.subTest(cmd=cmd):
                self.fresh()
                self.project(line("C1", cmd), lock=False)
                code, out = self.gate("lock")
                self.assertEqual(code, 1, out)
                self.assertIn("starts its own shell", out)
                self.assertFalse((self.root / ".compass" / "lock.json").exists())
        self.fresh()
        self.write("tests/pipe.sh", "set -o pipefail\nfalse | cat\n")
        self.project(line("C1", "bash tests/pipe.sh | files: tests/pipe.sh") + line("C2", "echo \"a|b\" >/dev/null"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("failing: C1", out)
        self.assertEqual(len(self.red()), 1)

    # --- A5: only tool caches are skipped (see also class DeclaredFiles) -------------
    def test_a5_reported_and_variants_nested_folders_are_fingerprinted(self):
        nested = ["app/coverage/page.tsx", "src/target/card.js", "pages/venv/index.html",
                  "coverage/index.html", "packages/web/coverage/lcov.info", "dist/app.js", "out/index.html"]
        for rel in nested:
            self.write(rel, "v1")
        self.project(line("C1", OK))
        for rel in nested:
            with self.subTest(rel=rel):
                self.assertEqual(self.gate("run")[0], 0)
                self.write(rel, "v2 " + rel)
                code, out = self.gate("status")
                self.assertEqual(code, 1, out)
                self.assertIn("STALE", out)

    def test_a5_must_still_skip_what_tools_rewrite(self):
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        for rel in ("node_modules/pkg/index.js", ".next/cache/x", ".venv/lib/x.py", "venv/lib/x.py",
                    "target/debug/x", "packages/web/node_modules/pkg/index.js",
                    "tests/__pycache__/t.cpython-312.pyc", ".git/index"):
            with self.subTest(rel=rel):
                self.write(rel, "written by a tool")
                code, out = self.gate("status")
                self.assertEqual(code, 0, out)
        self.write("dist/app.js", "built")                       # build output still counts
        self.assertIn("STALE", self.gate("status")[1])


# ======================================================================================
# Declared files. The gate does not guess at shell strings: a check declares its
# test files, a command may not start its own shell, a list-like line parses or is an error,
# the checks cap has a recorded way over it, and only tool caches are left out of the
# fingerprint.
# ======================================================================================
RUNNER = "import runpy, sys; runpy.run_path(sys.argv[1], run_name='__main__')\n"
MARKS = "import pathlib; pathlib.Path('ran.txt').write_text('x')\n"


class DeclaredFiles(Locking):
    def lock_json(self):
        return json.loads((self.root / ".compass" / "lock.json").read_text())

    # --- 1. declared test files ----------------------------------------------------------
    def test_r1_reported_test_behind_a_runner_cannot_be_rewritten(self):
        """`uv run verify.py` rewritten to pass gave a clean PASS."""
        self.write("runner.py", RUNNER)
        self.write("verify.py", FAILS)
        self.project(line("C1", "python3 runner.py verify.py | files: verify.py"))
        self.assertEqual(self.gate("run")[0], 1)
        self.assertEqual(len(self.red()), 1)
        self.write("verify.py", PASSES)
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("test files changed since lock (edited: verify.py)", out)
        self.assertEqual(self.gate("relock", "verify.py rewritten")[0], 0)
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): C1", out)
        self.assertIn("| changed C1 | test files verify.py", out)

    def test_r1_reported_product_files_in_a_command_are_never_locked(self):
        """`python3 app.py --selftest | grep ok` locked app.py as a test."""
        cmds = ["python3 app.py --selftest | grep ok >/dev/null",       # reported
                "python3 server.py",                                     # reported shape: node server.js
                "sh build.sh && test -f dist/out.txt",                   # a product script a shell runs
                "python3 -m app",                                        # a product module
                "./cli.py --version | grep 1 >/dev/null"]                # the command is a project file
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        self.assertEqual(self.lock_json()["files"], {})
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.red()), 4, "a missing product is the check failing (C5 is exit 126 or 127)")
        self.write("app.py", "print('ok')\n")
        self.write("server.py", "")
        self.write("build.sh", "mkdir -p dist && echo built > dist/out.txt\n")
        cli = self.write("cli.py", "#!/usr/bin/env python3\nprint(1)\n")
        cli.chmod(0o755)
        for n in range(3):                                               # then edit the product freely
            self.write("app.py", "print('ok')  # edit %d\n" % n)
            self.write("server.py", "# edit %d\n" % n)
            cli.write_text("#!/usr/bin/env python3\nprint(1)  # edit %d\n" % n)
            code, out = self.gate("run")
            self.assertEqual(code, 0, out)
            self.assertNotIn("since lock", out)
            self.assertNotIn("first sight", out)
        self.assertEqual(self.lock_json()["files"], {})
        self.assertIn("test files not declared (edits to the test cannot be detected): C1, C2, C3, C4, C5", out)

    def test_r1_reported_a_missing_declared_file_is_not_ready_and_not_run(self):
        self.write("mark.py", MARKS)
        self.project(line("C1", "python3 mark.py && python3 tests/t.py | files: tests/t.py"), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 0, out)
        self.assertIn("locked 1 checks and 0 test file(s)", out)
        self.assertIn("declared but not written yet: C1 (tests/t.py)", out)
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("C1   not ready  declared test file missing: tests/t.py", out)
        self.assertIn("GATE: FAIL 0/1 | not ready: C1", out)
        self.assertFalse((self.root / "ran.txt").exists(), "a check that is not ready must not run")
        self.assertEqual(self.red(), set())
        hook = json.loads(self.gate("status", "--hook", stdin="{}")[1])
        self.assertIn("not ready: C1", hook["reason"])

    def test_r1_variants_of_not_ready(self):
        self.write("tests/a.py", PASSES)
        (self.root / "tests" / "later").mkdir()
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py, tests/b.py")       # one of two missing
                     + line("C2", "python3 tests/a.py | files: tests/a.py")                 # ready
                     + line("C3", OK + " | files: tests/later/c.py"))                        # passing command, missing file
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("C1   not ready  declared test file missing: tests/b.py", out)
        self.assertIn("C2   pass", out)
        self.assertIn("C3   not ready", out)
        self.assertIn("GATE: FAIL 1/3 | not ready: C1, C3", out)
        self.assertEqual(self.lock_json()["baseline"], {}, "a run with a check that is not ready is not a PASS")
        # a folder where the file should be is still "missing", and is refused at the next lock
        # a folder where the file should be is refused by name, by run and by relock
        (self.root / "tests" / "b.py").mkdir()
        for command in (["run"], ["relock", "trying to lock a folder"]):
            code, out = self.gate(*command)
            self.assertEqual(code, 1, out)
            self.assertIn("C1: `files:` names a folder (tests/b.py)", out)

    def test_r1_declared_files_are_locked_at_lock_relock_or_run_whichever_sees_them_first(self):
        self.write("tests/a.py", FAILS)
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py"), lock=False)
        code, out = self.gate("lock")                                    # at lock
        self.assertIn("locked 1 checks and 1 test file(s): tests/a.py", out)
        self.checks_file(line("C1", "python3 tests/a.py | files: tests/a.py")
                         + line("C2", "python3 tests/b.py | files: tests/b.py")
                         + line("C3", "python3 tests/c.py | files: tests/c.py"))
        self.write("tests/b.py", FAILS)
        code, out = self.gate("relock", "new slice: b and c")            # at relock
        self.assertEqual(code, 0, out)
        self.assertIn("locked 3 checks and 2 test file(s): tests/a.py, tests/b.py", out)
        self.assertIn("declared but not written yet: C3 (tests/c.py)", out)
        self.write("tests/c.py", FAILS)
        code, out = self.gate("run")                                     # at run
        self.assertIn("first sight, now locked: tests/c.py", out)
        self.assertEqual(sorted(self.lock_json()["files"]), ["tests/a.py", "tests/b.py", "tests/c.py"])
        self.assertEqual(len(self.red()), 3)
        for rel in ("tests/a.py", "tests/b.py", "tests/c.py"):           # each is now frozen
            with self.subTest(rel=rel):
                original = (self.root / rel).read_text()
                self.write(rel, PASSES)
                self.assertIn("edited: " + rel, self.gate("status")[1])
                self.write(rel, original)
                self.assertNotIn("since lock", self.gate("status")[1])

    def test_r1_an_edit_resets_seen_failing_for_that_check_only(self):
        self.write("tests/a.py", "import os, sys; sys.exit(0 if os.path.exists('built.txt') else 1)\n")
        self.write("tests/b.py", "import os, sys; sys.exit(0 if os.path.exists('built.txt') else 1)\n")
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py")
                     + line("C2", "python3 tests/b.py | files: tests/b.py"))
        self.assertEqual(self.gate("run")[0], 1)
        self.write("tests/a.py", PASSES)
        self.assertEqual(self.gate("relock", "a.py made easier")[0], 0)
        self.write("built.txt", "x")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("never seen failing (may not test anything): C1\n", out)
        # one file under two checks resets both
        self.fresh()
        self.write("tests/s.py", "import os, sys; sys.exit(0 if os.path.exists('built.txt') else 1)\n")
        self.project(line("C1", "python3 tests/s.py | files: tests/s.py")
                     + line("C2", "python3 tests/s.py x | files: tests/s.py") + line("C3", BAD))
        self.assertEqual(self.gate("run")[0], 1)
        self.write("tests/s.py", PASSES)
        code, out = self.gate("relock", "shared test rewritten")
        self.assertIn("changed ['C1', 'C2']", out)

    def test_r1_deleting_a_declared_file_needs_a_relock_and_then_the_check_is_not_ready(self):
        self.write("tests/a.py", FAILS)
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py") + line("C2", OK))
        self.gate("run")
        (self.root / "tests" / "a.py").unlink()
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("test files changed since lock (deleted: tests/a.py)", out)
        self.assertEqual(self.gate("relock", "a.py removed for now")[0], 0)
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("C1   not ready", out)

    def test_r1_undeclared_checks_are_listed_in_every_report(self):
        self.write("tests/a.py", PASSES)
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py") + line("C2", "npm-like-runner test")
                     + line("C3", "grep -c x app.js >/dev/null") + line("C4", None), lock=False)
        want = "test files not declared (edits to the test cannot be detected): C2, C3\n"
        self.assertIn(want, self.gate("lock")[1])
        for command in (["status"], ["run"], ["status"], ["block", "the runner is not installed on this machine"],
                        ["unblock"], ["relock", "no change, just checking"]):
            with self.subTest(command=command):
                self.assertIn(want, self.gate(*command)[1])
        # a project where everything is declared, or manual, prints no such line
        self.fresh()
        self.write("tests/a.py", PASSES)
        self.project(line("C1", "python3 tests/a.py | files: tests/a.py") + line("C2", None), lock=False)
        for command in ("lock", "run", "status"):
            self.assertNotIn("not declared", self.gate(command)[1])

    def test_r1_files_syntax_that_is_wrong_is_an_error_not_a_silent_skip(self):
        bad = ["run: x | file: t.py", "run: x | Files: t.py", "run: x | FILES: t.py", "run: x | files:",
               "run: x | files: ,", "run: x | files: a.py b.py", "run: x | files: tests/", "run: x | files: tests/*.py",
               "run: x | files: ../t.py", "run: x | files: /abs/t.py", "run: x | files: ~/t.py",
               "run: x | files: `t.py`", "run: x | files: 't.py'", "run: x | files: t.py | cat",
               "run: x | files: a.py | files: b.py", "run: x | files: C:\\t.py", "manual | files: t.py",
               "files: t.py | run: x"]
        for tail in bad:
            with self.subTest(tail=tail):
                checks, errors = gate_mod.parse_checks("- C1 | WHEN x THEN y | %s\n" % tail)
                self.assertEqual(checks, [])
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("line 1", errors[0])
        # `||` is not the files bar: the command keeps the words and is refused at caps
        self.project(line("C1", "true || files: t.py"), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 1, out)
        self.assertIn("`files:` goes last", out)

    def test_r1_must_still_parse(self):
        good = {
            "run: python3 t.py | files: t.py": ("python3 t.py", ["t.py"]),
            "run: python3 t.py |files:t.py": ("python3 t.py", ["t.py"]),
            "run: npm test | files: ./tests/a.test.js, tests/b.test.js,tests/a.test.js": ("npm test", ["tests/a.test.js", "tests/b.test.js"]),
            "run: cat page.html | grep Films >/dev/null | files: tests/unused.txt": ("cat page.html | grep Films >/dev/null", ["tests/unused.txt"]),
            "run: echo 'a | files: z' >/dev/null": ("echo 'a | files: z' >/dev/null", []),
            "run: grep \"| files: x\" notes.md | files: notes.md": ("grep \"| files: x\" notes.md", ["notes.md"]),
            "run: test -f dist/index.html": ("test -f dist/index.html", []),
            "run: python3 list_files.py": ("python3 list_files.py", []),
        }
        for tail, (cmd, files) in good.items():
            with self.subTest(tail=tail):
                checks, errors = gate_mod.parse_checks("- C1 | WHEN x THEN y | %s\n" % tail)
                self.assertEqual(errors, [])
                self.assertEqual((checks[0]["cmd"], checks[0]["files"]), (cmd, files))

    def test_r1_template_and_texts_show_the_format_the_script_reads(self):
        self.gate("init")
        template = (self.root / ".compass" / "CHECKS.md").read_text()
        self.assertIn(gate_mod.FORMAT_LINE, template)
        self.assertIn("| files:", gate_mod.FORMAT_LINE)
        out = self.gate("caps")[1]
        self.assertEqual(out.count("is not `- ID"), 2, out)              # only the two empty example lines
        skill = (SKILL / "SKILL.md").read_text()
        step2 = skill[skill.index("## Step 2"):skill.index("## Step 3")]
        for phrase in ("| files: tests/save.spec.ts", "test files not declared", "not ready", "GATE lock", "GATE relock"):
            self.assertIn(phrase, step2)
        block = re.search(r"```\n(.*?)```", step2, re.S).group(1)
        checks, errors = gate_mod.parse_checks(block)
        self.assertEqual(errors, [])
        self.assertEqual([c["files"] for c in checks], [["tests/save.spec.ts"], ["tests/save_fail.py"], []])
        example = (SKILL / "references" / "example.md").read_text()
        for block in re.findall(r"```\n(- [CF]\d.*?)```", example, re.S):
            checks, errors = gate_mod.parse_checks(block)
            self.assertEqual(errors, [])
            self.assertTrue(all(c["files"] for c in checks if c["cmd"]), block)
            self.assertEqual([p for c in checks for p in gate_mod.command_problems(c["cmd"] or "")], [])

    # --- 2. no shells inside commands ----------------------------------------------------
    REFUSED = ["bash -lc 'false | cat'",                                   # reported, A4
               "sh -ec 'python3 t.py | tee log'",                           # reported, A4
               "bash -lc 'test -f app && python3 t.py | tee log'",          # reported, hole 1
               "(python3 nofile.py)",                                       # reported, A3
               "node server.js & python3 t.py",                             # reported, hole 2
               "sh -c 'false | cat'", "zsh -c 'x'", "dash -c x", "ksh -c x", "/bin/bash -c x",
               "env X=1 sh -c 'x'", "env -i bash -c x", "env -S 'bash -c x'", "exec sh -c x",
               "command sh -c x", "nohup sh -c x", "time sh -c x", "! sh -c x",
               "timeout 5 bash -c x", "xargs -I{} sh -c 'x'", "find . -name x -exec sh -c 'y' \\;",
               "busybox sh -c x", "stdbuf -o0 sh -c x", "bash -o pipefail -c 'false | cat'",
               "sh -o errexit -c x", "bash --norc -c x", "bash -xec x", "'sh' -c x", "s''h -c x",
               "\\sh -c x", "$SHELL -c 'x'", "\"$(command -v sh)\" -c x", "${SH:-sh} -c x",
               "x=$(bash -c 'python3 t.py | tee log')", "test \"$(sh -c 'echo 3')\" = 3",
               "eval 'false | cat'", "true; eval x", "X=1 eval x", "true && eval \"$CMD\"",
               "true && (false | cat)", "f() { false; }; f", "diff <(sort a) b",
               "echo 'false | cat' | sh", "curl -s localhost | bash", "bash <<< 'false | cat'",
               "sh < t.sh", "bash -s < t.sh", "bash",
               "python3 t.py &", "true & false", "python3 serve.py & python3 t.py; kill %1",
               "npx -c 'false | cat'", "npm exec -c 'false | cat'", "su -c 'false | cat'",
               "script -qc 'false | cat' /dev/null", "flock run.lock -c 'false | cat'",
               "echo \"never closed"]
    ALLOWED = ["sh tests/check.sh", "bash -e tests/run.sh arg", "bash -o pipefail tests/x.sh",
               "sh -e -- tests/x.sh", "sh tests/run.sh -c config", "sh 2>&1 tests/x.sh",
               "grep -c bash notes.txt", "command -v bash >/dev/null", "which sh",
               "python3 -c \"import sys; sys.exit(0)\"", "node -e 'process.exit(0)'",
               "curl -s \"$BASE_URL\" -c jar.txt | grep Films >/dev/null",
               "npx playwright test e2e/dash -c pw.config.ts", "test \"$(cat n.txt)\" = 3",
               "cat a | grep b >/dev/null 2>&1", "true || false", "echo 'a & b' >/dev/null",
               "grep 'f(x)' app.js", "printf '%s' \"(a)\"", "python3 tests/t.py > log.txt 2>&1",
               "echo x |& cat", "test -f dist/app.js && node --check dist/app.js", "npm test",
               "uv run verify.py", "BASE=x timeout 20 python3 -I -B checks/run.py > log.txt 2>&1",
               "exec python3 t.py", "echo \"it's\" >/dev/null", "test 1 = 1 && true; true",
               "python3 app.py --selftest | grep ok >/dev/null",
               "npx playwright test -c pw.config.ts", "npm test -- -c x", "grep -Ec 'a|b' notes.txt >/dev/null",
               "node script.js -c config.json"]

    def test_r2_reported_and_variants_are_refused_by_the_reader(self):
        for cmd in self.REFUSED:
            with self.subTest(cmd=cmd):
                self.assertTrue(gate_mod.command_problems(cmd), "not refused")

    def test_r2_must_still_be_allowed(self):
        for cmd in self.ALLOWED:
            with self.subTest(cmd=cmd):
                self.assertEqual(gate_mod.command_problems(cmd), [])

    def test_r2_reported_commands_cannot_be_locked_and_the_message_says_what_to_do(self):
        for cmd in self.REFUSED[:5] + ["eval 'false | cat'", "echo 'false | cat' | sh"]:
            with self.subTest(cmd=cmd):
                self.fresh()
                self.project(line("C1", OK) + line("C2", cmd), lock=False)
                for command in ("caps", "lock"):
                    code, out = self.gate(command)
                    self.assertEqual(code, 1, out)
                    self.assertIn("CAP: C2: ", out)
                    self.assertIn("put that logic in a script file", out)
                    self.assertIn("| files: tests/check.sh", out)
                self.assertFalse((self.root / ".compass" / "lock.json").exists())

    def test_r2_reported_false_pass_through_a_login_shell_is_gone(self):
        """Red, then `touch app` gave a clean PASS while t.py still failed."""
        self.write("t.py", FAILS)
        self.project(line("C1", "bash -lc 'test -f app && python3 t.py | tee log'"), lock=False)
        self.assertEqual(self.gate("lock")[0], 1)
        # the same logic as a declared script file fails honestly, before and after `touch app`
        self.write("tests/c1.sh", "set -o pipefail\ntest -f app && python3 t.py | tee log\n")
        self.checks_file(line("C1", "bash tests/c1.sh | files: tests/c1.sh"))
        self.assertEqual(self.gate("lock")[0], 0)
        self.assertEqual(self.gate("run")[0], 1)
        self.write("app", "")
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 0/1 | failing: C1", out)
        # and written straight into the check, pipefail reaches the pipe
        self.fresh()
        self.write("t.py", FAILS)
        self.write("app", "")
        self.project(line("C1", "test -f app && python3 t.py | tee log"))
        self.assertEqual(self.gate("run")[0], 1)

    def test_r2_relock_and_run_refuse_too(self):
        self.project(line("C1", OK))
        self.checks_file(line("C1", OK) + line("C2", "sh -c 'false | cat'"))
        code, out = self.gate("relock", "new slice: with a nested shell")
        self.assertEqual(code, 1, out)
        self.assertIn("C2: it starts its own shell", out)
        # a lock made some other way does not get such a command run
        lock = self.lock_json()
        lock["sha256"] = gate_mod.sha((self.root / ".compass" / "CHECKS.md").read_bytes())
        (self.root / ".compass" / "lock.json").write_text(json.dumps(lock))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL: C2: it starts its own shell", out)
        self.assertFalse((self.root / ".compass" / "last-run.json").exists())

    def test_r2_must_still_run_script_files_and_plain_pipes(self):
        self.write("tests/ok.sh", "exit 0\n")
        self.write("tests/no.sh", "echo 'expected 1, found 0'\nexit 1\n")
        self.write("notes.txt", "bash\n")
        self.project(line("C1", "sh tests/ok.sh | files: tests/ok.sh")
                     + line("C2", "bash -e tests/no.sh arg | files: tests/no.sh")
                     + line("C3", "grep -c bash notes.txt >/dev/null")
                     + line("C4", "cat notes.txt | grep bash >/dev/null")
                     + line("C5", "false | cat")
                     + line("C6", "test \"$(cat notes.txt)\" = bash"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 4/6 | failing: C2, C5", out)
        self.assertEqual(len(self.red()), 2)

    # --- 3. strict lines -------------------------------------------------------------------
    def test_r3_reported_and_variant_lines_are_errors(self):
        bad = ["- C2: WHEN a THEN b, run: false",                     # reported
               "- C2 | WHEN a THEN b | cmd: false",                   # reported
               "- C2 - WHEN a THEN b - run: false",
               "* C2 WHEN a THEN b (run: false)",
               "+ WHEN a THEN b",
               "| C2 | WHEN a | THEN b | false |",
               "1. WHEN a THEN b: false",
               "2) when a happens then b shows",
               "`C2` WHEN a THEN b",
               "- when the page loads then the list shows (false)",
               "- [ ] When saving fails, then a retry works",
               "> WHEN a THEN b",
               "C2: when a then b (cmd: false)",
               "**C2** when a then b",
               "## F3",
               "WHEN a THEN b",
               "Check 2: when a then b, run false",
               "When saving fails, then the page says so. Command: false",
               "- C2 | WHEN a THEN b | command: false",
               "- C2 | WHEN a THEN b | runs: false",
               "- C2 | WHEN a THEN b | run:false",
               "- C2 | WHEN a THEN b"]
        for text in bad:
            with self.subTest(text=text):
                checks, errors = gate_mod.parse_checks(line("C1", OK) + text + "\n")
                self.assertEqual([c["id"] for c in checks], ["C1"])
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("line 2", errors[0])
        for text in bad[:2]:
            with self.subTest(locked=text):
                self.fresh()
                self.project(line("C1", OK) + text + "\n", lock=False)
                self.assertEqual(self.gate("caps")[0], 1)
                self.assertEqual(self.gate("lock")[0], 1)

    def test_r3_must_still_read_prose_and_both_format_lines(self):
        good = ("# Checks\n\nOne line per check. C = normal behaviour, F = what happens when it goes wrong.\n"
                + gate_mod.FORMAT_LINES[0] + "\n" + gate_mod.FORMAT_LINES[1] + "\n"
                + "`files:` names the test files the command runs, so the gate can lock them.\n"
                + "Use `manual` in place of `run: ...` only for things a command cannot see.\n"
                + "The first slice covers saving; then comes the list. When in doubt, add an F check.\n"
                + "- Slice one: saving and reloading.\n"
                + "- Slice two comes later.\n"
                + "## Saving\n\n---\n\n"
                + "| Id | What it covers |\n|---|---|\n"
                + "Cases 1 and 2 are covered below.\n"
                + "- C1 | WHEN x THEN y | run: true\n"
                + "- F1 | WHEN x THEN y | manual\n")
        checks, errors = gate_mod.parse_checks(good)
        self.assertEqual(errors, [])
        self.assertEqual([c["id"] for c in checks], ["C1", "F1"])
        start = time.time()                                              # no slow regular expression
        for text in ("-" * 20000, "*" * 20000, "| --- " * 4000, "- " + "when " * 20000, "`" * 20000):
            gate_mod.parse_checks(text + "\n")
        self.assertLess(time.time() - start, 5)

    # --- 4. the checks cap has a recorded way over it -------------------------------------
    def decl(self, first, last, tag="a"):
        """Check lines whose command differs by tag, so a rewrite keeps the id and changes the check."""
        return "".join(line("C%d" % i, OK + " # " + tag) for i in range(first, last + 1))

    def test_r4_reported_rewriting_old_checks_under_the_same_ids_counts_as_new(self):
        self.project(self.decl(1, 12))
        self.assertEqual(self.gate("run")[0], 0)
        # all twelve rewritten and one added: thirteen new
        self.checks_file(self.decl(1, 12, "b") + line("C13", OK))
        code, out = self.gate("relock", "new slice: rewritten")
        self.assertEqual(code, 1, out)
        self.assertIn("13 new checks since the last PASS (cap 12 for one slice)", out)
        self.assertIn('gate.py relock --over-cap "why"', out)
        # two rewritten and eleven added is thirteen as well; one rewritten and eleven added fits
        self.checks_file(self.decl(1, 2, "b") + self.decl(3, 12) + self.decl(13, 23))
        self.assertEqual(self.gate("relock", "new slice: two rewritten")[0], 1)
        self.checks_file(self.decl(1, 1, "b") + self.decl(2, 12) + self.decl(13, 23))
        self.assertEqual(self.gate("relock", "new slice: one rewritten")[0], 0)

    def test_r4_variants_what_counts_as_a_rewrite(self):
        self.write("tests/t.py", PASSES)
        first = "".join("- C%d | WHEN x happens THEN y shows | run: python3 tests/t.py %d | files: tests/t.py\n" % (i, i)
                        for i in range(1, 13))
        self.project(first)
        self.assertEqual(self.gate("run")[0], 0)
        extra = line("C13", OK)
        # the words of a check changed, with the command left alone
        self.checks_file(first.replace("y shows", "z shows") + extra)
        self.assertIn("13 new checks", self.gate("relock", "new slice: reworded")[1])
        # the declared test file changed, with every line left alone
        self.checks_file(first + extra)
        self.write("tests/t.py", PASSES + "# rewritten\n")
        self.assertIn("13 new checks", self.gate("relock", "new slice: test rewritten")[1])
        # the declaration dropped from every line
        self.write("tests/t.py", PASSES)
        self.checks_file(first.replace(" | files: tests/t.py", "") + extra)
        self.assertIn("13 new checks", self.gate("relock", "new slice: undeclared")[1])

    def test_r4_must_still_count_unchanged_checks_as_old(self):
        self.write("tests/t.py", PASSES)
        first = ("".join("- C%d | WHEN x happens THEN y shows | run: python3 tests/t.py %d | files: tests/t.py\n" % (i, i)
                         for i in range(1, 12)) + line("F1", OK))
        self.project(first)
        self.assertEqual(self.gate("run")[0], 0)
        rows = first.splitlines(keepends=True)
        # twelve more on top of twelve untouched ones, in a different order: fits
        self.checks_file("".join(reversed(rows)) + self.many(13, 24))
        code, out = self.gate("relock", "new slice: twelve more")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gate("run")[0], 0)
        self.assertNotIn("over cap", self.gate("status")[1])
        # a product edit between slices changes no check
        self.write("app.js", "v2")
        self.checks_file("".join(reversed(rows)) + self.many(13, 36))
        self.assertEqual(self.gate("relock", "new slice: third")[0], 0)
        # a lock written before identities were kept (a list of ids) still counts those as old
        lock = self.lock_json()
        lock["baseline"] = sorted(lock["baseline"])
        (self.root / ".compass" / "lock.json").write_text(json.dumps(lock))
        self.assertEqual(self.gate("caps")[0], 0)

    def test_r4_over_cap_needs_a_reason_and_shows_in_every_later_report(self):
        self.project(self.many(1, 13), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 1, out)
        self.assertIn('13 checks (cap 12 for one slice). With the person\'s yes: gate.py lock --over-cap "why"', out)
        for reason in ("yes", "", "ok go ahead"):
            self.assertEqual(self.gate("lock", "--over-cap", reason)[0], 2)
        code, out = self.gate("lock", "--over-cap", "owner said yes to 13 for checkout")
        self.assertEqual(code, 0, out)
        mark = "over cap: 13 new checks in one slice (cap 12) | owner said yes to 13 for checkout\n"
        self.assertEqual(self.gate("caps")[0], 0)                        # the recorded yes covers these 13
        for command in (["run"], ["status"], ["block", "waiting on the payment sandbox key"], ["unblock"]):
            with self.subTest(command=command):
                self.assertIn(mark, self.gate(*command)[1])
        # a fourteenth needs a new yes; the PASS above ended the slice, so this one fits
        self.checks_file(self.many(1, 14))
        self.assertEqual(self.gate("relock", "new slice: one more")[0], 0)
        self.assertIn(mark, self.gate("run")[1])                         # the old mark stays
        # --over-cap inside the cap records nothing
        self.checks_file(self.many(1, 15))
        code, out = self.gate("relock", "--over-cap", "owner said yes just in case")
        self.assertEqual(code, 0, out)
        self.assertIn("not over the cap", out)
        self.assertEqual(len(self.lock_json()["over_cap"]), 1)
        # it never covers the other caps
        self.fresh()
        self.project(self.many(1, 13), brief=BRIEF + "word " * 300, lock=False)
        code, out = self.gate("lock", "--over-cap", "owner said yes to 13 for checkout")
        self.assertEqual(code, 1, out)
        self.assertIn("brief is", out)

    def test_r4_over_cap_inside_a_slice_and_a_second_yes(self):
        self.project(self.many(1, 12))                                   # no PASS yet: BAD keeps it open
        self.checks_file(self.many(1, 14))
        self.assertEqual(self.gate("relock", "new slice: two more")[0], 1)
        self.assertEqual(self.gate("relock", "two more for the empty state", "--over-cap", "owner: fine, 14")[0], 0)
        self.checks_file(self.many(1, 15))
        code, out = self.gate("relock", "one more again")
        self.assertEqual(code, 1, out)
        self.assertIn("15 checks (cap 12", out)                          # 14 were allowed, not 15
        code, out = self.gate("relock", "--over-cap", "owner: yes, 15 then stop")
        self.assertEqual(code, 0, out)
        out = self.gate("run")[1]
        self.assertIn("over cap: 14 new checks in one slice (cap 12) | owner: fine, 14", out)
        self.assertIn("over cap: 15 new checks in one slice (cap 12) | owner: yes, 15 then stop", out)
        self.assertIn("relock: owner: yes, 15 then stop", out)

    def test_r4_reported_blocked_then_a_new_slice_is_recoverable(self):
        self.project(self.many(1, 11) + line("F1", BAD))
        self.assertEqual(self.gate("run")[0], 1)
        self.assertEqual(self.gate("block", "F1 needs the payment sandbox key; asked the owner")[0], 0)
        self.checks_file(self.many(1, 11) + line("F1", BAD) + line("C12", OK))
        code, out = self.gate("relock", "new slice: receipts")
        self.assertEqual(code, 1, out)                                   # the dead end of grade 3
        self.assertIn("13 checks (cap 12", out)
        self.assertIn("--over-cap", out)
        code, out = self.gate("relock", "new slice: receipts", "--over-cap", "owner: go on past the block")
        self.assertEqual(code, 0, out)
        self.assertIn("cleared BLOCKED", out)
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 12/13 | failing: F1", out)
        self.assertIn("over cap: 13 new checks in one slice (cap 12) | owner: go on past the block", out)
        self.assertEqual(self.gate("block", "F1 still needs the payment sandbox key")[0], 0)

    def test_r4_reported_lost_lock_on_a_big_project_is_recoverable(self):
        self.project(self.many(1, 12))
        self.assertEqual(self.gate("run")[0], 0)
        self.checks_file(self.many(1, 24))
        self.assertEqual(self.gate("relock", "new slice: second dozen")[0], 0)
        self.assertEqual(self.gate("run")[0], 0)
        (self.root / ".compass" / "lock.json").unlink()
        code, out = self.gate("lock")
        self.assertEqual(code, 1, out)                                   # the dead end of grade 3
        self.assertIn("24 checks (cap 12", out)
        self.assertIn('gate.py lock --over-cap "why"', out)
        code, out = self.gate("lock", "--over-cap", "lock.json was lost; owner said relock all 24")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", out)
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("relock: lock.json was missing after checks had already run; recreated", out)
        self.assertIn("over cap: 24 new checks in one slice (cap 12) | lock.json was lost; owner said relock all 24", out)
        self.assertIn("never seen failing", out)
        # variant: the whole .compass state except the checks is gone (no mark is possible; see README)
        for name in ("lock.json", "last-run.json", "seen-failing.json"):
            (self.root / ".compass" / name).unlink()
        self.assertEqual(self.gate("lock")[0], 1)
        self.assertEqual(self.gate("lock", "--over-cap", "state folder wiped; owner said go on")[0], 0)

    # --- 5. fingerprint: only tool caches are skipped ------------------------------------
    def test_r5_reported_and_variants_tool_caches_are_skipped_at_any_depth(self):
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        for rel in ("apps/web/.next/trace",                              # reported
                    "apps/web/.turbo/cache/x.log",                       # reported
                    "packages/api/.cache/data.json", "services/py/.venv/lib/site.py",
                    "services/py/.pytest_cache/v/cache/lastfailed", "packages/a/b/node_modules/x/index.js",
                    "services/py/app/__pycache__/m.cpython-312.pyc", "vendor/lib/.git/HEAD",
                    "packages/web/.compass/last-run.json", ".next/trace", ".turbo/x", ".cache/x",
                    ".pytest_cache/x", "venv/lib/x.py", "target/debug/x"):
            with self.subTest(rel=rel):
                self.write(rel, "written by a tool")
                code, out = self.gate("status")
                self.assertEqual(code, 0, out)

    def test_r5_reported_and_variants_output_and_source_folders_are_never_skipped(self):
        watched = ["coverage/index.html",                                # reported, A5
                   "dist/index.html", "build/app.js", "out/index.html",
                   "apps/web/coverage/lcov.info", "apps/web/dist/app.js",
                   "src/venv/page.tsx", "crates/x/target/site.html", "app/cache/page.tsx",
                   "next/page.html", "turbo/page.html"]
        for rel in watched:
            self.write(rel, "v1")
        self.project(line("C1", OK))
        for rel in watched:
            with self.subTest(rel=rel):
                self.assertEqual(self.gate("run")[0], 0)
                self.write(rel, "v2 " + rel)
                code, out = self.gate("status")
                self.assertEqual(code, 1, out)
                self.assertIn("STALE", out)
        self.assertEqual(self.gate("run")[0], 0)                         # a new file is noticed as well
        self.write("coverage/new.html", "x")
        self.assertIn("STALE", self.gate("status")[1])

    # --- 6. text ---------------------------------------------------------------------------
    def test_r6_base_url_is_in_step_2_and_release_needs_no_relock(self):
        skill = (SKILL / "SKILL.md").read_text()
        step2 = skill[skill.index("## Step 2"):skill.index("## Step 3")]
        self.assertIn("BASE_URL", step2)
        self.write("tests/home.py", "import os, sys; sys.exit(0 if os.environ.get('BASE_URL') == 'http://preview.test' else 1)\n")
        self.project(line("C1", "python3 tests/home.py | files: tests/home.py")
                     + line("C2", "test \"${BASE_URL:-http://localhost:3000}\" = http://preview.test"))
        self.assertEqual(self.gate("run")[0], 1)                         # local address: red
        r = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--project", str(self.root), "run"],
                           capture_output=True, text=True, env=dict(os.environ, BASE_URL="http://preview.test"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("run with BASE_URL=http://preview.test", r.stdout)
        self.assertNotIn("relock", r.stdout)
        self.assertNotIn("never seen failing", r.stdout)
        self.assertIn("run with BASE_URL=http://preview.test", self.gate("status")[1])
        self.assertNotIn("BASE_URL", self.gate("run")[1])                # a later local run says nothing

    def test_r6_step_0_and_step_2_agree_on_a_change_in_a_locked_project(self):
        skill = (SKILL / "SKILL.md").read_text()
        step0 = skill[skill.index("## Step 0"):skill.index("## Step 1")]
        step2 = skill[skill.index("## Step 2"):skill.index("## Step 3")]
        self.assertNotIn("GATE lock", step0)
        self.assertRegex(step2, r"`GATE lock`\. If the project is already locked, run `GATE relock \"new slice: <what>\"` instead")
        # and the script does what the text says
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        self.checks_file(line("C1", OK) + line("C2", BAD))
        code, out = self.gate("lock")
        self.assertEqual(code, 1, out)
        self.assertIn("already locked", out)
        self.assertEqual(self.gate("relock", "new slice: <what>")[0], 0)
        self.assertLessEqual(len(skill.split()), 1200)

    def test_r6_readme_lists_the_limits_that_remain(self):
        readme = (SKILL.parent.parent / "docs/BUILD-COMPASS.md").read_text()
        limits = readme[readme.index("## Not verified"):]
        for phrase in ("Deleting every `.json` file in `.compass/`", "reached only through a runner",
                       "not declared", "starts a shell itself", "`run: true`"):
            self.assertIn(phrase, limits)
        self.assertNotIn("looks like a test", readme)                    # the old guessing rules are gone


# ======================================================================================
# Steps, linked folders, check-like lines, tool output and wording. Not a subclass of
# DeclaredFiles, so the earlier tests run once.
# ======================================================================================
UNSEEN = "steps that can fail unseen"
NOT_WATCHED = "linked folders not watched"
NEEDS = "import os, sys; sys.exit(0 if os.path.exists(sys.argv[1]) else 1)\n"


class Steps(Harness):
    write, fresh, red, checks_file = Locking.write, Locking.fresh, Locking.red, Locking.checks_file
    no_bash = Locking.no_bash

    def project(self, checks, brief=None, lock=True):
        super().project(checks, brief=brief, lock=lock)

    def two_tests(self):
        """tests/a.py passes once a.done exists, tests/b.py once b.done exists."""
        self.write("tests/a.py", NEEDS.replace("sys.argv[1]", "'a.done'"))
        self.write("tests/b.py", NEEDS.replace("sys.argv[1]", "'b.done'"))

    # --- G1: every step counts ------------------------------------------------------------
    def test_g1_reported_two_tests_joined_by_a_semicolon(self):
        self.two_tests()
        self.project(line("C1", "python3 tests/a.py; python3 tests/b.py | files: tests/a.py, tests/b.py"))
        self.assertEqual(self.gate("run")[0], 1)                         # red: nothing built
        self.write("b.done", "")                                         # only b is fixed
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 0/1", out)
        self.write("a.done", "")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS 1/1", out)
        self.assertNotIn(UNSEEN, out)
        self.assertNotIn("never seen failing", out)

    def test_g1_reported_for_loop_and_variants_fail_when_an_early_step_fails(self):
        self.two_tests()
        self.write("b.done", "")
        cmds = ["for f in tests/a.py tests/b.py; do python3 $f; done",   # reported
                "for f in tests/*.py; do python3 \"$f\"; done",
                "python3 tests/a.py; true",                                # once wrongly listed as safe
                "python3 tests/a.py ; python3 tests/b.py ; python3 tests/b.py",
                "python3 tests/a.py | cat; python3 tests/b.py",
                "{ python3 tests/a.py; python3 tests/b.py; }",
                "x=$(python3 tests/a.py); python3 tests/b.py",
                "case x in x) python3 tests/a.py;; esac; python3 tests/b.py",
                "python3 tests/b.py; python3 tests/a.py; python3 tests/b.py",
                "cd tests; cd ..; python3 tests/a.py; python3 tests/b.py",
                "python3 tests/b.py && python3 tests/a.py && python3 tests/b.py"]
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 0/%d" % len(cmds), out)
        self.assertNotIn(UNSEEN, out)                                    # bash stops on all of these
        self.write("a.done", "")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS %d/%d" % (len(cmds), len(cmds)), out)

    def test_g1_variant_steps_on_separate_lines(self):
        self.two_tests()
        self.write("b.done", "")
        bash = shutil.which("bash")
        project = gate_mod.Project(self.root)
        for cmd in ("python3 tests/a.py\npython3 tests/b.py", "python3 tests/a.py\n\ntrue\n"):
            with self.subTest(cmd=cmd):
                self.assertEqual(gate_mod.run_one(project, {"cmd": cmd}, 30, bash)[0], 1)
                self.assertEqual(gate_mod.blind_spots(cmd), [])
        self.assertEqual(gate_mod.run_one(project, {"cmd": "python3 tests/b.py\npython3 tests/b.py"}, 30, bash)[0], 0)

    def test_g1_variant_without_bash_the_first_failing_step_still_fails(self):
        self.two_tests()
        self.write("b.done", "")
        self.project(line("C1", "python3 tests/a.py; python3 tests/b.py") + line("C2", "false; true")
                     + line("C3", "python3 tests/b.py; python3 tests/b.py"))
        r = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--project", str(self.root), "run"],
                           capture_output=True, text=True, env={"PATH": str(self.root / "bin")})
        self.assertEqual(r.returncode, 1, r.stdout)                      # no python3 on this PATH: C1, C3 not found
        self.write("bin/python3", "#!/bin/sh\nexec %s \"$@\"\n" % sys.executable).chmod(0o755)
        r = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--project", str(self.root), "run"],
                           capture_output=True, text=True, env={"PATH": str(self.root / "bin")})
        self.assertIn("GATE: FAIL 1/3 | failing: C1, C2", r.stdout)

    BLIND = [("python3 tests/a.py || true; python3 tests/b.py", "left of `||`"),          # named in the brief
             ("python3 tests/a.py || true", "left of `||`"),
             ("python3 tests/a.py || echo skipped; python3 tests/b.py", "left of `||`"),
             ("python3 tests/a.py && echo ok; python3 tests/b.py", "left of `&&`"),
             ("{ python3 tests/a.py; true; } && python3 tests/b.py", "left of `&&`"),
             ("if python3 tests/a.py; then echo ok; fi; python3 tests/b.py", "`if` condition"),
             ("if test -f a.done; then python3 tests/a.py; fi", "`if` condition"),
             ("while python3 tests/a.py; do break; done; python3 tests/b.py", "`while` condition"),
             ("until python3 tests/b.py; do python3 tests/a.py; done", "`until` condition"),
             ("! python3 tests/b.py; python3 tests/b.py", "`!` before the last step"),
             ("[[ -f a.done ]]; python3 tests/b.py", "`[[` before the last step"),
             ("python3 tests/b.py; exit 0; python3 tests/a.py", "steps after `exit`"),
             ("exec python3 tests/b.py; python3 tests/a.py", "steps after `exec`"),
             ("for f in tests/a.py tests/b.py; do continue; python3 $f; done", "steps after `continue`"),
             ("echo $(python3 tests/a.py); python3 tests/b.py", "inside `$( )` before the last step"),
             ("echo `python3 tests/a.py`; python3 tests/b.py", "inside `$( )` before the last step"),
             ("export X=$(python3 tests/a.py); python3 tests/b.py", "inside `$( )` before the last step"),
             ("for f in tests/a.py tests/b.py; do python3 $f || echo failed; done", "left of `||`"),
             ("for f in tests/a.py; do if python3 $f; then echo ok; fi; done", "`if` condition"),
             ("cat tests/a.py | while read l; do python3 tests/a.py; done", "`while` condition")]

    def test_g1_where_bash_cannot_see_a_failure_the_reader_says_so(self):
        for cmd, phrase in self.BLIND:
            with self.subTest(cmd=cmd):
                self.assertIn(phrase, gate_mod.blind_spots(cmd))
                self.assertEqual(gate_mod.command_problems(cmd), [], "warned about, not refused")

    def test_g1_no_pass_is_silent_about_a_step_bash_cannot_see(self):
        self.two_tests()
        self.write("b.done", "")                                         # a.py still fails
        picked = [0, 3, 5, 9, 10, 11, 14, 17]
        stops = subprocess.run(["bash", "-e", "-c", "[[ -f no.such ]]; true"]).returncode
        if stops:                                                        # bash 4.1 and later do stop on `[[`
            picked.remove(10)
        cmds = [self.BLIND[n][0] for n in picked]
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 0, out)                                   # allowed, and said at lock time
        self.assertIn(UNSEEN, out)
        for command in ("run", "status"):
            code, out = self.gate(command)
            self.assertEqual(code, 0, out)                               # a.py fails and the verdict is PASS ...
            self.assertIn("GATE: PASS", out)
            row = [l for l in out.splitlines() if l.startswith(UNSEEN)]
            self.assertEqual(len(row), 1, out)                           # ... but never without this line
            for n, at in enumerate(picked, 1):
                self.assertIn("C%d (%s" % (n, self.BLIND[at][1]), row[0])
        self.assertEqual(self.gate("status", "--hook", stdin="{}")[1], "")   # hook mode stays silent on a PASS (README)

    def test_g1_switching_the_failure_checks_off_is_refused(self):
        refused = ["set +e; python3 tests/a.py; python3 tests/b.py", "set +o errexit; false; true",
                   "set +o pipefail; false | cat", "set +eu; false; true", "shopt -uo errexit; false; true",
                   "shopt -u -o pipefail; false | cat", "trap 'exit 0' EXIT; false", "trap \"exit 0\" ERR; false; true",
                   "command set +e; false; true", "true; { set +e; false; true; }", "if true; then set +e; fi; false; true"]
        for cmd in refused:
            with self.subTest(cmd=cmd):
                self.assertTrue(gate_mod.command_problems(cmd), "not refused")
        self.project(line("C1", OK) + line("C2", refused[0]), lock=False)
        for command in ("caps", "lock"):
            code, out = self.gate(command)
            self.assertEqual(code, 1, out)
            self.assertIn("CAP: C2: `set +e` switches off the failure checks", out)
            self.assertIn("put that logic in a script file", out)
        for cmd in ("set -e; true", "set -x; true", "set -- a b; test $1 = a", "python3 reset.py; true",
                    "grep trap notes.txt >/dev/null", "echo 'set +e' >/dev/null", "shopt -s nullglob; true"):
            with self.subTest(allowed=cmd):
                self.assertEqual(gate_mod.command_problems(cmd), [])

    def test_g1_must_still_pass_without_a_warning(self):
        self.two_tests()
        self.write("b.done", "")
        self.write("sub/keep.txt", "x")
        cmds = ["python3 tests/b.py",
                "python3 tests/b.py; python3 tests/b.py",
                "cd sub && test -f keep.txt",
                "test -f b.done && python3 tests/b.py",
                "test -f b.done || exit 1",
                "test -f b.done || false; python3 tests/b.py",
                "for f in tests/b.py; do python3 $f; done",
                "python3 tests/b.py | cat",
                "! test -f a.done",
                "python3 tests/b.py; ! test -f a.done",
                "x=$(cat b.done); python3 tests/b.py",
                "test \"$(ls sub)\" = keep.txt"]
        for cmd in cmds:
            with self.subTest(cmd=cmd):
                self.assertEqual(gate_mod.blind_spots(cmd), [])
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn("GATE: PASS 12/12", out)
        self.assertNotIn(UNSEEN, out)
        for cmd in ("python3 -c \"import sys; sys.exit(0)\"", "echo 'a || b; c' >/dev/null", "echo \"if x; then\" >/dev/null",
                    "npm test", "grep 'a && b' notes.txt; true", "printf '%s' '$(x)'; true"):
            with self.subTest(quoted=cmd):
                self.assertEqual(gate_mod.blind_spots(cmd), [])

    def test_g1_must_still_fail_and_count_a_real_failure(self):
        self.two_tests()
        self.project(line("C1", "python3 tests/a.py; python3 tests/b.py") + line("C2", "python3 tests/b.py"))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.red()), 2)
        self.write("a.done", "")
        self.write("b.done", "")
        self.assertIn("GATE: PASS 2/2", self.gate("run")[1])

    def test_g1_readme_says_exactly_what_is_covered(self):
        readme = (SKILL.parent.parent / "docs/BUILD-COMPASS.md").read_text()
        for phrase in ("bash -e -o pipefail", UNSEEN, "left of `||`", "left of `&&` when the command has more than one step",
                       "`if`, `elif`, `while` or `until` condition", "`set +e`", "`trap`", "`failing-test; true` fail"):
            self.assertIn(phrase, readme)
        self.assertNotIn("`...; true` pass", readme)
        for phrase in ("left of `||`", "left of `&&`", "condition", "before the last step", "steps after"):
            self.assertTrue(any(phrase in spot for _, spot in self.BLIND), phrase)
        skill = (SKILL / "SKILL.md").read_text()
        self.assertIn("the first failing step fails the check", skill[skill.index("## Step 2"):skill.index("## Step 3")])
        self.assertIn("`can fail unseen`", skill[skill.index("## Step 5"):])
        self.assertIn(UNSEEN, (SKILL / "references" / "craft.md").read_text())

    # --- G2: linked folders -----------------------------------------------------------------
    def outside(self, name="shared"):
        folder = Path(self.tmp.name).resolve().parent / ("gate-outside-%s-%s" % (name, Path(self.tmp.name).name))
        folder.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, str(folder), True)
        (folder / "lib.js").write_text("v1")
        return folder

    def test_g2_reported_edit_through_a_linked_folder_is_never_a_silent_pass(self):
        target = self.outside()
        os.symlink(str(target), str(self.root / "shared"))
        self.project(line("C1", OK), lock=False)
        code, out = self.gate("lock")
        self.assertEqual(code, 0, out)
        self.assertIn("%s (edits through them cannot be detected): shared -> %s" % (NOT_WATCHED, target), out)
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertIn(NOT_WATCHED, out)
        (self.root / "shared" / "lib.js").write_text("v2, edited through the link")
        code, out = self.gate("status")
        self.assertEqual(code, 0, out)                                   # the documented limit ...
        self.assertIn("%s (edits through them cannot be detected): shared -> %s" % (NOT_WATCHED, target), out)   # ... said every time
        readme = (SKILL.parent.parent / "docs/BUILD-COMPASS.md").read_text()
        self.assertIn(NOT_WATCHED, readme)
        self.assertIn("an edit there leaves a PASS standing", readme)
        self.assertIn("`not watched`", (SKILL / "SKILL.md").read_text())

    def test_g2_variants_nested_relative_chained_and_parent_links(self):
        target = self.outside()
        self.write("src/app/page.js", "v1")
        os.symlink(str(target), str(self.root / "src" / "vendor"))                               # nested
        os.symlink(os.path.relpath(str(target), str(self.root)), str(self.root / "rel"))         # relative target
        os.symlink("rel", str(self.root / "chain"))                                              # link to a link
        os.symlink(str(self.root.parent), str(self.root / "up"))                                 # a parent: would loop
        self.project(line("C1", OK))
        started = time.time()
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertLess(time.time() - started, 20)
        row = [l for l in out.splitlines() if l.startswith(NOT_WATCHED)][0]
        for name in ("src/vendor -> ", "rel -> ", "chain -> ", "up -> "):
            self.assertIn(name, row)
        self.assertEqual(self.gate("status")[0], 0)

    def test_g2_variants_changing_a_link_is_stale(self):
        first, second = self.outside("one"), self.outside("two")
        os.symlink(str(first), str(self.root / "shared"))
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        os.remove(str(self.root / "shared"))
        os.symlink(str(second), str(self.root / "shared"))               # pointed elsewhere
        code, out = self.gate("status")
        self.assertEqual(code, 1, out)
        self.assertIn("STALE", out)
        self.assertEqual(self.gate("run")[0], 0)
        os.remove(str(self.root / "shared"))                             # removed
        self.assertIn("STALE", self.gate("status")[1])
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn(NOT_WATCHED, out)
        os.symlink(str(first), str(self.root / "again"))                 # added
        self.assertIn("STALE", self.gate("status")[1])

    def test_g2_must_still_watch_links_inside_the_project_and_linked_files(self):
        target = self.outside()
        self.write("src/lib/util.js", "v1")
        os.symlink("src/lib", str(self.root / "lib"))                    # folder link that stays inside
        os.symlink(".", str(self.root / "self"))                         # points at the project itself
        os.symlink(str(target / "lib.js"), str(self.root / "linked.js"))  # a linked file, outside
        os.symlink("nowhere", str(self.root / "broken"))                 # broken link
        self.write("node_modules/pkg/index.js", "x")
        os.symlink(str(target), str(self.root / "node_modules" / "outside"))   # inside a skipped folder
        self.project(line("C1", OK))
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn(NOT_WATCHED, out)
        (self.root / "lib" / "util.js").write_text("v2, through the inside link")
        code, out = self.gate("status")
        self.assertEqual(code, 1, out)
        self.assertIn("STALE", out)
        self.assertEqual(self.gate("run")[0], 0)
        (target / "lib.js").write_text("v2, the linked file's content")
        self.assertIn("STALE", self.gate("status")[1])
        self.assertEqual(self.gate("run")[0], 0)
        self.write("app.js", "v2")                                       # and a plain edit, as always
        self.assertIn("STALE", self.gate("status")[1])

    # --- G6: more tool output is ignored ----------------------------------------------------
    def test_g6_reported_and_variants_tool_output_does_not_make_a_pass_stale(self):
        self.project(line("C1", OK))
        self.assertEqual(self.gate("run")[0], 0)
        for rel in (".DS_Store", ".nuxt/dist/server.mjs", ".svelte-kit/generated/root.js",       # reported
                    "test-results/.last-run.json",                                              # reported
                    "playwright-report/index.html", "src/.DS_Store", "apps/web/.nuxt/x.json",
                    "apps/web/test-results/a/trace.zip", "packages/ui/.svelte-kit/x", "e2e/playwright-report/data/x.png"):
            with self.subTest(rel=rel):
                self.write(rel, "written by a tool")
                code, out = self.gate("status")
                self.assertEqual(code, 0, out)

    def test_g6_must_still_go_stale_on_lookalikes(self):
        watched = ["results/out.json", "src/test-results.html", "reports/index.html", "DS_Store", "src/nuxt/page.vue",
                   "docs/.DS_Store.md", "test-results.json"]
        for rel in watched:
            self.write(rel, "v1")
        self.project(line("C1", OK))
        for rel in watched:
            with self.subTest(rel=rel):
                self.assertEqual(self.gate("run")[0], 0)
                self.write(rel, "v2 " + rel)
                self.assertIn("STALE", self.gate("status")[1])

    # --- G5: more lines that look like checks ------------------------------------------------
    def test_g5_reported_and_variant_lines_are_errors(self):
        bad = ["- Check 2: saving works, run: false",                     # reported
               "- AC-2 | saving works | false",                           # reported
               "* AC-3 | saving works | true",
               "1. T1: saving works, run: true",
               "- REQ_7 | saving works",
               "- Check 2 | saving works",
               "Check 2: saving works, run: false",
               "- saving works (run: false)",
               "- saving works - run: false",
               "- saving works. Run: python3 t.py",
               "- [ ] saving works | python3 t.py | tests/t.py",
               "+ saving | works | false"]
        for text in bad:
            with self.subTest(text=text):
                checks, errors = gate_mod.parse_checks(line("C1", OK) + text + "\n")
                self.assertEqual([c["id"] for c in checks], ["C1"])
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("line 2", errors[0])
        for text in bad[:2]:
            with self.subTest(locked=text):
                self.fresh()
                self.project(line("C1", OK) + text + "\n", lock=False)
                code, out = self.gate("caps")
                self.assertEqual(code, 1, out)
                self.assertIn("CAP: line 3 is not `- ID | WHEN", out)
                self.assertEqual(self.gate("lock")[0], 1)

    def test_g5_must_still_read_notes(self):
        good = ("# Checks\n\n" + gate_mod.CHECKS_TEMPLATE.split("\n\n", 1)[1].rsplit("\n\n", 1)[0] + "\n\n"
                + "- Dry run: Friday\n"
                + "- Note: the server runs on port 3000\n"
                + "- Slice 1: saving and reloading\n"
                + "- See AC-2 in the brief\n"
                + "- old list | new list\n"
                + "Notes | more notes | even more\n"
                + "| Id | What it covers |\n|---|---|\n"
                + "To rerun: use the gate.\n"
                + "A long run: three minutes.\n"
                + "- C1 | WHEN x THEN y | run: true\n"
                + "- F1 | WHEN x THEN y | manual\n")
        checks, errors = gate_mod.parse_checks(good)
        self.assertEqual(errors, [])
        self.assertEqual([c["id"] for c in checks], ["C1", "F1"])

    # --- G8, G9: wording ---------------------------------------------------------------------
    def test_g8_g9_skill_text(self):
        skill = (SKILL / "SKILL.md").read_text()
        step0 = skill[skill.index("## Step 0"):skill.index("## Step 1")]
        step2 = skill[skill.index("## Step 2"):skill.index("## Step 3")]
        just = [row for row in step0.splitlines() if "just do it" in row]
        self.assertEqual(len(just), 1)
        self.assertIn("`GATE init`", just[0])                            # G8
        self.assertNotIn("drop steps 1", step0)
        self.assertIn("references/craft.md", step2)                      # G9
        self.assertIn("relock", [row for row in step2.splitlines() if "craft.md" in row][0])
        self.assertLessEqual(len(skill.split()), 1200)
        # and the script agrees: init, a brief with no questions, checks, lock, run
        self.gate("init")
        (self.root / ".compass" / "BRIEF.md").write_text(BRIEF + "ASSUMED: one page\n")
        self.checks_file(line("C1", OK))
        self.assertEqual(self.gate("caps")[0], 0)
        self.assertEqual(self.gate("lock")[0], 0)
        self.assertEqual(self.gate("run")[0], 0)


# ======================================================================================
# Groups and loops: `|| exit 1` and `|| false` were once exempt from the
# "left of `||`" warning whatever stood on the left. bash ignores `-e` inside a loop, a group
# or a function body left of `||`, so `done || exit 1` gave a PASS with no warning. Also
# `set +e` hidden inside `case` or a function body was not refused.
# ======================================================================================
class Groups(Harness):
    write, two_tests = Locking.write, Steps.two_tests

    HIDDEN = ["for f in tests/*.py; do python3 $f; done || exit 1",          # reported
              "{ python3 tests/a.py; python3 tests/b.py; } || exit 1",        # reported
              "for f in tests/*.py; do python3 $f; done || false",            # reported
              "function f { python3 tests/a.py; python3 tests/b.py; }; f || exit 1",  # reported
              "for f in tests/*.py; do python3 $f; done | cat || exit 1",
              "while read f; do python3 $f; done < list.txt || exit 2",
              "case x in x) python3 tests/a.py; python3 tests/b.py;; esac || exit 1",
              "function f { python3 tests/a.py; python3 tests/b.py; }; f | cat || false",
              # the confirmation check: a redirection glued to the closing word
              "for f in tests/*.py; do python3 $f; done>log.txt || exit 1",
              "{ python3 tests/a.py; python3 tests/b.py; }>log.txt || exit 1",
              "for f in tests/*.py; do python3 $f; done</dev/null || exit 1",
              "for f in tests/*.py; do python3 $f; done>/dev/null 2>&1 || false",
              "if true; then python3 tests/a.py; python3 tests/b.py; fi>log.txt || exit 1",
              "case x in x) python3 tests/a.py; python3 tests/b.py;; esac 2>&1 || exit 1"]
    PLAIN = ["python3 tests/b.py || exit 1",
             "python3 tests/b.py | cat || false",
             "python3 tests/b.py && python3 tests/b.py || exit 3",
             "for f in tests/a.py tests/b.py; do python3 $f || exit 1; done",
             "{ python3 tests/a.py || exit 1; python3 tests/b.py; }",
             "grep -q function app.js || exit 1",
             "python3 tests/b.py --name done || exit 1",
             "python3 tests/b.py \"${HOME}\" || exit 1",
             "python3 tests/b.py 'a } b' || exit 1",
             "test -f tests/b.py || exit 2"]

    def test_reported_loop_then_exit_1_passes_only_with_a_warning(self):
        self.two_tests()
        self.project(line("C1", self.HIDDEN[0] + " | files: tests/a.py, tests/b.py"))
        self.assertEqual(self.gate("run")[0], 1)                         # red: nothing built
        self.write("b.done", "")                                         # only b is fixed
        for command in ("run", "status"):
            code, out = self.gate(command)
            self.assertIn(UNSEEN, out, command)                          # bash passes it; the report says why not to trust it
            self.assertIn("left of `||`", out, command)

    def test_a_loop_group_or_function_left_of_exit_1_is_named(self):
        for cmd in self.HIDDEN:
            with self.subTest(cmd=cmd):
                self.assertIn("left of `||`", gate_mod.blind_spots(cmd))

    def test_must_still_pass_a_plain_command_left_of_exit_1_is_not_named(self):
        for cmd in self.PLAIN:
            with self.subTest(cmd=cmd):
                self.assertEqual(gate_mod.blind_spots(cmd), [])

    def test_must_still_pass_plain_forms_fail_when_an_early_step_fails(self):
        self.two_tests()
        self.write("b.done", "")
        cmds = self.PLAIN[3:5]                                           # the two that run tests/a.py
        self.project("".join(line("C%d" % n, c) for n, c in enumerate(cmds, 1)))
        code, out = self.gate("run")
        self.assertEqual(code, 1, out)
        self.assertIn("GATE: FAIL 0/%d" % len(cmds), out)
        self.assertNotIn(UNSEEN, out)
        self.write("a.done", "")
        code, out = self.gate("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn(UNSEEN, out)

    def test_set_plus_e_is_refused_wherever_it_hides(self):
        for cmd in ("case x in x) set +e;; esac; python3 tests/a.py; python3 tests/b.py",   # reported
                    "function f { set +e; python3 tests/a.py; python3 tests/b.py; }; f",    # reported
                    "if true; then set +o pipefail; fi; python3 tests/a.py | cat",
                    "for f in tests/*.py; do set +e; python3 $f; done",
                    "{ shopt -u -o errexit; python3 tests/a.py; python3 tests/b.py; }",
                    "set -u -x +e; python3 tests/a.py; python3 tests/b.py",
                    "set -uo pipefail +e; python3 tests/a.py; python3 tests/b.py",
                    "o=+e; set $o; python3 tests/a.py; python3 tests/b.py"):
            with self.subTest(cmd=cmd):
                self.assertTrue(any("switches off" in why for why in gate_mod.command_problems(cmd)))

    def test_must_still_pass_the_words_set_and_shopt_as_ordinary_text(self):
        for cmd in ("echo \"set +e is not used\"; python3 tests/b.py",
                    "python3 tests/b.py --set +e",
                    "set -e; python3 tests/b.py",
                    "shopt -s nullglob; python3 tests/b.py",
                    "python3 settings.py +verbose"):
            with self.subTest(cmd=cmd):
                self.assertEqual(gate_mod.command_problems(cmd), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
