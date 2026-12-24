"""Planted faults for skills/handoff/scripts/handoff_check.py.

    python3 -I -B -m unittest discover -s tests/handoff -p 'test_*.py'

Faults: one per test, each a thing a stale or careless state file really has. The check must fail
and name it. GoodFiles: honest files in different styles that must pass.

A test marked expectedFailure records a miss or a false alarm. The comment says
why that limit is accepted. Every project is made up and built in its own temporary folder, file times set by
hand. The keys below are made up and joined from pieces, so no scanner takes them for real ones.
"""
import importlib.util
import io
import os
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "skills", "handoff", "scripts", "handoff_check.py")
spec = importlib.util.spec_from_file_location("handoff_check_planted", SCRIPT)
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)

WORK = time.mktime((2026, 12, 23, 11, 0, 0, 0, 0, -1))
SAVE = WORK + 3600

BASE = """# Status: Larkspur, a seed list

Saved: 2026-12-23, end of phase 1.

## Decided
1. 2026-12-21: "Command line only."
2. 2026-12-22: "Sort by month."

## Method
- Read `docs/plan.md` first.

## Done
- Sorting: `src/app.py`, output in `proof/tests.txt`.

## Not done
1. Print the month in `src/app.py`: test first, done when the test passes.
2. Write `docs/usage.md` (not made yet).

## Blocked
- The real seed list: waiting on Robin.

## Not verified
- Windows.
"""
DONE = "- Sorting: `src/app.py`, output in `proof/tests.txt`."
STEP = "1. Print the month in `src/app.py`: test first, done when the test passes."
STEP2 = "2. Write `docs/usage.md` (not made yet)."
LAST = "- Windows."


def swap(old, new, text=BASE):
    if text.count(old) != 1:
        raise AssertionError("not once in the base file: %r" % old)
    return text.replace(old, new)


class Case(unittest.TestCase):
    def folder(self):
        path = os.path.realpath(tempfile.mkdtemp(prefix="handoff-planted-"))
        self.addCleanup(shutil.rmtree, path, True)
        return path

    def put(self, root, relative, data=b"x\n", when=WORK):
        path = os.path.join(root, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        os.utime(path, (when, when))
        return path

    def project(self, text=BASE, name="STATUS.md"):
        root = self.folder()
        for relative in ("docs/plan.md", "src/app.py", "proof/tests.txt"):
            self.put(root, relative)
        self.put(root, name, text if isinstance(text, bytes) else text.encode("utf-8"), SAVE)
        return root

    def run_check(self, root, *more):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = hc.main(["--root", root] + list(more))
        self.assertEqual(err.getvalue(), "")
        self.assertTrue(out.getvalue().strip(), "no output at all")
        return code, out.getvalue()

    def caught(self, root, words):
        code, out = self.run_check(root)
        self.assertEqual(code, 1, "missed: " + out)
        self.assertIn(words, out)
        return out

    def passes(self, root, *more):
        code, out = self.run_check(root, *more)
        self.assertEqual(code, 0, "false alarm: " + out)
        return out


class Faults(Case):
    # ---- paths
    def test_fault_file_no_longer_there(self):
        self.caught(self.project(swap("docs/plan.md", "docs/plan-v2.md")), "not on disk: docs/plan-v2.md")

    def test_fault_folder_no_longer_there(self):
        self.caught(self.project(swap(LAST, "- Windows. Notes in `research/`.")), "not on disk: research/")

    def test_fault_bare_name_no_longer_there(self):
        self.caught(self.project(swap(LAST, "- Windows. See `ideas.md`.")), "not on disk: ideas.md")

    def test_fault_backslash_path_no_longer_there(self):
        self.caught(self.project(swap(LAST, "- Windows. See `docs\\gone.md`.")), "not on disk")

    def test_fault_unicode_path_no_longer_there(self):
        self.caught(self.project(swap(LAST, "- Windows. See `docs/r\u00e9sum\u00e9.md`.")), "not on disk")

    def test_fault_dead_path_in_a_file_with_windows_line_ends(self):
        text = swap("docs/plan.md", "docs/gone.md").replace("\n", "\r\n")
        self.caught(self.project(text), "line 10 names a path that is not on disk")

    @unittest.skipIf(os.name == "nt", "needs symlinks")
    def test_fault_link_to_a_file_that_is_gone(self):
        root = self.project(swap(LAST, "- Windows. See `docs/link.md`."))
        os.symlink(os.path.join(root, "nowhere.md"), os.path.join(root, "docs", "link.md"))
        self.caught(root, "not on disk: docs/link.md")

    def test_fault_path_with_a_space_no_longer_there(self):
        self.caught(self.project(swap(LAST, "- Windows. See `docs/my notes.md`.")), "not on disk: docs/my notes.md")

    def test_fault_half_made_file_still_marked_not_made_yet(self):
        root = self.project()
        self.put(root, "docs/usage.md", b"half\n")
        self.caught(root, 'docs/usage.md is marked "(not made yet)" but it is on disk')

    @unittest.expectedFailure  # accepted: only backticked paths are read
    def test_fault_dead_path_without_backticks(self):
        self.caught(self.project(swap(LAST, "- Windows. See docs/gone.md.")), "not on disk")

    @unittest.expectedFailure  # accepted: reads the same as a branch or package name
    def test_fault_dead_folder_with_no_slash_at_the_end(self):
        self.caught(self.project(swap(LAST, "- Windows. The parser is in `lib/core`.")), "not on disk")

    # ---- Done and its proof
    def test_fault_done_with_no_proof(self):
        self.caught(self.project(swap(DONE, "- Sorting works, I checked.")), "names no proof")

    def test_fault_done_whose_proof_is_not_made_yet(self):
        self.caught(self.project(swap(DONE, "- Sorting: `proof/run.txt` (not made yet).")), "names no proof")

    def test_fault_done_whose_proof_file_is_empty(self):
        root = self.project()
        self.put(root, "proof/tests.txt", b"")
        self.caught(root, "empty file: proof/tests.txt")

    def test_fault_done_whose_proof_is_outside_the_project(self):
        scratch = self.put(self.folder(), "run/tests.txt").replace(os.sep, "/")
        self.caught(self.project(swap(DONE, "- Sorting: `%s`." % scratch)), "outside the project")

    @unittest.skipIf(os.name == "nt", "needs symlinks")
    def test_fault_done_whose_proof_is_a_link_to_outside(self):
        root = self.project(swap(DONE, "- Sorting: `proof/link.txt`."))
        os.symlink(self.put(self.folder(), "tests.txt"), os.path.join(root, "proof", "link.txt"))
        self.caught(root, "outside the project")

    def test_fault_done_whose_proof_command_runs_a_missing_script(self):
        self.caught(self.project(swap(DONE, "- Sorting: `python3 -B tests/check_sort.py`.")),
                    "runs tests/check_sort.py, which is not on disk")

    def test_fault_done_whose_only_backticks_are_a_function_name(self):
        self.caught(self.project(swap(DONE, "- Sorting: `sort_seeds` works.")), "names no proof")

    def test_fault_proof_older_than_the_code_it_proves(self):
        root = self.project()
        self.put(root, "proof/tests.txt", when=WORK - 86400)
        self.caught(root, "proof/tests.txt is older than src/app.py")

    # ---- what comes next
    def test_fault_no_next_step(self):
        self.caught(self.project(swap(STEP + "\n" + STEP2 + "\n", "")), 'the section "Not done" is empty')

    def test_fault_two_steps_numbered_one(self):
        self.caught(self.project(swap(STEP2, "1. Rewrite `src/app.py` from zero.")), '"Not done" is numbered 1, 1')

    def test_fault_vague_next_step(self):
        self.caught(self.project(swap(STEP, "1. Continue work.")), "does not say what to do")

    def test_fault_next_step_is_a_placeholder(self):
        self.caught(self.project(swap(STEP, "1. TODO")), "does not say what to do")

    def test_fault_second_section_for_what_comes_next(self):
        self.caught(self.project(BASE + "\n## Next steps\nRewrite the reader first.\n"), "second list of what comes next")

    @unittest.expectedFailure  # accepted: a sentence, not a form
    def test_fault_prose_that_contradicts_the_numbered_steps(self):
        self.caught(self.project(swap(STEP2, STEP2 + "\n\nStart with 2, not 1.")), "next")

    # ---- decisions and dates
    def test_fault_no_decision_is_dated(self):
        self.caught(self.project(swap("2026-12-21: ", "", swap("2026-12-22: ", ""))), "carries no date")

    def test_fault_one_decision_is_not_dated(self):
        self.caught(self.project(swap("2026-12-22: ", "")), "this decision carries no date")

    def test_fault_save_date_left_from_last_time(self):
        self.caught(self.project(swap("Saved: 2026-12-23", "Saved: 2026-12-14")), "save date says 2026-12-14")

    def test_fault_relative_day(self):
        self.caught(self.project(swap(LAST, "- Windows. The run from yesterday was odd.")), 'says "yesterday"')

    def test_fault_save_date_that_is_not_a_day(self):
        self.caught(self.project(swap("Saved: 2026-12-23", "Saved: 2026-02-30")), "not a real day")

    @unittest.expectedFailure  # accepted: the shape does not ask for a reason
    def test_fault_decision_with_no_reason(self):
        self.caught(self.project(), "reason")

    # ---- stale, long, broken
    def test_fault_older_than_the_work(self):
        root = self.project()
        self.put(root, "src/app.py", when=SAVE + 7200)
        self.caught(root, "newest src/app.py (2 hours later)")

    def test_fault_staleness_hidden_by_a_clone(self):
        """A clone can write the state file last. The check must not then claim it is newer."""
        root = self.project()
        for relative in ("docs/plan.md", "src/app.py", "proof/tests.txt"):
            self.put(root, relative, when=SAVE - 0.01)
        self.assertIn("staleness not checked", self.passes(root))

    def test_fault_a_diary_too_long_to_read_first(self):
        self.caught(self.project(BASE + "- and then we tried this\n" * 80), "too long to read first")

    def test_fault_too_long_in_a_script_without_spaces(self):
        self.caught(self.project(swap(LAST, "- " + "\u4e00" * 40000)), "too long to read first")

    def test_fault_huge_file(self):
        self.caught(self.project(BASE + "log line\n" * 200000), "too big to be a state file")

    def test_fault_empty_file(self):
        self.caught(self.project(b""), "is empty")

    def test_fault_only_headings(self):
        text = "".join(line + "\n" for line in BASE.splitlines() if line.startswith(("#", "Saved")))
        out = self.caught(self.project(text), 'the section "Done" is empty')
        self.assertIn("HANDOFF FAIL: 6 problems", out)

    def test_fault_merge_conflict_left_in(self):
        half = "## Not done\n1. Print the month.\n"
        self.caught(self.project(BASE + "=======\n" + half + ">>>>>>> theirs\n"), "appears twice")

    @unittest.expectedFailure  # accepted: the reader sees it at once
    def test_fault_template_comment_never_filled_in(self):
        self.caught(self.project(swap(LAST, "<!--\nwhat nobody checked\n-->")), "is empty")

    # ---- things that must not be in it
    def test_fault_service_key(self):
        key = "sk" + "-demo-" + "a1b2c3d4" * 4
        out = self.caught(self.project(swap(LAST, "- Windows. Use %s to call it." % key)), "a password or a key")
        self.assertNotIn(key, out)

    def test_fault_password(self):
        self.caught(self.project(swap(LAST, "- Windows. Staging password: " + "plum7" + "tree9")), "a password or a key")

    def test_fault_password_inside_an_address(self):
        address = "postgres://seeds:" + "plum7tree" + "@db.example/seeds"
        self.caught(self.project(swap(LAST, "- Windows. Runs on `%s`." % address)), "a password or a key")

    @unittest.expectedFailure  # accepted: often needed, so the text rule covers it
    def test_fault_email_address(self):
        self.caught(self.project(swap("waiting on Robin", "waiting on robin@seeds.example")), "email")

    # ---- true in form, useless in fact
    @unittest.expectedFailure  # accepted: a script cannot tell
    def test_fault_blocked_with_no_owner(self):
        self.caught(self.project(swap("- The real seed list: waiting on Robin.", "- The list.")), "waits on")

    @unittest.expectedFailure  # accepted: the check does not claim to read git
    def test_fault_branch_that_does_not_exist(self):
        self.caught(self.project(swap(LAST, "- Windows. Work is on branch `feature/gone`.")), "branch")

    @unittest.expectedFailure  # accepted: the skill asks the agent this question instead
    def test_fault_keeps_every_rule_and_says_nothing(self):
        text = ("# Status\n\nSaved: 2026-12-23\n\n## Decided\n- 2026-12-23: things.\n\n## Method\n- As before.\n\n"
                "## Done\n- Some of it: `src/`.\n\n## Not done\n1. The other part.\n\n## Blocked\nNone\n\n"
                "## Not verified\n- Some things.\n")
        self.caught(self.project(text), "says nothing")


class GoodFiles(Case):
    def test_good_plain(self):
        self.passes(self.project())

    def test_good_terse(self):
        text = ("# Larkspur\nSaved: 2026-12-23\n## Decided\n- 2026-12-21: CLI only\n## Method\n- `docs/plan.md`\n"
                "## Done\n- sort: `pytest`\n## Not done\n1. print months\n## Blocked\nNone\n## Not verified\n- Windows\n")
        self.passes(self.project(text))

    def test_good_decisions_grouped_under_a_day(self):
        text = swap('1. 2026-12-21: "Command line only."\n2. 2026-12-22: "Sort by month."',
                    '### 2026-12-21\n- "Command line only."\n- "No account."\n### 2026-12-22\n- "Sort by month."')
        self.passes(self.project(text))

    def test_good_checkboxes_sub_steps_and_numbered_headings(self):
        text = swap(STEP, "1. [ ] Print the month in `src/app.py`:\n   - test first\n   - then the code")
        for number, name in enumerate(hc.SECTIONS, 1):
            text = swap("## %s\n" % name, "## %d. %s\n" % (number, name), text)
        self.passes(self.project(text))

    def test_good_windows_line_ends_accents_and_a_space_in_a_path(self):
        root = self.project(swap(LAST, "- Windows. Caf\u00e9 notes: `docs/my notes.md`.").replace("\n", "\r\n"))
        self.put(root, "docs/my notes.md")
        self.passes(root)

    def test_good_many_kinds_of_proof(self):
        self.passes(self.project(swap(DONE, "- Sorting: commit `3f9a1c2`.\n- Site: `https://seeds.example/list`.\n"
                                            "- Reader: `src/app.py:12`, `docs/plan.md#reader`.\n- Build: `npm run build`.")))

    def test_good_quotes_and_words_that_only_look_wrong(self):
        text = swap("Sort by month.", "Sort it like yesterday, by month.")
        text = swap(STEP, "1. Finish the month printer in `src/app.py`: the last test still fails.", text)
        text = swap(LAST, "- Windows. The API key: `SEEDS_API_KEY` in the shell. Password: ask Robin.\n"
                          "- Remote is git@code.example:seeds/list.git, token: see docs/plan.md.", text)
        self.passes(self.project(text))

    def test_good_state_file_in_a_folder(self):
        root = self.project(name="docs/STATE.md")
        self.put(root, ".handoff.json", b'{"state": "docs/STATE.md"}')
        self.passes(root)

    def test_good_saved_again_after_later_work_was_ignored(self):
        root = self.project()
        self.put(root, "cache/a.bin", when=SAVE + 60)
        self.passes(root, "--ignore", "cache")

    def test_good_first_day_nothing_done(self):
        self.passes(self.project(swap(DONE, "Nothing is finished yet: the work started on 2026-12-23.")))

    def test_good_everything_is_done(self):
        self.passes(self.project(swap(STEP + "\n" + STEP2, "Nothing: every step of `docs/plan.md` is finished.")))

    def test_good_code_names_in_backticks(self):
        self.passes(self.project(swap(LAST, "- `user.name` when empty, `os.path` on Windows, `node.js` 24.")))

    def test_good_branch_that_starts_like_a_folder(self):
        self.passes(self.project(swap("- Read `docs/plan.md` first.", "- Read `docs/plan.md` first. On branch `docs/login`.")))

    def test_good_fresh_clone(self):
        """A clone gives every file the clone's time, in the order git writes them."""
        root = self.project()
        os.utime(os.path.join(root, "STATUS.md"), (SAVE, SAVE))
        for step, relative in enumerate(("docs/plan.md", "proof/tests.txt", "src/app.py"), 1):
            self.put(root, relative, when=SAVE + step * 0.01)
        self.passes(root)

    @unittest.expectedFailure  # accepted: a clone that takes over a minute still looks stale
    def test_good_slow_clone(self):
        root = self.project()
        for step, relative in enumerate(("docs/plan.md", "proof/tests.txt", "src/app.py"), 1):
            self.put(root, relative, when=SAVE + step * 40)
        self.passes(root)

    def test_good_long_code_fence_around_a_short_one(self):
        self.passes(self.project(swap(LAST, "- Windows.\n\n````\n```\n## Done\n```\n````")))


if __name__ == "__main__":
    unittest.main()
