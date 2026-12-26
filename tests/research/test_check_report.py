"""Tests for skills/research/scripts/check_report.py. Run from the repo root:

    python3 -I -B -m unittest discover -s tests/research -p 'test_*.py'

Each rule has inputs that must fail and inputs that must still pass.
"""
import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "skills", "research", "scripts", "check_report.py")
EXAMPLES = os.path.join(ROOT, "examples", "research")
FORMAT_DOC = os.path.join(ROOT, "skills", "research", "references", "answer-format.md")

spec = importlib.util.spec_from_file_location("check_report", SCRIPT)
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

# Made-up sources on reserved `.example` names. Nothing here is real.
GOOD = """# Does the Harlow library charge late fees?

Depth: standard
Asked: 2026-12-23

## Answer

No. Harlow dropped late fees in 2025 and only bills for lost items.

How sure: High. The library's own page and the council minutes agree.

## Key claims

- K1 [S1][S2] Late fees ended on 1 July 2025. | S1: "no late fees from 1 July 2025"
- K2 [S1][S3] Lost items are billed at replacement cost. | S3: "billed at replacement cost"

## Evidence

The policy page gives the date [S1]. The minutes record the vote [S2].

## Not checked

Whether branch kiosks show the new rule.

## Sources

- S1 | Harlow library fees | https://library.harlow.example/fees | published 2025-06-20 | read 2026-12-23 | primary
- S2 | Council minutes, June 2025 | https://council.harlow.example/minutes/2025-06 | published 2025-06 | read 2026-12-23
- S3 | Harlow Gazette on fees | https://gazette.example/library-fees | published undated | read 2026-12-22 | secondary

The hole: whether the mobile library follows the same rule.
"""

QUICK = """# What time does the Harlow pool open on Sundays?

Depth: quick

## Answer

9 am.

How sure: High. The pool's own timetable says so.

## Key claims

- K1 [S1] The pool opens at 9 am on Sundays.

## Sources

- S1 | Harlow pool timetable | https://pool.harlow.example/times | published 2026-11-01 | read 2026-12-23

The hole: none that matters.
"""


def edit(text, old, new, count=1):
    """Replace and insist the old text was there, so a test cannot pass by missing its target."""
    if old not in text:
        raise AssertionError("fixture does not contain %r" % old)
    return text.replace(old, new, count)


def add(text, more):
    """Put lines at the end of the last section, above the hole."""
    return edit(text, "\nThe hole:", more + "\nThe hole:")


def codes(text, pages=None):
    """The rule ids that failed, such as {'R3', 'R5'}."""
    problems, _, _ = cr.check(text, pages)
    return {line.split()[0] for line in problems}


def run(argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cr.sys.stdin
    cr.sys.stdin = io.StringIO(stdin)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cr.main(argv)
    finally:
        cr.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def sources(count, start=1):
    return "".join("- S%d | Page %d | https://site%d.example/p | published 2026 | read 2026-12-23\n" % (n, n, n)
                   for n in range(start, start + count))


class Baseline(unittest.TestCase):
    def test_good_standard_report_passes(self):
        self.assertEqual(cr.check(GOOD)[0], [])

    def test_good_quick_report_passes(self):
        self.assertEqual(cr.check(QUICK)[0], [])

    def test_summary_counts(self):
        summary = cr.check(GOOD)[2]
        self.assertIn("standard, 2 key claims, 0 unconfirmed, 3 sources", summary)


class R1Depth(unittest.TestCase):
    def test_missing_depth_fails(self):
        self.assertIn("R1", codes(edit(GOOD, "Depth: standard\n", "")))

    def test_unknown_depth_fails(self):
        self.assertIn("R1", codes(edit(GOOD, "Depth: standard", "Depth: thorough")))

    def test_depth_below_first_heading_fails(self):
        text = edit(GOOD, "Depth: standard\n", "")
        text = edit(text, "## Evidence\n", "## Evidence\n\nDepth: standard\n")
        self.assertIn("R1", codes(text))

    def test_depth_inside_code_fence_fails(self):
        self.assertIn("R1", codes(edit(GOOD, "Depth: standard\n", "```\nDepth: standard\n```\n")))

    def test_depth_inside_tilde_fence_fails(self):
        self.assertIn("R1", codes(edit(GOOD, "Depth: standard\n", "~~~\nDepth: standard\n~~~\n")))

    def test_assumed_bold_and_capitals_pass(self):
        for line in ("Depth: standard (assumed)", "**Depth:** Standard", "depth: STANDARD"):
            self.assertEqual(codes(edit(GOOD, "Depth: standard", line)), set(), line)

    def test_other_rules_still_run_without_depth(self):
        text = edit(edit(GOOD, "Depth: standard\n", ""), " [S2]", "")
        text = edit(text, "[S1][S2]", "[S1]")
        self.assertEqual(codes(text), {"R1", "R5"})


class R2AnswerFirst(unittest.TestCase):
    def test_no_answer_section_fails(self):
        self.assertIn("R2", codes(edit(GOOD, "## Answer", "## Summary")))

    def test_answer_not_first_fails(self):
        text = edit(GOOD, "## Answer", "## Background\n\nSome history.\n\n## Answer")
        self.assertIn("R2", codes(text))

    def test_empty_answer_fails(self):
        text = edit(GOOD, "No. Harlow dropped late fees in 2025 and only bills for lost items.\n\n"
                          "How sure: High. The library's own page and the council minutes agree.\n", "")
        self.assertIn("R2", codes(text))

    def test_missing_how_sure_fails(self):
        self.assertIn("R2", codes(edit(GOOD, "How sure: High.", "Confidence is high.")))

    def test_unknown_how_sure_word_fails(self):
        self.assertIn("R2", codes(edit(GOOD, "How sure: High.", "How sure: Very.")))

    def test_how_sure_outside_answer_fails(self):
        text = edit(GOOD, "How sure: High. The library's own page and the council minutes agree.\n", "")
        text = edit(text, "## Not checked\n", "## Not checked\n\nHow sure: High.\n")
        self.assertIn("R2", codes(text))

    def test_two_answer_sections_fail(self):
        self.assertIn("R2", codes(add(GOOD, "\n## Answer\n\nAnother one.\n")))

    def test_answer_over_cap_fails_at_each_depth(self):
        for depth, cap in (("quick", 80), ("standard", 150), ("deep", 250)):
            filler = " ".join(["word"] * cap)
            text = edit(edit(GOOD, "Depth: standard", "Depth: " + depth), "No. Harlow", filler + " No. Harlow")
            self.assertIn("R2", codes(text), depth)

    def test_answer_at_cap_passes(self):
        used = cr.count_words(GOOD.split("## Answer")[1].split("## Key claims")[0])
        filler = " ".join(["word"] * (150 - used))
        self.assertEqual(codes(edit(GOOD, "No. Harlow", filler + " No. Harlow")), set())

    def test_medium_low_and_bold_pass(self):
        for line in ("How sure: Medium.", "How sure: low,", "**How sure:** High."):
            self.assertEqual(codes(edit(GOOD, "How sure: High.", line)), set(), line)

    def test_title_and_notes_before_answer_pass(self):
        self.assertEqual(codes(edit(GOOD, "Asked: 2026-12-23", "Asked: 2026-12-23\nDecision: none.")), set())


class R3KeyClaims(unittest.TestCase):
    def test_no_key_claims_section_fails(self):
        self.assertIn("R3", codes(edit(GOOD, "## Key claims", "## Main points")))

    def test_empty_key_claims_fails(self):
        text = edit(GOOD, '- K1 [S1][S2] Late fees ended on 1 July 2025. | S1: "no late fees from 1 July 2025"\n', "")
        text = edit(text, '- K2 [S1][S3] Lost items are billed at replacement cost. | S3: "billed at replacement cost"\n',
                    "See [S2] and [S3].\n")
        self.assertIn("R3", codes(text))

    def test_one_source_at_standard_fails(self):
        self.assertIn("R3", codes(edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1] Late")))

    def test_one_source_at_deep_fails(self):
        text = edit(edit(GOOD, "Depth: standard", "Depth: deep"), "- K1 [S1][S2] Late", "- K1 [S1] Late")
        self.assertIn("R3", codes(text))

    def test_same_source_twice_is_one_source(self):
        self.assertIn("R3", codes(edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1][S1] Late")))

    def test_no_source_fails(self):
        self.assertIn("R3", codes(edit(GOOD, "- K1 [S1][S2] Late", "- K1 Late")))

    def test_source_after_the_claim_text_fails(self):
        text = edit(GOOD, "- K1 [S1][S2] Late fees ended on 1 July 2025.", "- K1 Late fees ended on 1 July 2025 [S1][S2].")
        self.assertIn("R3", codes(text))

    def test_unreadable_line_fails_instead_of_being_skipped(self):
        for line in ("* K3 [S1][S2] A claim.", "K3 [S1][S2] A claim.", "- Claim 3 [S1][S2] A claim.", "Some prose."):
            self.assertIn("R3", codes(edit(GOOD, "\n## Evidence", line + "\n\n## Evidence")), line)

    def test_duplicate_id_fails(self):
        self.assertIn("R3", codes(edit(GOOD, "- K2 [S1][S3]", "- K1 [S1][S3]")))

    def test_claim_without_text_fails(self):
        text = edit(GOOD, "- K1 [S1][S2] Late fees ended on 1 July 2025. |", "- K1 [S1][S2] |")
        self.assertIn("R3", codes(text))

    def test_missing_quote_at_standard_and_deep_warns(self):
        gone = edit(GOOD, ' | S1: "no late fees from 1 July 2025"', "")
        for text in (gone, edit(gone, "Depth: standard", "Depth: deep")):
            self.assertEqual(codes(text), set())
            self.assertTrue(any("K1: no quote" in line for line in cr.check(text)[1]))

    def test_origin_mark_lets_one_source_stand(self):
        text = edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1] (origin) Late")
        self.assertEqual(codes(text), set())

    def test_real_world_forms_pass(self):
        for old, new in (("| Harlow library fees |", "| Fees | Harlow library |"),
                         ("How sure: High.", "How sure: **High**."),
                         ("Depth: standard", "Depth: **standard**"),
                         ("## Answer", "## Answer:"),
                         ("https://library.harlow.example/fees", "<https://library.harlow.example/fees>"),
                         ('"no late fees from 1 July 2025"', '"$0/month"'),
                         ('"no late fees from 1 July 2025"', '"no late fees from 1 July 2025".'),
                         ('"no late fees from 1 July 2025"', "\u201eab 1. Juli 2025 keine Geb\u00fchren\u201c"),
                         ('"no late fees from 1 July 2025"', "\u00ab aucun frais depuis juillet 2025 \u00bb"),
                         ('"no late fees from 1 July 2025"', '"\u6bcf\u6708\u6536\u8d39\u56db\u5341\u4e5d\u5143"')):
            self.assertEqual(codes(edit(GOOD, old, new)), set(), new)

    def test_nothing_found_passes_only_with_low(self):
        text = ("# Q\n\nDepth: standard\n\n## Answer\n\nI could not find this.\n\nHow sure: Low. No source.\n\n"
                "## Key claims\n\n- None found: four searches, the maker's site and two forums.\n\nThe hole: any price at all.\n")
        self.assertEqual(codes(text), set())
        self.assertIn("R3", codes(edit(text, "How sure: Low.", "How sure: High.")))

    def test_high_without_a_strong_claim_warns(self):
        self.assertTrue(any("Medium fits better" in line for line in cr.check(QUICK)[1]))
        marked = edit(QUICK, "[S1] The pool", "[S1] (origin) The pool")
        self.assertEqual(cr.check(marked)[1], [])

    def test_a_broken_address_is_reported_and_does_not_crash(self):
        self.assertIn("R4", codes(edit(GOOD, "https://library.harlow.example/fees", "https://[bad/fees")))

    def test_quote_from_uncited_source_fails(self):
        self.assertIn("R3", codes(edit(GOOD, '| S1: "no late fees', '| S3: "no late fees')))

    def test_quote_too_short_or_too_long_fails(self):
        self.assertIn("R3", codes(edit(GOOD, '"no late fees from 1 July 2025"', '"no fees"')))
        long_quote = '"' + " ".join(["word"] * 26) + '"'
        self.assertIn("R3", codes(edit(GOOD, '"no late fees from 1 July 2025"', long_quote)))

    def test_quote_without_marks_fails(self):
        self.assertIn("R3", codes(edit(GOOD, '| S1: "no late fees from 1 July 2025"', "| S1: no late fees from 1 July 2025")))

    def test_unconfirmed_single_source_passes_but_not_with_high(self):
        text = edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1] (unconfirmed) Late")
        text = edit(text, "The minutes record the vote [S2].", "The minutes record a vote [S2].")
        self.assertEqual(codes(text), {"R6"})
        self.assertEqual(codes(edit(text, "How sure: High.", "How sure: Medium.")), set())

    def test_unconfirmed_without_a_quote_only_warns(self):
        text = edit(GOOD, '- K1 [S1][S2] Late fees ended on 1 July 2025. | S1: "no late fees from 1 July 2025"',
                    "- K1 [S1] (unconfirmed) Late fees ended on 1 July 2025.")
        text = edit(text, "How sure: High.", "How sure: Low.")
        self.assertEqual(codes(text), set())
        self.assertTrue(any("no quote" in line for line in cr.check(text)[1]))

    def test_unconfirmed_before_the_sources_fails(self):
        self.assertIn("R3", codes(edit(GOOD, "- K1 [S1][S2] Late", "- K1 (unconfirmed) [S1] Late")))

    def test_quick_needs_one_source_and_no_quote(self):
        self.assertEqual(codes(QUICK), set())
        self.assertIn("R3", codes(edit(QUICK, "- K1 [S1] The pool", "- K1 The pool")))

    def test_quick_quote_is_checked_when_given(self):
        self.assertEqual(codes(edit(QUICK, "on Sundays.", 'on Sundays. | S1: "Sunday 9 am to 6 pm"')), set())
        self.assertIn("R3", codes(edit(QUICK, "on Sundays.", 'on Sundays. | S1: "open Sundays"')))

    def test_three_sources_curly_quotes_and_spaces_pass(self):
        text = edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1] [S2] [S3] Late")
        text = edit(text, '"no late fees from 1 July 2025"', "\u201cno late fees from 1 July 2025\u201d")
        self.assertEqual(codes(text), set())

    def test_claim_text_may_hold_a_bar_and_quote_marks(self):
        text = edit(GOOD, "Late fees ended on 1 July 2025.", 'Late fees ("fines" | "charges") ended on 1 July 2025.')
        self.assertEqual(codes(text), set())


class R3SameSiteWarning(unittest.TestCase):
    def warn(self, text):
        problems, warnings, _ = cr.check(text)
        return problems, warnings

    def test_two_pages_on_one_site_warn_and_still_pass(self):
        text = edit(GOOD, "https://council.harlow.example/minutes/2025-06", "https://www.library.harlow.example/news")
        problems, warnings = self.warn(text)
        self.assertEqual(problems, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("K1", warnings[0])
        self.assertIn("harlow.example", warnings[0])

    def test_subdomains_of_one_owner_warn(self):
        problems, warnings = self.warn(GOOD.replace("https://council.harlow.example/minutes/2025-06",
                                                    "https://blog.harlow.example/x"))
        self.assertEqual(problems, [])
        self.assertEqual(len(warnings), 1)

    def test_different_sites_do_not_warn(self):
        text = edit(GOOD, "https://council.harlow.example/minutes/2025-06", "https://harlowcouncil.example/minutes")
        self.assertEqual(self.warn(text), ([], []))

    def test_country_second_level_names_are_different_sites(self):
        text = edit(GOOD, "https://library.harlow.example/fees", "https://library.co.uk/fees")
        text = edit(text, "https://council.harlow.example/minutes/2025-06", "https://council.co.uk/minutes")
        self.assertEqual(self.warn(text), ([], []))

    def test_files_and_pasted_text_do_not_warn(self):
        text = edit(GOOD, "https://library.harlow.example/fees", "file:docs/fees.pdf")
        text = edit(text, "https://council.harlow.example/minutes/2025-06", "file:docs/minutes.pdf")
        self.assertEqual(self.warn(text), ([], []))

    def test_site_of(self):
        self.assertEqual(cr.site_of("https://www.docs.site.example/a"), "site.example")
        self.assertEqual(cr.site_of("https://news.bbc.co.uk/a"), "bbc.co.uk")
        self.assertIsNone(cr.site_of("pasted:their notes"))


class R4SourceLines(unittest.TestCase):
    S2 = "- S2 | Council minutes, June 2025 | https://council.harlow.example/minutes/2025-06 | published 2025-06 | read 2026-12-23"

    def swap(self, new):
        return codes(edit(GOOD, self.S2, new))

    def test_no_sources_section_fails(self):
        self.assertIn("R4", codes(edit(GOOD, "## Sources", "## References")))

    def test_empty_sources_section_fails(self):
        self.assertIn("R4", codes(GOOD.split("## Sources")[0] + "## Sources\n"))

    def test_missing_url_fails(self):
        self.assertIn("R4", self.swap("- S2 | Council minutes, June 2025 | published 2025-06 | read 2026-12-23"))

    def test_bad_locators_fail(self):
        for locator in ("council minutes", "council.harlow.example/minutes", "ftp://council.harlow.example/m",
                        "https://", "https://council", "file:", "pasted:  ", "https://council.harlow.example/a b"):
            line = "- S2 | Council minutes | %s | published 2025-06 | read 2026-12-23" % locator
            self.assertIn("R4", self.swap(line), locator)

    def test_missing_read_date_fails(self):
        self.assertIn("R4", self.swap("- S2 | Council minutes | https://council.harlow.example/m | published 2025-06"))

    def test_bad_read_dates_fail(self):
        for read in ("read 2026-13-01", "read 2026-02-30", "read 23/12/2026", "read today", "2026-12-23",
                     "read 2026-12", "accessed 2026-12-23"):
            line = "- S2 | Council minutes | https://council.harlow.example/m | published 2025-06 | %s" % read
            self.assertIn("R4", self.swap(line), read)

    def test_bad_published_fails(self):
        for published in ("published 2025-13", "published last year", "2025-06", "published", "published 2025-02-30",
                          "published 25"):
            line = "- S2 | Council minutes | https://council.harlow.example/m | %s | read 2026-12-23" % published
            self.assertIn("R4", self.swap(line), published)

    def test_published_after_read_fails(self):
        for published in ("published 2027", "published 2027-01", "published 2026-12-24"):
            line = "- S2 | Council minutes | https://council.harlow.example/m | %s | read 2026-12-23" % published
            self.assertIn("R4", self.swap(line), published)

    def test_published_same_year_month_or_day_passes(self):
        for published in ("published 2026", "published 2026-12", "published 2026-12-23", "published undated",
                          "Published 2019", "published Undated"):
            line = "- S2 | Council minutes | https://council.harlow.example/m | %s | read 2026-12-23" % published
            self.assertEqual(self.swap(line), set(), published)

    def test_missing_title_fails(self):
        self.assertIn("R4", self.swap("- S2 |  | https://council.harlow.example/m | published 2025-06 | read 2026-12-23"))

    def test_duplicate_id_fails(self):
        self.assertIn("R4", codes(add(GOOD, self.S2.replace("council.", "other.") + "\n")))

    def test_same_url_twice_fails(self):
        text = edit(GOOD, "https://gazette.example/library-fees", "https://Library.harlow.example/fees/")
        self.assertIn("R4", codes(text))

    def test_unreadable_line_fails_instead_of_being_skipped(self):
        for line in ("* S4 | Page | https://a.example/p | published 2026 | read 2026-12-23",
                     "S4 | Page | https://a.example/p | published 2026 | read 2026-12-23",
                     "- [S4] Page, https://a.example/p, read 2026-12-23",
                     "| S4 | Page | https://a.example/p |",
                     "4. Page https://a.example/p",
                     "All read as summaries."):
            self.assertIn("R4", codes(add(GOOD, line + "\n")), line)

    def test_file_pasted_http_and_note_pass(self):
        for locator in ("file:docs/minutes 2025.pdf", "pasted:the letter they sent", "http://council.harlow.example/m",
                        "https://council.harlow.example/m?id=3#vote", "http://localhost:8000/doc"):
            line = "- S2 | Council minutes | %s | published 2025-06 | read 2026-12-23 | secondary | summary only" % locator
            self.assertEqual(self.swap(line), set(), locator)

    def test_blank_lines_between_sources_pass(self):
        self.assertEqual(codes(GOOD.replace("\n- S2 |", "\n\n- S2 |")), set())


class R5CitedAndListed(unittest.TestCase):
    def test_cited_but_not_listed_fails(self):
        self.assertIn("R5", codes(edit(GOOD, "The policy page gives the date [S1].", "The policy page gives the date [S9].")))

    def test_key_claim_citing_unlisted_source_fails(self):
        self.assertIn("R5", codes(edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1][S8] Late")))

    def test_listed_but_never_cited_fails(self):
        self.assertIn("R5", codes(add(GOOD, "- S4 | Extra | https://extra.example/p | published 2026 | read 2026-12-23\n")))

    def test_citation_only_inside_sources_section_does_not_count(self):
        text = add(GOOD, "- S4 | Extra, see also [S4] | https://extra.example/p | published 2026 | read 2026-12-23\n")
        self.assertIn("R5", codes(text))

    def test_citation_only_inside_code_fence_does_not_count(self):
        text = add(GOOD, "- S4 | Extra | https://extra.example/p | published 2026 | read 2026-12-23\n")
        text = edit(text, "## Not checked\n", "## Not checked\n\n```\nsee [S4]\n```\n")
        self.assertIn("R5", codes(text))

    def test_grouped_citations_fail(self):
        for cite in ("[S1, S2]", "[S1,S2]", "[S1-S3]", "[S1 S2]", "[S1; S2]", "[S1\u2013S3]", "[S1-3]"):
            text = edit(GOOD, "The policy page gives the date [S1].", "The policy page gives the date %s." % cite)
            self.assertIn("R5", codes(text), cite)

    def test_cited_only_in_key_claims_passes(self):
        self.assertEqual(codes(edit(GOOD, "The minutes record the vote [S2].", "The minutes record the vote.")), set())

    def test_cited_only_in_evidence_passes(self):
        text = add(GOOD, "- S4 | Extra | https://extra.example/p | published 2026 | read 2026-12-23\n")
        text = edit(text, "The minutes record the vote [S2].", "The minutes record the vote [S2][S4].")
        self.assertEqual(codes(text), set())

    def test_other_brackets_are_left_alone(self):
        text = edit(GOOD, "Whether branch kiosks", "[1] [K1] [draft] [see S1] Whether branch kiosks")
        self.assertEqual(codes(text), set())


class R6HighNeedsConfirmation(unittest.TestCase):
    def test_high_with_unconfirmed_fails(self):
        text = edit(GOOD, "- K2 [S1][S3] Lost", "- K2 [S1][S3] (unconfirmed) Lost")
        self.assertEqual(codes(text), {"R6"})

    def test_medium_and_low_with_unconfirmed_pass(self):
        text = edit(GOOD, "- K2 [S1][S3] Lost", "- K2 [S1][S3] (Unconfirmed) Lost")
        for word in ("Medium", "Low"):
            self.assertEqual(codes(edit(text, "How sure: High.", "How sure: %s." % word)), set(), word)

    def test_the_word_in_claim_text_is_not_a_mark(self):
        text = edit(GOOD, "Lost items are billed", "Lost items, by an unconfirmed (unconfirmed) report, are billed")
        self.assertEqual(codes(text), set())


class R7Caps(unittest.TestCase):
    def padded(self, depth, extra_sources=0, extra_claims=0, extra_words=0):
        text = edit(GOOD, "Depth: standard", "Depth: " + depth)
        more = sources(extra_sources, start=4)
        cites = "".join("[S%d]" % n for n in range(4, 4 + extra_sources))
        claims = "".join('- K%d [S1][S2] Another claim. | S1: "no late fees from 1 July 2025"\n' % n
                         for n in range(3, 3 + extra_claims))
        text = edit(text, "\n## Evidence\n", claims + "\n## Evidence\n\nAlso " + cites + " "
                    + " ".join(["word"] * extra_words) + "\n")
        return add(text, more)

    def test_source_cap(self):
        for depth, cap in (("standard", 12), ("deep", 25)):
            self.assertEqual(codes(self.padded(depth, extra_sources=cap - 3)), set(), depth)
            self.assertEqual(codes(self.padded(depth, extra_sources=cap - 2)), {"R7"}, depth)

    def test_quick_source_cap(self):
        base = add(edit(QUICK, "9 am.\n", "9 am [S2][S3][S4][S5].\n"), sources(4, start=2))
        self.assertEqual(codes(base), set())
        over = add(edit(base, "[S5].", "[S5][S6]."), sources(1, start=6))
        self.assertEqual(codes(over), {"R7"})

    def test_key_claim_cap(self):
        for depth, cap in (("standard", 6), ("deep", 10)):
            self.assertEqual(codes(self.padded(depth, extra_claims=cap - 2)), set(), depth)
            self.assertEqual(codes(self.padded(depth, extra_claims=cap - 1)), {"R7"}, depth)

    def test_quick_key_claim_cap(self):
        three = edit(QUICK, "\n## Sources", "- K2 [S1] Second.\n- K3 [S1] Third.\n\n## Sources")
        self.assertEqual(codes(three), set())
        self.assertEqual(codes(edit(three, "- K3 [S1] Third.\n", "- K3 [S1] Third.\n- K4 [S1] Fourth.\n")), {"R7"})

    def test_body_word_cap(self):
        for depth, cap in (("standard", 800), ("deep", 2000)):
            used = cr.count_words(self.padded(depth).split("## Sources")[0])
            self.assertEqual(codes(self.padded(depth, extra_words=cap - used)), set(), depth)
            self.assertEqual(codes(self.padded(depth, extra_words=cap - used + 1)), {"R7"}, depth)

    def test_quick_body_word_cap(self):
        used = cr.count_words(QUICK.split("## Sources")[0])
        notes = "\n## Notes\n\n%s\n\n## Sources"
        at_cap = edit(QUICK, "\n## Sources", notes % " ".join(["word"] * (250 - used - 1)))
        self.assertEqual(codes(at_cap), set())
        over = edit(QUICK, "\n## Sources", notes % " ".join(["word"] * (250 - used)))
        self.assertEqual(codes(over), {"R7"})

    def test_words_in_sources_section_are_not_counted(self):
        long_note = " | " + " ".join(["note"] * 900)
        self.assertEqual(codes(edit(GOOD, "| read 2026-12-23 | primary", "| read 2026-12-23" + long_note)), set())

    def test_count_words(self):
        self.assertEqual(cr.count_words("- one | two -- [S1] 3 \u2014 ..."), 4)


class R8SavedPages(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def save(self, name, content, binary=False):
        with open(os.path.join(self.dir.name, name), "wb" if binary else "w", **({} if binary else {"encoding": "utf-8"})) as handle:
            handle.write(content)

    def test_quote_found_in_text_page(self):
        self.save("S1.txt", "Notice.\nThere are NO late   fees\nfrom 1 July 2025 at any branch.")
        problems, _, summary = cr.check(GOOD, self.dir.name)
        self.assertEqual(problems, [])
        self.assertIn("1 of 2 quotes found in saved pages (1 not saved)", summary)

    def test_quote_found_in_html_through_tags_and_entities(self):
        self.save("S1.html", "<html><style>p{}</style><p>There are <b>no late fees</b> from&nbsp;1 July 2025.</p></html>")
        self.save("S3.htm", "<p>Lost items are billed at <a href='x'>replacement cost</a>.</p>")
        problems, _, summary = cr.check(GOOD, self.dir.name)
        self.assertEqual(problems, [])
        self.assertIn("2 of 2 quotes found", summary)

    def test_curly_marks_match_straight_ones(self):
        self.save("S1.md", "The library\u2019s rule: no late fees from 1 July 2025.")
        text = edit(GOOD, '"no late fees from 1 July 2025"', '"library\'s rule: no late fees from 1 July 2025"')
        self.assertEqual(codes(text, self.dir.name), set())

    def test_quote_not_in_page_fails(self):
        self.save("S1.txt", "Late fees continue until further notice.")
        self.assertEqual(codes(GOOD, self.dir.name), {"R8"})

    def test_quote_only_inside_a_script_fails(self):
        self.save("S1.html", "<script>var t='no late fees from 1 July 2025';</script><p>Fees apply.</p>")
        self.assertEqual(codes(GOOD, self.dir.name), {"R8"})

    def test_quote_split_across_the_page_fails(self):
        self.save("S1.txt", "no late fees for members. Other rules apply from 1 July 2025.")
        self.assertEqual(codes(GOOD, self.dir.name), {"R8"})

    def test_binary_page_fails(self):
        self.save("S1.txt", b"%PDF\x00\x01 no late fees from 1 July 2025", binary=True)
        self.assertEqual(codes(GOOD, self.dir.name), {"R8"})

    def test_no_saved_pages_passes_and_says_so(self):
        problems, _, summary = cr.check(GOOD, self.dir.name)
        self.assertEqual(problems, [])
        self.assertIn("0 of 2 quotes found in saved pages (2 not saved)", summary)

    def test_without_pages_option_nothing_is_said_about_pages(self):
        self.assertNotIn("saved pages", cr.check(GOOD)[2])


class R9TheHole(unittest.TestCase):
    LINE = "The hole: whether the mobile library follows the same rule."
    UNCONFIRMED = edit(edit(GOOD, "- K2 [S1][S3] Lost", "- K2 [S1][S3] (unconfirmed) Lost"), "How sure: High.",
                       "How sure: Medium.")

    def swap(self, new, text=GOOD):
        return codes(edit(text, self.LINE, new))

    def test_no_hole_fails(self):
        self.assertEqual(self.swap(""), {"R9"})

    def test_hole_that_is_not_the_last_line_fails(self):
        moved = edit(edit(GOOD, "\n" + self.LINE + "\n", ""), "\n## Key claims", "\n" + self.LINE + "\n\n## Key claims")
        self.assertEqual(codes(moved), {"R9"})
        self.assertIn("must be the last line", cr.check(moved)[0][0])
        self.assertIn("R9", codes(GOOD + "\nHope this helps.\n"))

    def test_hole_split_over_two_lines_fails(self):
        self.assertIn("R9", self.swap("The hole: whether the mobile library\nfollows the same rule."))

    def test_empty_hole_fails(self):
        for line in ("The hole:", "The hole: ...", "**The hole:**"):
            self.assertEqual(self.swap(line), {"R9"}, line)

    def test_length(self):
        self.assertEqual(self.swap("The hole: " + "word " * cr.HOLE_WORDS), set())
        self.assertEqual(self.swap("The hole: " + "word " * (cr.HOLE_WORDS + 1)), {"R9"})

    def test_none_that_matters_passes(self):
        for line in ("The hole: none that matters.", "The hole: None that matters", "The hole: none."):
            self.assertEqual(self.swap(line), set(), line)

    def test_none_with_an_unconfirmed_key_claim_fails(self):
        self.assertEqual(codes(self.UNCONFIRMED), set())
        for line in ("The hole: none that matters.", "**The hole:** None."):
            self.assertEqual(self.swap(line, self.UNCONFIRMED), {"R9"}, line)

    def test_none_when_nothing_was_found_fails(self):
        text = ("# Q\n\nDepth: standard\n\n## Answer\n\nI could not find this.\n\nHow sure: Low. No source.\n\n"
                "## Key claims\n\n- None found: four searches.\n\nThe hole: none that matters.\n")
        self.assertEqual(codes(text), {"R9"})

    def test_a_gap_that_starts_with_none_is_a_gap(self):
        for line in ("The hole: none of the branches says when kiosks change.", "The hole: none that matters to adults, "
                     "but the rule for children is missing."):
            self.assertEqual(self.swap(line, self.UNCONFIRMED), set(), line)

    def test_real_world_forms_pass(self):
        for line in ("**The hole:** the mobile library.", "**The hole**: the mobile library.", "- The hole: the mobile library.",
                     "the hole: the mobile library.", "The hole: \u79fb\u52d5\u56f3\u66f8\u9928\u306e\u898f\u5247\u3002", self.LINE + "\n\n  "):
            self.assertEqual(self.swap(line), set(), line)

    def test_a_source_cited_in_the_hole_must_be_listed(self):
        self.assertEqual(self.swap("The hole: the council page [S2] gives no reason."), set())
        self.assertEqual(self.swap("The hole: the council page [S9] gives no reason."), {"R5"})


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, text, name="report.md", binary=False):
        path = os.path.join(self.dir.name, name)
        with open(path, "wb") as handle:
            handle.write(text if binary else text.encode("utf-8"))
        return path

    def test_pass_exits_zero_and_says_form_only(self):
        code, out, _ = run([self.write(GOOD)])
        self.assertEqual(code, 0)
        self.assertIn("CHECK: PASS (standard", out)
        self.assertIn("Form only", out)

    def test_fail_exits_one_and_names_each_problem(self):
        text = edit(edit(GOOD, "- K1 [S1][S2] Late", "- K1 [S1] Late"), "How sure: High.", "Sure.")
        code, out, _ = run([self.write(text)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL R3 K1", out)
        self.assertIn("FAIL R2", out)
        self.assertIn("CHECK: FAIL (2 problems", out)
        self.assertNotIn("PASS", out)

    def test_warning_exits_zero_and_is_printed(self):
        text = edit(GOOD, "https://council.harlow.example/minutes/2025-06", "https://library.harlow.example/news")
        code, out, _ = run([self.write(text)])
        self.assertEqual(code, 0)
        self.assertIn("WARN K1", out)
        self.assertIn("1 warning", out)

    def test_reads_stdin(self):
        self.assertEqual(run([], stdin=GOOD)[0], 0)
        self.assertEqual(run(["-"], stdin=GOOD)[0], 0)
        self.assertEqual(run(["-"], stdin=edit(GOOD, "Depth: standard\n", ""))[0], 1)

    def test_missing_empty_and_binary_reports_exit_three(self):
        self.assertEqual(run([os.path.join(self.dir.name, "nope.md")])[0], 3)
        self.assertEqual(run([self.write("  \n\n")])[0], 3)
        self.assertEqual(run([self.write(b"\x00\x01\x02", binary=True)])[0], 3)
        self.assertEqual(run([self.write(b"\xff\xfe caf\xe9", binary=True)])[0], 3)
        self.assertEqual(run([], stdin="")[0], 3)

    def test_byte_order_mark_and_windows_line_ends_pass(self):
        text = edit(GOOD, "# Does the Harlow library charge late fees?\n\n", "")
        self.assertEqual(run([self.write(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"), binary=True)])[0], 0)

    def test_usage_errors_exit_two(self):
        self.assertEqual(run(["--nope"])[0], 2)
        self.assertEqual(run([self.write(GOOD), "--pages", os.path.join(self.dir.name, "missing")])[0], 2)
        self.assertEqual(run(["a.md", "b.md"])[0], 2)

    def test_help_exits_zero_and_lists_the_rules(self):
        code, out, _ = run(["--help"])
        self.assertEqual(code, 0)
        for word in ("R1", "R8", "R9", "--pages", "Exit codes", "A helper, not a judge"):
            self.assertIn(word, out)

    def test_pages_option_runs(self):
        with open(os.path.join(self.dir.name, "S1.txt"), "w", encoding="utf-8") as handle:
            handle.write("Something else entirely.")
        code, out, _ = run([self.write(GOOD), "--pages", self.dir.name])
        self.assertEqual(code, 1)
        self.assertIn("FAIL R8 K1", out)

    def test_a_plain_agent_answer_fails_loudly_not_silently(self):
        plain = "Here is what I found.\n\nLoafline is cheaper [1].\n\nSources:\n1. https://a.example/p\n"
        code, out, _ = run([self.write(plain)])
        self.assertEqual(code, 1)
        for rule in ("R1", "R2", "R3", "R4", "R9"):
            self.assertIn("FAIL " + rule, out)


class CapsMatchTheDocs(unittest.TestCase):
    """The numbers in the script, its help and the skill text must be the same numbers."""

    def test_help_table_matches_caps(self):
        doc = cr.__doc__
        for label, key in (("sources listed", "sources"), ("key claims", "claims"), ("sources per key claim", "per_claim"),
                           ("words in `## Answer`", "answer"), ("words above Sources", "body")):
            row = next(line for line in doc.splitlines() if line.strip().startswith(label))
            got = [int(n) for n in row.replace(label, "").split()]
            self.assertEqual(got, [cr.CAPS[d][key] for d in ("quick", "standard", "deep")], label)

    def test_skill_text_states_the_same_caps(self):
        with open(os.path.join(ROOT, "skills", "research", "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        rows = {line.split("|")[1].strip(): [cell.strip() for cell in line.split("|")[2:5]]
                for line in skill.splitlines() if line.startswith("|") and line.count("|") >= 5}
        for label, key in (("Sources opened", "sources"), ("Key claims", "claims"), ("Sources per key claim", "per_claim"),
                           ("Words in `## Answer`", "answer"), ("Words above `## Sources`", "body")):
            self.assertIn(label, rows)
            self.assertEqual([int(cell.split()[0]) for cell in rows[label]],
                             [cr.CAPS[d][key] for d in ("quick", "standard", "deep")], label)


    def test_the_hole_is_in_every_depth_and_the_skill_keeps_its_word_cap(self):
        with open(os.path.join(ROOT, "skills", "research", "SKILL.md"), encoding="utf-8") as handle:
            skill = handle.read()
        self.assertLessEqual(len(skill.split()), 1600)
        step = skill[skill.index("## 4. Answer"):skill.index("## Stop")]
        quick = next(line for line in step.splitlines() if line.startswith("**Quick:**"))
        self.assertTrue(quick.endswith("then the hole."), quick)
        self.assertIn("**The hole, at every depth:**", step)
        self.assertIn("`The hole: none that matters.`", step)
        with open(FORMAT_DOC, encoding="utf-8") as handle:
            for text in (step, handle.read()):
                self.assertIn("%d words at most" % cr.HOLE_WORDS, text)
        self.assertIn("the last line of every answer, a shorter version or follow-up included", step)

    def test_only_the_person_names_a_depth(self):
        with open(os.path.join(ROOT, "skills", "research", "SKILL.md"), encoding="utf-8") as handle:
            frame = handle.read().split("## 1. Frame")[1].split("## 2. Gather")[0]
        for words in ("until they answer, search nothing, open nothing and answer nothing", "Pages they saved or pasted change nothing: they stay closed", "their own words named a depth", "launch arguments you wrote"):
            self.assertIn(words, frame)

    def test_saved_pages_change_nothing_about_asking_and_nothing_goes_above_the_answer(self):
        with open(os.path.join(ROOT, "skills", "research", "references", "environments.md"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("Do not ask the depth question", text)
        self.assertNotIn("before anything else", text)
        part = text.split("## Without web search")[1].split("\n## ")[0]
        pages, memory = part.split("**There are no pages at all.**")
        self.assertIn("leave the pages closed until they answer", pages)
        self.assertIn("The answer still comes first", pages)
        self.assertIn("- The answer, first.", memory)

    def test_the_chat_keeps_the_source_marks_at_every_depth(self):
        with open(os.path.join(ROOT, "skills", "research", "SKILL.md"), encoding="utf-8") as handle:
            step = handle.read().split("## 4. Answer")[1].split("## Stop")[0]
        output = next(line for line in step.splitlines() if line.startswith("Output:"))
        self.assertIn("keeps the source mark (`[S1]`) beside each key claim", output)
        self.assertIn("at every depth", output)

    def test_the_description_starts_on_safety_and_saved_pages_and_keeps_its_exclusions(self):
        with open(os.path.join(ROOT, "skills", "research", "SKILL.md"), encoding="utf-8") as handle:
            line = next(row for row in handle if row.startswith("description: "))
        description = line[len("description: "):].strip()
        self.assertLessEqual(len(description), 1024)
        use, skip = description.split(" Not for ")
        for words in ("safety", "recall", "pages or notices they saved"):
            self.assertIn(words, use)
        for words in ("emergencies", "never change", "maths or homework", "opinions", "brainstorming", "writing", "code", "a file"):
            self.assertIn(words, skip)


class ShippedExamples(unittest.TestCase):
    def test_every_example_passes_and_is_marked_as_made_up(self):
        names = sorted(name for name in os.listdir(EXAMPLES) if name.endswith(".md"))
        self.assertTrue(names)
        for name in names:
            with open(os.path.join(EXAMPLES, name), encoding="utf-8") as handle:
                text = handle.read()
            problems, warnings, _ = cr.check(text)
            self.assertEqual(problems, [], name)
            self.assertEqual(warnings, [], name)
            self.assertIn("ILLUSTRATION ONLY", text.split("## Answer")[0], name)
            self.assertNotIn("\u2014", text, name)

    def test_example_sources_use_reserved_names_only(self):
        for name in os.listdir(EXAMPLES):
            if not name.endswith(".md"):
                continue
            with open(os.path.join(EXAMPLES, name), encoding="utf-8") as handle:
                _, sections = cr.split_sections(handle.read())
            listed = cr.parse_sources(cr.find_section(sections, "sources"), [])
            for sid, entry in listed.items():
                host = cr.urlsplit(entry["locator"]).hostname or ""
                self.assertTrue(host.endswith(".example"), "%s %s" % (name, sid))

    def test_filled_example_in_the_format_reference_passes(self):
        with open(FORMAT_DOC, encoding="utf-8") as handle:
            doc = handle.read()
        blocks = doc.split("````")
        self.assertGreaterEqual(len(blocks), 3, "the filled example sits in a ```` block")
        example = blocks[1].split("\n", 1)[1]
        self.assertEqual(cr.check(example)[0], [])
        self.assertIn("made up", doc.lower())


if __name__ == "__main__":
    unittest.main()
