"""Tests for skills/my-voice/scripts/check_draft.py. Run from the repo root:

    python3 -I -B -m unittest discover -s tests/my_voice -p 'test_*.py'
"""
import importlib.util
import io
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "skills", "my-voice", "scripts", "check_draft.py")
EXAMPLE = os.path.join(ROOT, "examples", "sam-rivera")



def read_doc(*parts):
    with open(os.path.join(ROOT, "skills", "my-voice", *parts), encoding="utf-8") as handle:
        return handle.read()


spec = importlib.util.spec_from_file_location("check_draft", SCRIPT)
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)

PROFILE = """# Voice profile
## Rules
```rules
banned_chars = \u2014 !
banned_phrases = I hope this finds you well
emoji = never
bullets = never
contractions = always
mean_sentence_words = 4-14
max_words.email = 40
greeting.email = Hi {name},
greeting.text = none
signoff.email = Thanks,
signoff.text = none
ask.email = ask   # not checked
```
"""
GOOD = "Hi Dana,\n\nCan we move Thursday to 3? I'll send the numbers tonight.\n\nThanks,\nSam\n"


def run(argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cd.sys.stdin
    cd.sys.stdin = io.StringIO(stdin)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = cd.main(argv)
    finally:
        cd.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


class ParseRules(unittest.TestCase):
    def test_reads_keys_and_strips_comments(self):
        rules = cd.parse_rules(PROFILE)
        self.assertEqual(rules["ask.email"], "ask")
        self.assertEqual(rules["max_words.email"], "40")

    def test_missing_block_is_an_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.parse_rules("# Voice profile\nno rules here\n")

    def test_line_without_equals_is_an_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.parse_rules("```rules\nemoji never\n```\n")

    def test_kind_rule_beats_general_rule(self):
        rules = {"max_words": "100", "max_words.text": "10"}
        self.assertEqual(cd.rule_for(rules, "max_words", "text"), "10")
        self.assertEqual(cd.rule_for(rules, "max_words", "email"), "100")


class Check(unittest.TestCase):
    def setUp(self):
        self.rules = cd.parse_rules(PROFILE)

    def problems(self, text, kind="email"):
        return cd.check(self.rules, kind, text)

    def assertBroken(self, rule, text, kind="email"):
        found = self.problems(text, kind)
        self.assertTrue(any(p.startswith(rule + ":") for p in found), found)

    def test_good_draft_is_clean(self):
        self.assertEqual(self.problems(GOOD), [])

    def test_banned_character(self):
        self.assertBroken("banned_chars", GOOD.replace("tonight.", "tonight!"))

    def test_em_dash(self):
        self.assertBroken("banned_chars", GOOD.replace("to 3?", "to 3 \u2014 ok?"))

    def test_banned_phrase_ignores_case(self):
        self.assertBroken("banned_phrases", GOOD.replace("Can we", "i hope this finds you well. Can we"))

    def test_emoji(self):
        self.assertBroken("emoji", GOOD.replace("tonight.", "tonight \U0001F600."))

    def test_bullets(self):
        self.assertBroken("bullets", GOOD.replace("Can we", "- one thing\n- two things\nCan we"))

    def test_written_out_form_when_contractions_always(self):
        self.assertBroken("contractions", GOOD.replace("I'll", "I will"))

    def test_contraction_when_never(self):
        rules = dict(self.rules, contractions="never")
        found = cd.check(rules, "email", GOOD)
        self.assertTrue(any(p.startswith("contractions:") for p in found), found)

    def test_curly_apostrophe_counts_as_contraction(self):
        rules = dict(self.rules, contractions="never")
        found = cd.check(rules, "email", GOOD.replace("I'll", "I\u2019ll"))
        self.assertTrue(any(p.startswith("contractions:") for p in found), found)

    def test_too_long(self):
        self.assertBroken("max_words", GOOD.replace("Can we", "Can we " + "really " * 40))

    def test_sentence_length_band(self):
        long = "Hi Dana,\n\n" + " ".join([" ".join(["word"] * 30) + "."] * 4) + "\n\nThanks,\nSam\n"
        self.assertBroken("mean_sentence_words", long)

    def test_wrong_greeting(self):
        self.assertBroken("greeting", GOOD.replace("Hi Dana,", "Dear Dana,"))

    def test_missing_signoff(self):
        self.assertBroken("signoff", GOOD.replace("Thanks,\n", ""))

    def test_greeting_none_for_texts(self):
        self.assertBroken("greeting", "Hey Dana, running late", kind="text")
        self.assertEqual(self.problems("running 10 late, grab a table", kind="text"), [])

    def test_signoff_none_for_texts(self):
        self.assertBroken("signoff", "running late\nThanks,", kind="text")

    def test_unknown_kind_uses_general_rules_only(self):
        found = self.problems("See you at 3. I'll bring the keys.", kind="post")
        self.assertEqual(found, [])

    def test_bad_number_is_a_profile_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.check({"max_words": "short"}, "email", GOOD)


class SlippedPast(unittest.TestCase):
    """Rules that a draft once slipped past, one test each."""

    def setUp(self):
        self.rules = cd.parse_rules(PROFILE)

    def broken(self, rule, text, kind="email", rules=None):
        found = cd.check(rules or self.rules, kind, text)
        return any(p.startswith(rule + ":") for p in found)

    # B1 strict parsing
    def test_unknown_rule_name_is_an_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.parse_rules("```rules\nbanned_phrase = just\n```\n")

    def test_unknown_value_is_an_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.parse_rules("```rules\nemoji = sometimes\n```\n")

    def test_value_case_is_normalised(self):
        self.assertEqual(cd.parse_rules("```rules\nemoji = Never\n```\n")["emoji"], "never")

    def test_empty_block_is_an_error(self):
        with self.assertRaises(cd.ProfileError):
            cd.parse_rules("```rules\n# nothing\n```\n")

    def test_kind_case_is_normalised(self):
        self.assertTrue(self.broken("greeting", GOOD.replace("Hi Dana,", "Dear Dana,"), kind="Email"))

    def test_kind_without_rules_gets_a_note(self):
        self.assertIn("no rules specific to kind 'dm'", cd.kind_note(self.rules, "dm"))
        self.assertIsNone(cd.kind_note(self.rules, "text"))

    def test_windows_line_endings(self):
        rules = cd.parse_rules(PROFILE.replace("\n", "\r\n"))
        self.assertEqual(rules["emoji"], "never")
        self.assertEqual(cd.check(rules, "email", GOOD.replace("\n", "\r\n")), [])

    # B2
    def test_signoff_none_sees_thanks_above_the_name(self):
        self.assertTrue(self.broken("signoff", "running late\nThanks,\nSam", kind="text"))

    def test_one_word_thanks_text_is_not_a_signoff(self):
        self.assertFalse(self.broken("signoff", "thanks", kind="text"))

    # B3
    def test_semicolon_can_be_banned(self):
        rules = cd.parse_rules("```rules\nbanned_chars = ; !\n```\n")
        self.assertTrue(self.broken("banned_chars", "10 late; grab a table", rules=rules))

    # B4
    def test_short_text_skips_the_sentence_band(self):
        self.assertEqual(cd.check(self.rules, "text", "on my way"), [])

    # B6 wrong passes
    def test_more_emoji(self):
        for mark in ("\u2b50", "\u25b6\ufe0f", "1\ufe0f\u20e3"):
            self.assertTrue(self.broken("emoji", GOOD.replace("tonight.", "tonight " + mark + ".")), mark)

    def test_en_dash_bullets(self):
        self.assertTrue(self.broken("bullets", GOOD.replace("Can we", "\u2013 one thing\n\u2013 two things\nCan we")))

    def test_phrase_with_curly_apostrophe(self):
        rules = cd.parse_rules("```rules\nbanned_phrases = don't hesitate\n```\n")
        self.assertTrue(self.broken("banned_phrases", "Please don\u2019t hesitate to ask.", rules=rules))

    def test_phrase_split_across_lines(self):
        self.assertTrue(self.broken("banned_phrases", GOOD.replace("Can we", "I hope this\nfinds you well. Can we")))

    def test_he_is_under_always(self):
        self.assertTrue(self.broken("contractions", GOOD.replace("I'll send", "He is sending")))

    # B7 wrong fails
    def test_hi_res_is_not_a_greeting(self):
        self.assertFalse(self.broken("greeting", "Hi-res photos attached, have a look", kind="text"))

    def test_clause_final_i_am_is_fine(self):
        self.assertFalse(self.broken("contractions", GOOD.replace("tonight.", "tonight, as tired as I am.")))

    def test_have_as_main_verb_is_fine(self):
        self.assertFalse(self.broken("contractions", GOOD.replace("tonight.", "tonight so you have them.")))

    def test_dash_name_is_not_a_bullet(self):
        self.assertFalse(self.broken("bullets", GOOD.replace("Sam\n", "- Sam\n")))

    def test_banned_word_inside_another_word(self):
        rules = cd.parse_rules("```rules\nbanned_phrases = just\n```\n")
        self.assertFalse(self.broken("banned_phrases", "I'll adjust the numbers.", rules=rules))
        self.assertTrue(self.broken("banned_phrases", "I just sent it.", rules=rules))

    def test_three_line_signature(self):
        self.assertFalse(self.broken("signoff", GOOD + "Sam Rivera\nNorth Clinic\n"))

    # grade 2: regressions from the grade-1 fixes
    def test_trailing_list_is_still_bullets(self):
        self.assertTrue(self.broken("bullets", GOOD + "- milk\n- eggs\n"))

    def test_clause_final_negative_still_counts(self):
        self.assertTrue(self.broken("contractions", GOOD.replace("tonight.", "tonight. No, they do not.")))

    def test_thanks_then_a_sentence_is_not_a_signoff(self):
        self.assertFalse(self.broken("signoff", "Thanks!\nSee you at 3.", kind="text"))

    def test_thanks_and_name_on_one_line_is_a_signoff(self):
        self.assertTrue(self.broken("signoff", "running late\nThanks, Sam", kind="text"))

    # B8
    def test_non_english_draft_has_words(self):
        self.assertGreater(len(cd.words("\u041f\u0440\u0438\u0432\u0435\u0442, \u0443\u0432\u0438\u0434\u0438\u043c\u0441\u044f \u0432 \u0442\u0440\u0438.")), 3)


class SlippedPastFamilies(unittest.TestCase):
    """Each fault has the reported case, at least two more of the same family, and at least two
    inputs that must still behave as before. The classes below keep to that too."""

    def setUp(self):
        self.rules = cd.parse_rules(PROFILE)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def rules_of(self, *lines):
        return cd.parse_rules("```rules\n" + "\n".join(lines) + "\n```\n")

    def broken(self, rule, text, rules=None, kind="email"):
        found = cd.check(rules or self.rules, kind, text)
        return any(p.startswith(rule + ":") for p in found)

    def cli(self, profile_text, draft, kind="email"):
        path = os.path.join(self.dir.name, "profile.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(profile_text)
        return run(["check", "--profile", path, "--kind", kind], stdin=draft)

    # hole 4: phrases made of punctuation
    def test_h4_reported_double_exclamation(self):
        self.assertTrue(self.broken("banned_phrases", "wow!! nice", self.rules_of("banned_phrases = !!")))

    def test_h4_variants_punctuation_at_either_edge(self):
        for phrase, text in (("...", "wait...what"), (":)", "ok :)"), (":)", "ok:) then"),
                             ("?!", "really?!"), ("--", "wait--no"), ("#blessed", "feeling #blessed today"),
                             ("asap!", "Need it ASAP!"), ("no worries!", "no worries!!"),
                             ("!!", "wow!!!"), ("(sic)", "their words (sic) stand"),
                             ("...", "wait\u2026 what"), ("c#", "I write C# daily")):
            with self.subTest(phrase=phrase, text=text):
                self.assertTrue(self.broken("banned_phrases", text, self.rules_of("banned_phrases = " + phrase)))

    def test_h4_must_still_respect_word_edges(self):
        for phrase, text in (("just", "I'll adjust the numbers."), ("!!", "wow! nice!"),
                             ("#blessed", "the #blessedness of it"), ("circle back", "we circle backwards"),
                             ("asap!", "the asaps! are in"), (":)", "see (: there"),
                             ("touch base", "retouch base coat")):
            with self.subTest(phrase=phrase, text=text):
                self.assertFalse(self.broken("banned_phrases", text, self.rules_of("banned_phrases = " + phrase)))
        self.assertTrue(self.broken("banned_phrases", "I just sent it.", self.rules_of("banned_phrases = just")))

    # hole 5: `#` is a character people ban, not only a comment mark
    def test_h5_reported_hash_in_banned_chars(self):
        rules = self.rules_of("banned_chars = ! #")
        self.assertEqual(rules["banned_chars"].split(), ["!", "#"])
        found = cd.check(rules, "email", "we're #1")
        self.assertEqual(found, ["banned_chars: '#' appears 1 time(s)"])

    def test_h5_variants_hash_kept_wherever_it_is_text(self):
        for lines, text, rule in ((["banned_chars = #"], "we're #1", "banned_chars"),
                                  (["banned_chars = # !"], "we're #1", "banned_chars"),
                                  (["banned_chars.text = # ;"], "we're #1", "banned_chars"),
                                  (["banned_phrases = #blessed ; circle back"], "so #blessed", "banned_phrases"),
                                  (["banned_phrases = circle back ; #blessed"], "so #blessed", "banned_phrases"),
                                  (["greeting.text = #team,"], "hello all", "greeting")):
            with self.subTest(lines=lines):
                self.assertTrue(self.broken(rule, text, self.rules_of(*lines), kind="text"))

    def test_h5_variants_a_comment_on_a_text_line_is_an_error_not_a_silent_drop(self):
        for line in ("banned_chars = ! # no shouting", "banned_chars = \u2014 !   # confirmed",
                     "banned_phrases = circle back # jargon", "banned_phrases = circle back   # jargon",
                     "greeting.email = Hi {name}, # usual", "signoff.email = Thanks,  #",
                     "banned_chars = -- !!"):
            with self.subTest(line=line):
                with self.assertRaises(cd.ProfileError) as caught:
                    self.rules_of(line)
                self.assertIn("rules line 1", str(caught.exception))

    def test_h5_must_still_strip_real_comments(self):
        rules = self.rules_of("# a whole-line comment", "  # an indented one", "emoji = never # confirmed",
                              "max_words.email = 40   # measured", "ask.email = ask\t# not checked",
                              "contractions = usually   # 9 contracted, 3 written out",
                              "mean_sentence_words = 8-16   # measured mean 11.2",
                              "banned_chars = \u2014 ! ;", "kinds = email ; text  # the two I write")
        self.assertEqual(rules, {"emoji": "never", "max_words.email": "40", "ask.email": "ask",
                                 "contractions": "usually", "mean_sentence_words": "8-16",
                                 "banned_chars": "\u2014 ! ;", "kinds": "email ; text"})
        self.assertEqual(cd.parse_rules(PROFILE)["ask.email"], "ask")

    # hole 6: a draft without letters is a draft, and an empty one is not a bad profile
    def test_h6_reported_emoji_only_draft_is_checked(self):
        code, out, err = self.cli(PROFILE, "\U0001F44D", kind="text")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("emoji: never", out)

    def test_h6_variants_drafts_without_letters(self):
        relaxed = "```rules\nemoji = ok\nbanned_chars = !\nmax_words.text = 30\n```\n"
        for draft, code in (("\U0001F44D", 0), ("\U0001F64F\U0001F64F", 0), ("\u2026", 0), ("?", 0),
                            ("123", 0), ("!!!", 1)):
            with self.subTest(draft=draft):
                self.assertEqual(self.cli(relaxed, draft, kind="text")[0], code)

    def test_h6_variants_unusable_drafts_exit_three(self):
        for draft in ("", "   \n\t\n", "\u200b\ufeff\n", "\u00a0"):
            with self.subTest(draft=repr(draft)):
                code, out, err = self.cli(PROFILE, draft)
                self.assertEqual(code, 3)
                self.assertIn("the draft cannot be used", err)
                self.assertEqual(out, "")
        profile = os.path.join(self.dir.name, "profile.md")
        binary = os.path.join(self.dir.name, "draft.docx")
        with open(binary, "wb") as handle:
            handle.write(b"PK\x03\x04\xff\xfe\x00binary")
        for draft in (os.path.join(self.dir.name, "missing.txt"), binary):
            code, _, err = run(["check", "--profile", profile, "--kind", "email", draft])
            self.assertEqual(code, 3, err)
        code, _, err = run(["stats", binary])
        self.assertEqual(code, 3, err)

    def test_h6_must_still_exit_two_for_the_profile_and_zero_for_a_good_draft(self):
        self.assertEqual(self.cli(PROFILE, GOOD)[0], 0)
        self.assertEqual(self.cli("# no rules block here\n", GOOD)[0], 2)
        self.assertEqual(self.cli("```rules\nemojis = never\n```\n", "")[0], 2)      # profile first
        code, _, err = run(["check", "--profile", os.path.join(self.dir.name, "none.md"), "--kind", "email"], stdin=GOOD)
        self.assertEqual(code, 2)
        self.assertIn("the profile or the command is wrong", err)
        self.assertEqual((cd.EXIT_BROKEN, cd.EXIT_PROFILE, cd.EXIT_DRAFT), (1, 2, 3))

    def test_h6_skill_text_states_the_real_exit_codes(self):
        text = read_doc("SKILL.md")
        for phrase in ("Exit 1", "Exit 2", "Exit 3"):
            self.assertIn(phrase, text)
        self.assertRegex(text, r"Exit 2[^.]*profile")
        self.assertRegex(text, r"Exit 3[^.]*draft")
        self.assertLess(len(text.split()), 1200)

    # hole 7: the chat route is about files that do not persist, not about a missing home folder
    def test_h7_chat_reference_triggers_on_persistence(self):
        chat = read_doc("references", "chat.md")
        self.assertIn("do not persist", chat.split("\n## ")[0])
        for text in (chat, read_doc("SKILL.md"), read_doc("references", "onboarding.md")):
            self.assertNotRegex(text, r"no `~`|no home folder|[Ww]ith a home folder")
        self.assertIn("persist", read_doc("references", "onboarding.md"))
        self.assertIn("persist", read_doc("SKILL.md"))
        for location in ("references/profile.md", "$MY_VOICE_HOME/profile.md", "~/.my-voice/profile.md"):
            self.assertIn(location, read_doc("SKILL.md"))

    # B1: a misspelled kind inside a key
    def test_b1_reported_misspelled_kind_is_an_error(self):
        with self.assertRaises(cd.ProfileError) as caught:
            self.rules_of("greeting.email = Hi {name},", "signoff.email = Thanks,", "max_words.emial = 40")
        self.assertIn("'email' and 'emial' look alike", str(caught.exception))
        code, _, err = self.cli(PROFILE.replace("max_words.email", "max_words.emial"), GOOD)
        self.assertEqual(code, 2)
        self.assertIn("emial", err)

    def test_b1_variants_with_and_without_a_kinds_line(self):
        for lines in (["kinds = email ; text", "greeting.email = Hi {name},", "max_words.emial = 40"],
                      ["kinds = email ; text", "max_words.post = 40"],             # not listed at all
                      ["signoff.text = none", "greeting.txt = none"],              # one letter out
                      ["max_words.cover note = 200", "signoff.cover notes = Thanks,"],
                      ["max_words. = 40"],                                         # a dot and no kind
                      ["kinds.email = email"],
                      ["emoji = never", "emoji = ok"],                             # set twice
                      ["max_words.email = 40", "max_words.Email = 60"],
                      ["emoji = never", "max_words.text = short"],                 # bad value for another kind
                      ["mean_sentence_words.text = short"],
                      ["kinds = email ; text"]):                                   # a kinds line and no rule
            with self.subTest(lines=lines):
                with self.assertRaises(cd.ProfileError):
                    self.rules_of(*lines)
        with self.assertRaises(cd.ProfileError) as caught:
            self.rules_of("kinds = email ; text", "max_words.emial = 40")
        self.assertIn("Did you mean 'email'?", str(caught.exception))
        # the typo is the only spelling in the profile, or sits in --kind: still an error
        lonely = "```rules\nemoji = never\nmax_words.emial = 40\n```\n"
        code, _, err = self.cli(lonely, GOOD, kind="email")
        self.assertEqual(code, 2)
        self.assertIn("look alike", err)
        self.assertEqual(self.cli(PROFILE, GOOD, kind="emial")[0], 2)
        listed = "```rules\nkinds = email ; text\nemoji = never\nmax_words.text = 30\n```\n"
        code, _, err = self.cli(listed, "on my way", kind="emial")
        self.assertEqual(code, 2)
        self.assertIn("not one of this profile's kinds (email, text)", err)

    def test_b1_must_still_accept_real_kinds(self):
        self.assertEqual(cd.kinds_with_rules(cd.parse_rules(PROFILE)), ["email", "text"])
        with open(os.path.join(EXAMPLE, "profile.md"), encoding="utf-8") as handle:
            self.assertIn("kinds", cd.parse_rules(handle.read()))
        rules = self.rules_of("kinds = Email ;  Cover  Note ; mail ; post ; text", "max_words.cover note = 200",
                              "max_words.mail = 300", "max_words.email = 120", "max_words.post = 80",
                              "max_words.TEXT = 30")
        self.assertEqual(cd.rule_for(rules, "max_words", "Cover note"), "200")
        self.assertEqual(cd.rule_for(rules, "max_words", "text"), "30")
        self.rules_of("max_words.email = 120", "max_words.text = 30", "max_words.post = 80",
                      "max_words.cover note = 200", "max_words.dm = 20", "max_words.sms = 20")
        # without a kinds line an unknown --kind is still a note, not an error
        self.assertIn("no rules specific to kind 'dm'", cd.kind_note(self.rules, "dm"))
        self.assertEqual(self.cli(PROFILE, "See you at 3. I'll bring the keys.", kind="post")[0], 0)

    # B4: a short message is not "too short"
    def test_b4_reported_on_my_way_with_a_full_stop(self):
        self.assertEqual(cd.check(self.rules, "text", "On my way."), [])

    def test_b4_variants_short_messages(self):
        for text in ("Ok.", "Yes!", "On my way. Be there in 5.", "Running late, sorry.\nBe there soon.",
                     "Done?", "Thanks.\nSam"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("mean_sentence_words", text, kind="text"))

    def test_b4_must_still_fail_long_or_many_short_sentences(self):
        # Since grade 3 the band needs 4 sentences at both ends (class MoreFamilies).
        run_on = " ".join(["word"] * 30) + "."
        self.assertTrue(self.broken("mean_sentence_words", " ".join([run_on] * 4), kind="text"))
        self.assertTrue(self.broken("mean_sentence_words", "Ok then. See you. Bye now. Later.", kind="text"))
        self.assertFalse(self.broken("mean_sentence_words", GOOD))
        self.assertEqual(cd.MIN_BAND_SENTENCES, 4)

    # B6: symbols that render as emoji
    def test_b6_reported_double_exclamation_and_circled_ideograph(self):
        for mark in ("\u203c", "\u3297"):
            self.assertTrue(self.broken("emoji", "see you soon " + mark), mark)

    def test_b6_variants_more_symbol_emoji(self):
        for mark in ("\u2049", "\u3299", "\u3030", "\u303d", "\u2194", "\u21a9", "\u25aa", "\u25fb",
                     "\u24c2", "\u2139", "\u2934", "\u00a9\ufe0f", "\u2122\ufe0f", "#\ufe0f\u20e3",
                     "\U0001F1EF\U0001F1F5", "\U0001FAE0"):
            with self.subTest(mark=mark):
                self.assertTrue(self.broken("emoji", "see you soon " + mark))

    def test_b6_must_still_allow_plain_symbols(self):
        for text in ("\u00a9 2026 Acme\u2122 and Co\u00ae", "5 \u2192 6, then 20\u00b0C", "3 * 4 = 12, we're #1",
                     "caf\u00e9, na\u00efve, \u00fcber", "\u65e5\u672c\u8a9e\u3067\u66f8\u304f",
                     "\u20ac5 \u00b1 1, 50%", "wait\u2026 what", "\u00bfqu\u00e9? \u00a1s\u00ed!", "x \u00d7 y \u2264 z"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("emoji", text))

    # B8: scripts without spaces, and letters with marks
    def test_b8_reported_japanese_phrase_and_hindi_word_count(self):
        rules = self.rules_of("banned_phrases = \u3088\u308d\u3057\u304f")
        self.assertTrue(self.broken("banned_phrases", "\u4eca\u5f8c\u3068\u3082\u3088\u308d\u3057\u304f\u304a\u9858\u3044\u3057\u307e\u3059\u3002", rules))
        hindi = "\u0928\u092e\u0938\u094d\u0924\u0947 \u0926\u094b\u0938\u094d\u0924, \u0915\u0948\u0938\u0947 \u0939\u094b?"
        self.assertEqual(len(cd.words(hindi)), 4)

    def test_b8_variants_other_scripts_and_marks(self):
        cases = (("\u4f60\u597d", "\u4f60\u597d\u5417"),                                  # Chinese
                 ("\u0e02\u0e2d\u0e1a\u0e04\u0e38\u0e13", "\u0e02\u0e2d\u0e1a\u0e04\u0e38\u0e13\u0e04\u0e23\u0e31\u0e1a"),   # Thai
                 ("ok", "\u305d\u308c\u306fOK\u3067\u3059"),                              # Latin word inside Japanese
                 ("caf\u00e9", "at the cafe\u0301 at 3"),                                  # accent typed as a mark
                 ("\u0928\u092e\u0938\u094d\u0924\u0947", "\u0905\u0930\u0947 \u0928\u092e\u0938\u094d\u0924\u0947 \u0926\u094b\u0938\u094d\u0924"))
        for phrase, text in cases:
            with self.subTest(phrase=phrase):
                self.assertTrue(self.broken("banned_phrases", text, self.rules_of("banned_phrases = " + phrase)))
        self.assertEqual(len(cd.words("re\u0301sume\u0301 attached")), 2)
        self.assertEqual(len(cd.words("\u0e2a\u0e27\u0e31\u0e2a\u0e14\u0e35")), 4)          # Thai: 4 letters, 2 marks
        japanese = "\u4eca\u65e5\u306f\u9045\u308c\u307e\u3059\u3002\u5148\u306b\u59cb\u3081\u3066\u304f\u3060\u3055\u3044\u3002"
        self.assertEqual(len(cd.words(japanese)), 16)
        self.assertEqual(len(cd.sentences(japanese)), 2)
        self.assertTrue(self.broken("max_words", japanese, self.rules_of("max_words = 10")))
        self.assertEqual(len(cd.sentences("\u092e\u0948\u0902 \u0906 \u0930\u0939\u093e \u0939\u0942\u0901\u0964 \u0924\u0941\u092e \u0930\u0941\u0915\u094b\u0964")), 2)

    def test_b8_must_still_match_whole_words_where_words_have_spaces(self):
        for phrase, text in (("\u043f\u0440\u0438\u0432\u0435\u0442", "\u043f\u0440\u0438\u0432\u0435\u0442\u0441\u0442\u0432\u0443\u044e \u0432\u0441\u0435\u0445"),   # Russian
                             ("\u0928\u092e\u0938", "\u0928\u092e\u0938\u094d\u0924\u0947 \u0926\u094b\u0938\u094d\u0924"),                       # Hindi
                             ("\u03ba\u03b1\u03bb\u03b7", "\u03ba\u03b1\u03bb\u03b7\u03bc\u03ad\u03c1\u03b1"),                                 # Greek
                             ("cafe", "the caf\u00e9s are shut")):
            with self.subTest(phrase=phrase):
                self.assertFalse(self.broken("banned_phrases", text, self.rules_of("banned_phrases = " + phrase)))
        self.assertTrue(self.broken("banned_phrases", "\u041f\u0440\u0438\u0432\u0435\u0442, \u043a\u0430\u043a \u0434\u0435\u043b\u0430",
                                    self.rules_of("banned_phrases = \u043f\u0440\u0438\u0432\u0435\u0442")))
        self.assertEqual(len(cd.words(GOOD)), 15)
        self.assertEqual(cd.words("don't re-send, it\u2019s 3pm"), ["don't", "re", "send", "it\u2019s", "3pm"])
        self.assertEqual(cd.check(self.rules, "email", GOOD), [])


class MoreFamilies(unittest.TestCase):
    """More reported faults and their families."""

    def setUp(self):
        self.rules = cd.parse_rules(PROFILE)

    def rules_of(self, *lines):
        return cd.parse_rules("```rules\n" + "\n".join(lines) + "\n```\n")

    def broken(self, rule, text, rules=None, kind="email"):
        found = cd.check(rules or self.rules, kind, text)
        return any(p.startswith(rule + ":") for p in found)

    # hole 6: the sentence band on short messages, and a band per kind
    def test_band_reported_short_messages_are_not_measured(self):
        rules = self.rules_of("mean_sentence_words = 6-14")
        nineteen = "I can do Thursday at three if you bring the keys and the form we talked about last week."
        self.assertEqual(len(cd.words(nineteen)), 19)
        self.assertEqual(cd.check(rules, "text", nineteen), [])
        self.assertEqual(cd.check(rules, "text", "Running 10 late. Grab a table. See you."), [])

    def test_band_variants_under_four_sentences(self):
        rules = self.rules_of("mean_sentence_words = 6-14")
        long = " ".join(["word"] * 40) + "."
        for text in (long, long + " " + long, long + " " + long + " " + long, "Ok. Yes. Go.", "Yes.\nNo.\nMaybe.",
                     "Hi Dana,\n\n" + long + "\n\nThanks,\nSam", "omw", "Late!! Sorry!!"):
            with self.subTest(text=text[:30]):
                self.assertEqual(cd.check(rules, "email", text), [])

    def test_band_must_still_fail_from_four_sentences_on(self):
        rules = self.rules_of("mean_sentence_words = 6-14", "max_words = 50")
        long = " ".join(["word"] * 40) + "."
        self.assertTrue(self.broken("mean_sentence_words", " ".join([long] * 4), rules=rules))
        self.assertTrue(self.broken("mean_sentence_words", "Ok. Yes. Go. Now.", rules=rules))
        self.assertTrue(self.broken("mean_sentence_words", "Ok.\nYes.\nGo.\nNow.\nBye.", rules=rules))
        self.assertFalse(self.broken("mean_sentence_words", "I can do Thursday at three. " * 4, rules=rules))
        # one run-on is no longer a band failure, and max_words still catches the length
        self.assertEqual(cd.check(rules, "email", " ".join(["word"] * 60) + "."), ["max_words: 60 words, limit 50"])

    def test_band_per_kind(self):
        rules = self.rules_of("kinds = email ; text", "mean_sentence_words.email = 8-16", "mean_sentence_words.text = 2-8")
        fragments = "Running late. Grab a table. Order for me. The usual. See you soon."
        self.assertFalse(self.broken("mean_sentence_words", fragments, rules=rules, kind="text"))
        self.assertTrue(self.broken("mean_sentence_words", fragments, rules=rules, kind="email"))
        steady = "I can do Thursday at three if that works for you. " * 4
        self.assertFalse(self.broken("mean_sentence_words", steady, rules=rules, kind="email"))
        self.assertTrue(self.broken("mean_sentence_words", steady, rules=rules, kind="text"))
        # a band for one kind only leaves the other kinds unmeasured, and a general band still applies everywhere
        only_email = self.rules_of("kinds = email ; text", "mean_sentence_words.email = 8-16")
        self.assertEqual(cd.check(only_email, "text", fragments), [])
        general = self.rules_of("mean_sentence_words = 8-16")
        self.assertTrue(self.broken("mean_sentence_words", fragments, rules=general, kind="text"))

    def test_band_sam_example_is_sensible_for_texts(self):
        with open(os.path.join(EXAMPLE, "profile.md"), encoding="utf-8") as handle:
            rules = cd.parse_rules(handle.read())
        self.assertIn("mean_sentence_words.email", rules)
        self.assertIn("mean_sentence_words.text", rules)
        self.assertNotIn("mean_sentence_words", rules)
        for text in ("running 10 late, grab a table", "Running 10 late. Grab a table. See you.",
                     "running late. grab a table. order for me. the usual. see you soon.",
                     "can you send me the address for saturday? i lost the invite and i don't want to ask twice"):
            with self.subTest(text=text):
                self.assertEqual(cd.check(rules, "text", text), [])
        with open(os.path.join(EXAMPLE, "draft-email.txt"), encoding="utf-8") as handle:
            self.assertEqual(cd.check(rules, "email", handle.read()), [])
        self.assertIn("measure one kind at a time", "\n".join(cd.stats([GOOD])))
        doc = read_doc("references", "profile-format.md")
        self.assertIn("fewer than 4 sentences", doc)
        self.assertIn("mean_sentence_words.text", doc)

    # hole 7 and MV-2: contractions under `always`
    def test_contractions_reported_wh_clause_is_not_flagged(self):
        self.assertFalse(self.broken("contractions", "I know where it is now."))

    def test_contractions_variants_after_wh_than_as(self):
        for text in ("Tell me who she is with.", "It's bigger than it is now.", "Leave it as it is today.",
                     "That's how we are going to do it.", "Ask what they are like in person.",
                     "Not sure when I am back.", "I don't know whether he is coming.",
                     "Whatever it is, send it.", "Find out which it is first."):
            with self.subTest(text=text):
                self.assertFalse(self.broken("contractions", text))

    def test_contractions_reported_and_variant_negatives_are_flagged(self):
        for text in ("I had not seen it.", "You must not go.",                       # reported
                     "It might not work.", "You need not reply.", "We shall not wait.",
                     "They had not.", "Where it must not go is the bin."):
            with self.subTest(text=text):
                self.assertTrue(self.broken("contractions", text))
        never = dict(self.rules, contractions="never")
        for text in ("I hadn't seen it.", "You mustn't go.", "It mightn't work.", "You needn't reply.", "We shan't wait."):
            with self.subTest(text=text):
                self.assertTrue(any(p.startswith("contractions:") for p in cd.check(never, "email", text)))

    def test_contractions_must_still_behave(self):
        for text in ("I am late.", "It is now where I know.", "As I said, it is done.", "Where is it? I am lost.",
                     "What is the plan?", "We are going where it's warm.", "How are you? I will call.",
                     "He is taller than me and she is too tired.", "Find out which one she is using."):
            with self.subTest(flagged=text):
                self.assertTrue(self.broken("contractions", text))
        for text in ("I had nothing to add.", "You must note the date.", "I might note that later.",
                     "We need nothing else.", "I had no time.", "That's as tired as I am.",
                     "I'm in, so you have them."):
            with self.subTest(clean=text):
                self.assertFalse(self.broken("contractions", text))

    # B2: sign-offs
    def test_signoff_reported_lower_case_name_and_thanks_again(self):
        self.assertTrue(self.broken("signoff", "running late\nthanks, sam", kind="text"))
        self.assertTrue(self.broken("signoff", "running late\nThanks again,\nSam", kind="text"))

    def test_signoff_variants(self):
        for tail in ("thanks again, sam", "Thanks so much,\nsam", "cheers, sam", "best,\nsam", "thx, sam",
                     "Many thanks,\nSam Rivera", "thanks.\nsam", "Thank you so much,\nSam", "all the best,\nsam",
                     "talk soon,\nsam", "Thanks in advance,\nSam", "best - sam", "Thanks a lot,\nSam"):
            with self.subTest(tail=tail):
                self.assertTrue(self.broken("signoff", "running late, start without me\n" + tail, kind="text"))

    def test_signoff_must_still_tell_a_sentence_from_a_closing(self):
        for text in ("thanks", "thanks, sam", "thanks, got it", "running late\nthanks, got it",
                     "running late\nThanks for the update", "see you at 3\nthanks again for the help",
                     "Thanks!\nSee you at 3.", "running late\nthanks, will do", "sorry\nBest to wait until Friday",
                     "ok\nbest-case is Friday", "plans?\nthanksgiving is at ours"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("signoff", text, kind="text"))
        self.assertEqual(cd.check(self.rules, "email", GOOD), [])                    # "Thanks," still satisfies the pattern
        self.assertTrue(self.broken("signoff", GOOD.replace("Thanks,\nSam\n", "Sam\n")))
        counted = "\n".join(cd.stats(["see you at 3\nthanks, sam", "running late\nThanks again,\nSam"]))
        self.assertIn("'thanks, sam' x1", counted)
        self.assertIn("'Thanks again,' x1", counted)

    # MV-1: a list after an intro line
    def test_bullets_reported_one_item_after_an_intro(self):
        self.assertTrue(self.broken("bullets", "need from the shop:\n- milk", kind="text"))

    def test_bullets_variants(self):
        for text in ("need from the shop\n- milk", "Shopping:\n- Milk", "to bring:\n\u2014 chairs",
                     "two things:\n- Milk\n", "can you grab\n\u2013 oat milk", "Agenda:\n1. Budget",
                     "need from the shop:\n* milk", "reminder\uff1a\n- Keys"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("bullets", text, kind="text"))

    def test_bullets_must_still_allow_a_dash_signature(self):
        for text in ("See you then.\n- Sam", "Talk soon,\n\u2014 Sam", "On my way\n- Sam Rivera",
                     GOOD.replace("Sam\n", "- Sam\n"), "See you then.\n-Sam"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("bullets", text))
        # a person who signs in lower case says so in the profile, and that line is then a signature
        rules = self.rules_of("bullets = never", "signoff.text = - sam ; \u2014 sam")
        self.assertEqual(cd.check(rules, "text", "see you then\n- sam"), [])
        self.assertTrue(self.broken("bullets", "see you then\n- milk", rules=rules, kind="text"))
        self.assertTrue(self.broken("bullets", "see you then\n- sam", rules=self.rules_of("bullets = never"), kind="text"))

    # limit: scripts that attach endings to a word
    def test_korean_limit_is_documented_as_it_behaves(self):
        rules = self.rules_of("banned_phrases = \ud655\uc778")
        self.assertFalse(self.broken("banned_phrases", "\ud655\uc778\ud588\uc2b5\ub2c8\ub2e4.", rules=rules))     # the limit
        self.assertTrue(self.broken("banned_phrases", "\ud655\uc778 \ubd80\ud0c1\ub4dc\ub9bd\ub2c8\ub2e4.", rules=rules))
        both = self.rules_of("banned_phrases = \ud655\uc778 ; \ud655\uc778\ud588\uc2b5\ub2c8\ub2e4")
        self.assertTrue(self.broken("banned_phrases", "\ud655\uc778\ud588\uc2b5\ub2c8\ub2e4.", rules=both))      # the documented way round it
        doc = read_doc("references", "profile-format.md")
        self.assertIn("Korean", doc)
        self.assertIn("\ud655\uc778\ud588\uc2b5\ub2c8\ub2e4", doc)

    def test_skill_stays_under_its_word_cap(self):
        self.assertLess(len(read_doc("SKILL.md").split()), 1200)

    # step 1 is a command, so a lookup that was skipped shows
    def test_the_profile_lookup_command_does_what_the_text_says(self):
        step = read_doc("SKILL.md").split("## 1. Find the profile")[1].split("## 2.")[0]
        command = step.split("```")[1].strip()
        with tempfile.TemporaryDirectory() as root:
            skill, home, own = (os.path.join(root, name) for name in ("skill dir", "home", "own"))
            command = command.replace("<this skill folder>", skill)

            def look(**extra):
                env = {"HOME": home, "PATH": os.environ.get("PATH", "")}
                env.update(extra)
                return subprocess.run(["sh", "-c", command], env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, universal_newlines=True).stdout

            self.assertEqual(look(), "NO PROFILE\n")
            for path, text in ((os.path.join(skill, "references"), "third"), (os.path.join(home, ".my-voice"), "second"),
                               (own, "first")):                                      # the later one written wins
                os.makedirs(path)
                with open(os.path.join(path, "profile.md"), "w", encoding="utf-8") as handle:
                    handle.write(text + "\n")
                self.assertEqual(look(MY_VOICE_HOME=own), "%s\nPROFILE: %s\n" % (text, os.path.join(path, "profile.md")))
            self.assertTrue(look().startswith("second\n"))                           # the variable is not set

    def test_when_to_ask_is_one_list_and_serious_comes_before_always(self):
        step = read_doc("SKILL.md").split("## 2. Ask once")[1].split("## 3.")[0]
        rows = [line for line in step.splitlines() if re.match(r"\d\. ", line)]
        self.assertEqual([line[0] for line in rows], list("123456"))
        for row, words in zip(rows, ("No profile", "that is the yes", "never`", "even on `always`", "= always`", "Anything else: ask")):
            self.assertIn(words, row)
        self.assertIn("no draft until they answer", step)

    def test_the_facts_rules_are_there(self):
        step = read_doc("SKILL.md").split("## 3. Draft")[1].split("## 4.")[0]
        for words in ("Their words for a time, place, amount or person stay", "A missing fact is a [bracket]",
                      "A yes answers only the question you asked"):
            self.assertIn(words, step)

    def test_the_anyone_test_is_at_the_top_and_never_a_reason_to_add(self):
        top = read_doc("SKILL.md").split("## 1.")[0]
        rule = next(line for line in top.splitlines() if line.startswith("**The anyone test.**"))
        self.assertIn('"Could anyone have sent this? Then it is not yours yet."', rule)
        for doc in (rule, read_doc("references", "stock-phrases.md")):
            self.assertIn("Add nothing to pass", doc)
        for name in ("stock-phrases.md", "chat.md"):
            self.assertIn("anyone test", read_doc("references", name), name)


class ClaimedCases(unittest.TestCase):
    """The checker is a helper that catches common cases; these are the cases it claims."""

    def setUp(self):
        self.rules = cd.parse_rules("```rules\nbullets = never\ncontractions = always\nsignoff = none\n```\n")

    def broken(self, rule, text, rules=None, kind="text"):
        return any(p.startswith(rule + ":") for p in cd.check(rules or self.rules, kind, text))

    # V1: lists made with other marks
    def test_v1_reported_plus_circle_and_letter_lists(self):
        for text in ("need from the shop\n+ milk\n+ eggs", "\u25e6 milk\n\u25e6 eggs", "a) milk\nb) eggs"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("bullets", text))

    def test_v1_variants_two_lines_with_the_same_kind_of_mark(self):
        for text in ("\u25aa milk\n\u25aa eggs", "\u00b7 milk\n\u00b7 eggs", "(1) milk\n(2) eggs", "i. milk\nii. eggs",
                     "1. milk\n2. eggs", "1) milk\n2) eggs", "(a) milk\n(b) eggs", "A. Budget\nB. Dates",
                     "[ ] milk\n[x] eggs", "\u2192 milk\n\u2192 eggs", "ok, need:\n+ milk", "to do:\n(1) call dana",
                     "running late\n  + milk\n  + eggs\nsee you", "iv) last\nv) done"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("bullets", text))
        found = cd.check(self.rules, "text", "a\n+ milk\n+ eggs\n+ tea\nb")
        self.assertIn("bullets: never, but 3 line(s) are bulleted or numbered", found)

    def test_v1_must_still_pass(self):
        for text in ("3. works for me", "sounds good\n3. works for me",          # a time, alone
                     "+1 from me", "+1 from me\n+1 on the date",                # no space after the plus
                     "See you then.\n- Sam", "On my way\n\u2014 Sam Rivera",       # a signature line
                     "2) is fine by me", "+ milk", "meet at\n10.30 at the gate\n11.00 lunch", "p.s. call me\nok",
                     "e.g. this\ni.e. that", "A) is my pick", "see you at 3\nb. might be late", "3 works\n4 works too"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("bullets", text))

    def test_v1_must_still_flag_what_was_flagged(self):
        for text in ("- milk\n- eggs", "need from the shop\n- milk", "Agenda:\n1. Budget", "* one\n* two",
                     "\u2022 one", "see you then\n- milk"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("bullets", text))
        counted = "\n".join(cd.stats(["need:\n+ milk\n+ eggs", "3. works for me"]))
        self.assertIn("bullets = ok   # 2 bulleted line(s)", counted)

    # V2 (and V4): a name after the closing word, with or without a comma
    def test_v2_reported_thanks_sam(self):
        self.assertTrue(self.broken("signoff", "running late, start without me\nthanks sam"))

    def test_v2_variants_closing_word_then_a_name(self):
        for tail in ("Thanks sam", "thanks sam.", "thx sam", "cheers sam", "thank you sam", "thanks sam r",
                     "thanks again sam", "many thanks sam", "best sam", "regards sam", "thanks so much sam",
                     "best regards, sam rivera", "best wishes, Sam", "Thanks Sam", "thanks dana k", "thanks all"):
            with self.subTest(tail=tail):
                self.assertTrue(self.broken("signoff", "running late, start without me\n" + tail))

    def test_v2_v4_must_still_pass_ordinary_sentences(self):
        for tail in ("thanks, noted", "thanks for the update", "thanks, tomorrow works",   # named in the grade
                     "Thanks. Noted.", "thanks, understood", "thanks, appreciated", "thanks, perfect", "thanks, done",
                     "thanks, will do", "thanks, will check", "thanks, monday works", "thanks, see you", "thanks so much for that",
                     "cheers for that", "best case", "best time?", "take care of it", "yours is ready", "thanks, got it"):
            with self.subTest(tail=tail):
                self.assertFalse(self.broken("signoff", "running late, start without me\n" + tail))
        self.assertFalse(self.broken("signoff", "thanks sam"))                     # a one-line message has no sign-off
        self.assertFalse(self.broken("signoff", "Thanks!\nSee you at 3."))

    # V3 (and V5): forms that contract only where they open a clause
    def test_v3_reported_wh_word_and_is(self):
        for text in ("Where is the file?", "How is it going?", "When is the call?"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("contractions", text))

    def test_v3_variants_at_the_start_of_a_clause(self):
        for text in ("Why is that?", "ok, where is the file?", "and how is dana?", "running late\nwhere is the key?",
                     "Hey, when is lunch?", "Not now. How is Friday?", "There is a problem.", "Here is the file.",
                     "I think there is a problem.", "so here is the plan", "What is the plan?", "Who is driving?"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("contractions", text))

    def test_v3_v5_must_still_pass(self):
        for text in ("I know where it is now.",                                    # embedded, named in the grade
                     "The link there is broken.",                                  # V5
                     "The file here is old.", "Over there is the shop.", "Everyone there is nice.",
                     "The question of when is still open.", "Tell me how it is.", "No idea where the key is.",
                     "That's where it is.", "The shop near here is closed.", "Where's the file?", "How's it going?",
                     "There's a problem.", "Not sure when it is.", "That's as tired as I am."):
            with self.subTest(text=text):
                self.assertFalse(self.broken("contractions", text))
        self.assertEqual(cd.contraction_label("Where is it? How is it? When is it? Why is it? There is one.")[0], "never")

    # V6: the example profile and one-word replies
    def test_v6_sam_text_band_allows_one_word_replies(self):
        with open(os.path.join(EXAMPLE, "profile.md"), encoding="utf-8") as handle:
            rules = cd.parse_rules(handle.read())
        for text in ("ok. sure. yes. see you there",                              # reported
                     "ok. yes. fine. go.", "yes. no. maybe. later. bye.", "omw. 5 min. sorry. traffic."):
            with self.subTest(text=text):
                self.assertEqual(cd.check(rules, "text", text), [])
        long = "i can do thursday at three if you bring the keys and the form we talked about. " * 2
        self.assertTrue(any(p.startswith("max_words:") for p in cd.check(rules, "text", long)))
        many = " ".join(["one two three four five six seven eight nine ten eleven twelve thirteen fourteen."] * 4)
        relaxed = dict(rules)
        relaxed["max_words.text"] = "100"
        self.assertTrue(any(p.startswith("mean_sentence_words:") for p in cd.check(relaxed, "text", many)))
        with open(os.path.join(EXAMPLE, "draft-email.txt"), encoding="utf-8") as handle:
            self.assertEqual(cd.check(rules, "email", handle.read()), [])

    # the checker is described as a helper
    def test_docs_call_the_checker_a_helper(self):
        skill = read_doc("SKILL.md")
        step4 = skill[skill.index("## 4. Check"):skill.index("## 5. Deliver")]
        self.assertIn("second pair of eyes, not a proof", step4)
        self.assertIn("reread the draft", step4)
        doc = read_doc("references", "profile-format.md")
        self.assertIn("second pair of eyes, not a proof", doc)
        for phrase in ("\"3. works for me\"", "\"thanks sam\"", "\"thanks, noted\"", "\"Where is the file?\"",
                       "\"The link there is broken\""):
            self.assertIn(phrase, doc)
        self.assertLess(len(skill.split()), 1200)


class OnceMissed(unittest.TestCase):
    """Once missed: lists made with +word, "1 -", ~ and one
    repeated emoji; sign-offs with love, ty and xo; "I have sent it" under contractions = always."""

    def setUp(self):
        self.rules = cd.parse_rules(PROFILE)

    def broken(self, rule, text, rules=None, kind="text"):
        return any(p.startswith(rule + ":") for p in cd.check(rules or self.rules, kind, text))

    def test_lists_reported_and_variants(self):
        for text in ("+milk\n+eggs", "1 - milk\n2 - eggs", "need:\n+milk", "to buy:\n1 - milk",
                     "~ milk\n~ eggs", "\u2705 milk\n\u2705 eggs", "\U0001F449 call dana\n\U0001F449 book the room",
                     "1 \u2013 milk\n2 \u2013 eggs", "ok\n+milk\n+eggs\nsee you"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("bullets", text))

    def test_lists_must_still_pass(self):
        for text in ("+1 from me\n+1 on the date", "+milk", "1 - milk", "5 - 6 pm works\n7 - 8 pm too",
                     "~ 5 pm works\n~ 6 is fine too", "\U0001F602 so good\n\U0001F389 see you there",
                     "\u2705 done", "see you\n\u2705", "3 - 4 people\nmaybe 5", "~ milk"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("bullets", text))

    def test_signoffs_reported_and_variants(self):
        for tail in ("love sam", "ty sam", "xo sam", "Love,\nSam", "much love,\nsam", "xoxo", "tysm, sam",
                     "lots of love,\nSam", "xx sam"):
            with self.subTest(tail=tail):
                self.assertTrue(self.broken("signoff", "running late, start without me\n" + tail))

    def test_signoffs_must_still_tell_a_sentence_from_a_closing(self):
        for text in ("love it", "running late\nlove it", "running late\nlove that plan", "ok\nlove you",
                     "ok\nty for the lift", "ok\nlovely, see you then", "ok\ntype it up for me",
                     "ok\nxo is the wrong code"):
            with self.subTest(text=text):
                self.assertFalse(self.broken("signoff", text))

    def test_have_before_a_participle_is_flagged_under_always(self):
        for text in ("I have sent it.", "They have left.", "We have already paid.", "I have finished.",
                     "You have done enough.", "I know what I have done.", "we have just called the bank",
                     "I have been there.", "They have never seen it.", "I have\nsent it"):
            with self.subTest(text=text):
                self.assertTrue(self.broken("contractions", text, kind="email"))

    def test_have_as_a_main_verb_is_left_alone(self):
        for text in ("I'm in, so you have them.", "I have limited time.", "We have mixed feelings.", "I have a dog.",
                     "You have to go.", "They have red chairs.", "We have hundred of them.", "I have need of it.",
                     "They have detailed notes.", "I've sent it.", "Do I have it?", "I have two left."):
            with self.subTest(text=text):
                self.assertFalse(self.broken("contractions", text, kind="email"))

    def test_stats_count_the_new_forms(self):
        label, contracted, expanded = cd.contraction_label(
            "I have sent it. They have left. We have paid. I have called them. You have done it.")
        self.assertEqual((label, contracted, expanded), ("never", 0, 5))


class OnceFlagged(unittest.TestCase):
    """Ordinary messages that were once flagged, and the forms that must still be caught."""

    def broken(self, rule, text):
        rules = {"bullets": "never", "contractions": "always", "signoff": "none"}
        return any(p.startswith(rule + ":") for p in cd.check({rule: rules[rule]}, "text", text))

    def each(self, rule, expected, texts):
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual(self.broken(rule, text), expected)

    def test_reactions_and_ve_are_not_lists(self):
        self.each("bullets", False, (
            "\U0001F602 stop\n\U0001F602 omg", "\u2764\ufe0f you\n\u2764\ufe0f miss you",
            "guess what:\n\U0001F389 we got the flat", "Results:\n+ve feedback from the client",
            "+ve feedback from the client\n+ve numbers too"))

    def test_keycaps_and_skin_tones_are_lists(self):
        self.each("bullets", True, (
            "1\ufe0f\u20e3 milk\n2\ufe0f\u20e3 eggs", "\U0001F449\U0001F3FD milk\n\U0001F449\U0001F3FD eggs",
            "+venue\n+vendors", "\u2705 milk\n\u2705 eggs"))

    def test_have_before_an_adjective_or_in_a_question_is_left_alone(self):
        self.each("contractions", False, (
            "I have read receipts on.", "They have left-handed scissors.", "You have frozen peas, right?",
            "We have paid leave here.", "You have known issues in the build.", "We have run times for Friday.",
            "They have fixed and variable rates.", "You have Fred on Monday.", "You have Ahmed at 3.",
            "Do you have written notes?", "Should I have sent it?", "I have made-up names."))

    def test_have_as_a_helper_is_still_flagged(self):
        self.each("contractions", True, (
            "I have read your note.", "They have left for Leeds.", "I have lost my keys.", "I have set it up.",
            "I have looked into it.", "I have written to them.", "We have paid.", "I have lived here since May."))

    def test_love_and_xx_before_ordinary_words_are_sentences(self):
        self.each("signoff", False, ["see you then\n" + tail for tail in (
            "love hiking", "love u", "love ya", "love both", "love everything", "love thai food",
            "xx large please", "xo sauce please")])

    def test_casual_closings_are_still_signoffs(self):
        self.each("signoff", True, ["see you then\n" + tail for tail in (
            "love sam", "love sam xx", "love Sam Rivera", "love always, sam", "ty sam", "xo", "Lots of love, Sam Rivera")])


class Stats(unittest.TestCase):
    def test_suggests_rules_from_samples(self):
        lines = cd.stats([GOOD, GOOD.replace("Dana", "Lee"), "I'm in. Don't wait. We'll go. It's fine. I've got it."])
        text = "\n".join(lines)
        self.assertIn("emoji = never", text)
        self.assertIn("bullets = never", text)
        self.assertIn("contractions = always", text)
        self.assertIn("em dash", text)
        self.assertRegex(text, r"mean_sentence_words = \d+-\d+")

    def test_too_few_cases_is_unknown(self):
        self.assertIn("contractions: too few cases", "\n".join(cd.stats(["See you at three."])))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.profile = os.path.join(self.dir.name, "profile.md")
        with open(self.profile, "w", encoding="utf-8") as handle:
            handle.write(PROFILE)

    def test_pass_exits_zero(self):
        code, out, _ = run(["check", "--profile", self.profile, "--kind", "email"], stdin=GOOD)
        self.assertEqual(code, 0)
        self.assertIn("PASS", out)

    def test_fail_exits_one_and_names_the_rule(self):
        code, out, _ = run(["check", "--profile", self.profile, "--kind", "email"],
                           stdin=GOOD.replace("tonight.", "tonight!"))
        self.assertEqual(code, 1)
        self.assertIn("banned_chars", out)
        self.assertIn("FAIL 1", out)

    def test_missing_profile_exits_two(self):
        code, _, err = run(["check", "--profile", os.path.join(self.dir.name, "none.md"),
                            "--kind", "email"], stdin=GOOD)
        self.assertEqual(code, 2)
        self.assertIn("cannot check", err)

    def test_empty_draft_has_its_own_exit_code(self):
        code, out, err = run(["check", "--profile", self.profile, "--kind", "email"], stdin="  \n")
        self.assertEqual(code, 3)
        self.assertIn("the draft is empty", err)
        self.assertNotIn("PASS", out)

    def test_example_person_passes_their_own_profile(self):
        code, out, err = run(["check", "--profile", os.path.join(EXAMPLE, "profile.md"),
                              "--kind", "email", os.path.join(EXAMPLE, "draft-email.txt")])
        self.assertEqual(code, 0, out + err)


if __name__ == "__main__":
    unittest.main()
