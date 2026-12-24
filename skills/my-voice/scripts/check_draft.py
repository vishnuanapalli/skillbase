#!/usr/bin/env python3
"""Check a draft against a My Voice profile, or measure writing samples.

  check_draft.py check --profile PROFILE.md --kind email [DRAFT.txt]   (reads stdin without a file)
  check_draft.py stats SAMPLE.txt [SAMPLE.txt ...]

check  prints one line per broken rule. It never guesses at the profile: a rule it does not
       understand stops the check instead of passing. On the draft it catches the common
       cases of each rule. It is a second pair of eyes, not a proof: a PASS means none of
       those cases was found, so the draft is still reread against the profile.
stats  prints measured habits as suggested rule lines, to confirm with the person.

Exit codes: 0 = clean. 1 = a rule is broken. 2 = the profile or the command is wrong (missing
profile, unknown rule name, value or kind). 3 = the draft or the samples cannot be used (missing,
not plain text, or empty).

Plain text only: extract text from .docx, .pdf or web pages before passing it in.
Standard library only. Reads files and writes nothing.
"""
import argparse
import re
import sys
import unicodedata
from collections import Counter

EXIT_BROKEN, EXIT_PROFILE, EXIT_DRAFT = 1, 2, 3
KNOWN = {"banned_chars", "banned_phrases", "emoji", "bullets", "contractions",
         "mean_sentence_words", "max_words", "greeting", "signoff", "ask", "kinds"}
# Values of these keys are the person's own text, so `#` in them is text, never a comment.
TEXT_KEYS = {"banned_chars", "banned_phrases", "greeting", "signoff"}
# With fewer sentences than this a mean says nothing about a habit, so the band is not checked:
# "On my way." is not too short, and one long sentence is not a long average. max_words still
# catches a message that is simply too long.
MIN_BAND_SENTENCES = 4
CHOICES = {
    "emoji": {"never", "ok"},
    "bullets": {"never", "ok"},
    "contractions": {"always", "usually", "rarely", "never"},
    "ask": {"ask", "always", "never"},
}

# Every character Unicode lists as an emoji, plus the symbol blocks around them (dingbats,
# miscellaneous symbols and technical signs, so a tick or a star counts too). Digits, #, *,
# the copyright, registered and trade mark signs count only in emoji form, which the
# variation selector U+FE0F and the keycap U+20E3 mark.
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u203C\u2049\u2139"
    "\u2194-\u2199\u21A9\u21AA\u24C2\u25AA\u25AB\u25B6\u25C0\u25FB-\u25FE\u2934\u2935"
    "\u3030\u303D\u3297\u3299\uFE0F\u20E3]")
# A line that starts with one of these marks is a list item on its own.
BULLET = re.compile(r"^\s*[-*\u2022\u2013\u2014]\s+\S")
# These marks make a list only in company: two lines running with the same kind of mark, or
# one line after an intro that ends in a colon. Alone, "3. works for me" is a time and
# "+1 from me" is a vote, so neither is a list. A plus counts with a space after it or a
# letter ("+milk"), never with a number. "1 - milk" counts, "5 - 6 pm" (a number after the
# dash) does not. A line that opens with an emoji is marked by that emoji, so only two lines
# running with the same one make a list.
SOFT_MARKS = (
    ("plus", re.compile(r"^\s*\+(?:\s+\S|(?!ve\b)[^\W\d_])", re.I)),
    ("tilde", re.compile(r"^\s*~\s+(?!\d)\S")),
    ("symbol", re.compile("^\\s*[\u25e6\u25aa\u25ab\u00b7\u2219\u30fb\u2023\u2043\u25cf\u25cb\u25a0\u25a1"
                          "\u25b8\u25b9\u25ba\u25b6\u2192\u27a4\u2713\u2714\u2610\u2611]\\s+\\S")),
    ("number", re.compile(r"^\s*(?:(?:\d+[.)]|\(\d+\))\s+\S|\d+\s+[-\u2013\u2014]\s+(?!\d)\S|"
                          r"\d\ufe0f?\u20e3\s*\S)")),
    ("letter", re.compile(r"^\s*(?:[A-Za-z][.)]|[ivxIVX]{2,4}[.)]|\((?:[A-Za-z]|[ivxIVX]{2,4})\))\s+\S")),
    ("box", re.compile(r"^\s*\[[ xX]?\]\s+\S")),
)
# Faces, hearts, clapping hands and party signs open a line as a reaction, so they never mark a list.
REACTION = ("[\U0001F600-\U0001F64F\U0001F910-\U0001F92F\U0001F970-\U0001F97A\U0001FAE0-\U0001FAEF"
            "\U0001FAF6\U0001F44D-\U0001F44F\U0001F480\U0001F389\U0001F38A\U0001F493-\U0001F49F\u2763\u2764]")
EMOJI_MARK = re.compile(r"^\s*(?!%s)(%s)[\ufe0f\U0001F3FB-\U0001F3FF]*\s+\S" % (REACTION, EMOJI.pattern))
APOS = "['\u2019]"
CONTRACTED = re.compile(
    r"\b(?:\w+n" + APOS + r"t|\w+" + APOS + r"(?:re|ve|ll|d|m)|"
    r"(?:it|that|there|here|what|who|he|she|let)" + APOS + r"s)\b",
    re.I,
)
# Written-out forms that could have been contracted. A form at the end of a clause
# ("as tired as I am.") cannot be contracted, so the lookahead leaves it alone. "I have",
# "you have" and the like contract only as a helping verb ("I have sent it"), not as a main
# verb ("so you have them"): PERFECT below tells the two apart by the word that follows.
NEGATIVE = re.compile(
    r"\b(?:do not|does not|did not|cannot|can not|will not|would not|should not|could not|"
    r"is not|are not|was not|were not|have not|has not|had not|must not|might not|need not|"
    r"shall not)\b", re.I)
NOT_CLAUSE_END = r"\b(?!\s*(?:[.,;:!?)]|$))"
EXPANDED = re.compile(
    r"\b(?:I am|I will|I would|we are|we will|we would|you are|you will|"
    r"you would|they are|they will|he is|she is|he will|she will|it is|that is|"
    r"what is|who is|let us)" + NOT_CLAUSE_END,
    re.I | re.M,
)
# "I have sent it", "they have left", "we have already paid": a helping "have" before a past
# participle. An -ed word counts only before an object word or a clause end, because "I have
# limited time" and "we have mixed feelings" hold a main verb and an adjective. What this
# misses on purpose: any other subject ("who have", "the others have") and "who are".
IRREGULAR = (
    "been|sent|got|gotten|gone|done|made|seen|had|said|told|heard|put|met|kept|won|held|brought|"
    "bought|taught|caught|come|become|begun|shown|taken|given|eaten|chosen|risen|woken|stood|"
    "understood|slept|meant|flown|thrown|sung|swum")
# These also stand before a noun ("frozen peas", "paid leave", "read receipts", "left-handed
# scissors"), so like an -ed word they count only before an AFTER_ED word or a clause end.
DOUBLE = (
    "left|found|read|paid|lost|thought|built|felt|spent|run|known|grown|written|spoken|broken|"
    "forgotten|fallen|driven|proven|hidden|beaten|frozen|stolen|sold|led|laid|worn|drawn|drunk|"
    "set|cut|hit|quit|shut")
AFTER_ED = (
    "it|them|him|her|you|us|me|the|a|an|my|your|our|their|his|its|this|that|these|those|to|for|"
    "with|up|out|in|on|off|over|at|by|from|but|so|everything|everyone|all|both|some|about|into|"
    "since|here|there|already")
NOT_ED = "need|seed|speed|weed|feed|indeed|hundred|shed|sacred|naked|wicked|beloved|fred|jared|ahmed"
PERFECT = re.compile(
    r"\b(?:I|we|you|they) have\s+"
    r"(?:(?:just|already|never|always|also|only|still|even|really|now|since|often|finally|long)\s+)?"
    r"(?:(?:" + IRREGULAR + r")\b(?!-)|(?:(?:" + DOUBLE + r")|(?!(?:" + NOT_ED + r")\b)(?-i:[a-z]{2,}ed))\b"
    r"(?=\s*(?:[.,;:!?)]|$)|\s+(?:" + AFTER_ED + r")\b))",
    re.I | re.M)
# "Do you have written notes?" and "Should I have sent it?" do not contract.
AFTER_AUX = re.compile(
    r"\b(?:do|did|should|could|would|might|may|must|will|can)(?:n['\u2019]t)?\s+$", re.I)
# These contract only where they open a clause: "Where is the file?" and "There is a problem."
# do, "the question of when is still open" and "The link there is broken." do not.
OPENING = re.compile(r"\b(?:where|when|why|how|there|here) is" + NOT_CLAUSE_END, re.I | re.M)
OPENS_CLAUSE = re.compile(
    r"(?:^|[.!?;:,(\[\"\u201c\u201d\u2014\u2013\n-]|"
    r"\b(?:and|but|or|so|because|if|that|then|think|thinks|thought|know|knows|knew|guess|hope|"
    r"believe|sure|say|says|said|means|like|maybe|yes|no|well|ok|okay|also|now|since|though|"
    r"although|unless|while|hey|hi|oh|sorry|thanks|please))[ \t]*$", re.I)
# After one of these words a written-out form is often the only natural one ("I know where it
# is now", "taller than he is", "as it is"), so `contractions = always` leaves it alone.
AFTER_WH = re.compile(
    r"\b(?:where|what|who|whom|when|why|how|which|whether|wherever|whatever|whoever|whenever|"
    r"however|than|as)\s+$", re.I)
GREETING = re.compile(
    r"^(?:hi|hey|hello|dear|good (?:morning|afternoon|evening))(?=[\s,!.:]|$)", re.I)
# A closing word or phrase. A line is a sign-off when nothing follows it, or one or two words
# that read as a name: "Thanks,", "thanks, sam", "thanks sam", "Cheers, Sam Rivera". When an
# ordinary word follows ("thanks, noted", "thanks, got it", "thanks, tomorrow works",
# "Thanks for the update") the line is a sentence. Telling a name from a word needs a list;
# NOT_A_NAME holds the common ones, so an unusual word can still be taken for a name.
CLOSER = re.compile(
    r"^(?i:thanks(?: again| so much| a lot| a million| in advance)?|"
    r"thank you(?: again| so much| very much)?|many thanks|thx|best wishes|best regards|"
    r"all the best|best|kind regards|warm regards|regards|cheers|sincerely|"
    r"yours(?: truly| sincerely)?|warmly|talk soon|speak soon|take care|"
    r"lots of love|much love|love|tysm|ty|xoxo|xo|xx)(?![\w'\u2019])")
# Without a comma these also open a sentence: "love hiking", "love u", "xx large please".
CASUAL = {"love", "ty", "tysm", "xoxo", "xo", "xx"}
LOVED = {"u", "ya", "y'all", "y\u2019all", "both", "all", "everything", "everyone", "life", "dogs"}
NAME_WORD = re.compile(r"^[^\W\d_][\w.'\u2019-]*$")
NOT_A_NAME = frozenset("""
a an the and or but so if as at by for from in into of off on onto out over to up with without
about after before until than then that this these those there here it its it's i i'm i'll i've
i'd we we'll we're we've you you're you'll you've your yours he she they them him her me my our
us not no yes yep yeah nope ok okay
is are was were be been am do does did done have has had got get gets go going gone come coming
see seen saw know knew think thought need needed want wanted like liked love loved work works
worked working help helps helped sound sounds look looks seem seems feel feels make makes mean
means can could would should might must shall let lets let's check send call try fix ask tell
update share confirm reply follow bring take give keep find wait stop start pay book meet join
leave finish review
noted received understood appreciated confirmed agreed sorted fixed sent booked paid found heard
read tried made
again also anyway too though tho really very much lot lots just still already now later soon
today tonight tomorrow yesterday monday tuesday wednesday thursday friday saturday sunday
great good fine perfect cool nice awesome lovely brilliant sure right wrong true same enough more
most less sorry hopefully definitely
case bet time part option way thing guess idea plan day one practice friend bit luck choice price
place route answer result version ever yet
""".split())
NAME_LINE = re.compile(r"^[-\u2013\u2014]\s*[^\W\d_][\w .'-]*$")
# Scripts written without spaces between words: Thai, Lao, Tibetan, Burmese, Khmer, Japanese
# kana and Chinese characters. There a "word" cannot be found without a dictionary, so each
# character counts as one, and a banned phrase matches anywhere.
NO_SPACE = ("\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u31f0-\u31ff"
            "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003ffff")
NO_SPACE_CHAR = re.compile("[%s]" % NO_SPACE)
WORD = re.compile(r"(?=\w)[%s]|[^\W_%s]+(?:['\u2019][^\W_%s]+)?" % (NO_SPACE, NO_SPACE, NO_SPACE))
SENTENCE_END = ".!?\u3002\uff01\uff1f\u0964\u0965"
SENTENCE_SPLIT = re.compile(r"(?<=[.!?\u0964\u0965])\s+|(?<=[\u3002\uff01\uff1f])\s*|\n+")
BAND = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*$")
RULES_BLOCK = re.compile(r"^```rules[ \t]*\r?\n(.*?)^```", re.S | re.M)


class ProfileError(Exception):
    """The profile or the command line is wrong. Exit 2."""


class DraftError(Exception):
    """The draft or the samples cannot be used. Exit 3."""


def norm_kind(kind):
    return " ".join(kind.lower().split())


def edit_distance(a, b):
    """Edits to turn a into b; swapping two neighbouring letters counts as one."""
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            best = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                best = min(best, prev2[j - 2] + 1)
            row.append(best)
        prev2, prev = prev, row
    return prev[-1]


def look_alike(a, b):
    distance = edit_distance(a, b)
    return distance == 1 or (distance == 2 and min(len(a), len(b)) >= 6)


def one_char(token):
    """True for a single character, with or without marks that attach to it."""
    base = [ch for ch in token if not unicodedata.category(ch).startswith("M")]
    return len(base) == 1 or (not base and len(token) == 1)


def parse_rules(profile_text):
    """Return {key: value} from the ```rules block. Anything it cannot read is an error:
    a rule that is silently skipped looks like a pass."""
    match = RULES_BLOCK.search(profile_text)
    if not match:
        raise ProfileError("no ```rules block found in the profile")
    rules, where = {}, {}
    for number, raw in enumerate(match.group(1).splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ProfileError("rules line %d has no '=': %s" % (number, line))
        key, value = (part.strip() for part in line.split("=", 1))
        base, dot, kind = key.partition(".")
        base, kind = base.strip().lower(), norm_kind(kind)
        if base not in KNOWN:
            raise ProfileError("rules line %d: unknown rule %r (known: %s)"
                               % (number, base, ", ".join(sorted(KNOWN))))
        if dot and (not kind or base == "kinds"):
            raise ProfileError("rules line %d: %r needs a kind after the dot, as in max_words.email"
                               % (number, key) if base != "kinds" else
                               "rules line %d: the kinds line takes no kind of its own" % number)
        if base in TEXT_KEYS:
            # No comments on these lines: `#` may be a character or a hashtag the person bans.
            if base != "banned_chars" and re.search(r"(?:^|\s)#(?:\s|$)", value):
                raise ProfileError("rules line %d: a `#` on its own inside %s. Comments go on their "
                                   "own line here; to ban the character use banned_chars" % (number, base))
            long = [token for token in value.split() if not one_char(token)]
            if base == "banned_chars" and long:
                raise ProfileError("rules line %d: banned_chars takes single characters separated by "
                                   "spaces, got %r. Phrases go in banned_phrases; comments go on "
                                   "their own line here" % (number, long[0]))
        else:
            value = re.sub(r"(?:^|\s)#.*$", "", value).strip()
        if not value:
            raise ProfileError("rules line %d: %r has no value" % (number, key))
        if base in CHOICES:
            value = value.lower()
            if value not in CHOICES[base]:
                raise ProfileError("rules line %d: %s must be one of %s, got %r"
                                   % (number, base, ", ".join(sorted(CHOICES[base])), value))
        if base == "max_words" and not value.isdigit():
            raise ProfileError("rules line %d: max_words must be a whole number, got %r" % (number, value))
        if base == "mean_sentence_words" and not BAND.match(value):
            raise ProfileError("rules line %d: mean_sentence_words must look like 8-16, got %r"
                               % (number, value))
        name = base + ("." + kind if kind else "")
        if name in rules:
            raise ProfileError("rules line %d: %r is set twice (first on line %d)"
                               % (number, name, where[name]))
        rules[name], where[name] = value, number
    if not [name for name in rules if name != "kinds"]:
        raise ProfileError("the rules block is empty")
    check_kinds(rules, where)
    return rules


def listed_kinds(rules):
    """Kinds named on the `kinds = ...` line, or None when the profile has no such line."""
    if "kinds" not in rules:
        return None
    return [norm_kind(kind) for kind in items(rules["kinds"])]


def check_kinds(rules, where):
    """A misspelled kind in a key (max_words.emial) would switch that rule off without a
    word. With a kinds line every kind must be on it. Without one, two kinds that differ by
    a letter stop the check until one is fixed or both are listed."""
    used = kinds_with_rules(rules)
    listed = listed_kinds(rules)
    if listed is not None:
        for name in sorted(rules, key=where.get):
            kind = name.partition(".")[2]
            if kind and kind not in listed:
                near = [k for k in listed if look_alike(kind, k)]
                raise ProfileError("rules line %d: kind %r is not on the kinds line (%s)%s"
                                   % (where[name], kind, ", ".join(listed),
                                      ". Did you mean %r?" % near[0] if near else ""))
        return
    for index, first in enumerate(used):
        for second in used[index + 1:]:
            if look_alike(first, second):
                raise ProfileError(
                    "kinds %r and %r look alike. If one is a typo, fix it. If both are real, "
                    "add the line: kinds = %s" % (first, second, " ; ".join(used)))


def items(value):
    return [part.strip() for part in value.split(";") if part.strip()]


def rule_for(rules, name, kind):
    """A kind-specific rule wins over the general one."""
    return rules.get("%s.%s" % (name, norm_kind(kind)), rules.get(name))


def kinds_with_rules(rules):
    return sorted({key.split(".", 1)[1] for key in rules if "." in key})


def kind_note(rules, kind):
    """A warning when the profile has kind-specific rules but none for this kind."""
    listed = listed_kinds(rules)
    if listed is not None and norm_kind(kind) not in listed:
        raise ProfileError("kind %r is not one of this profile's kinds (%s): use one of those"
                           % (norm_kind(kind), ", ".join(listed)))
    known = kinds_with_rules(rules)
    near = [k for k in known if norm_kind(kind) not in known and look_alike(norm_kind(kind), k)]
    if listed is None and near:
        raise ProfileError("kind %r has no rules but %r does, and they look alike. Fix the one "
                           "that is a typo, in the profile or in --kind" % (norm_kind(kind), near[0]))
    if known and norm_kind(kind) not in known:
        return ("note: no rules specific to kind %r; only general rules were checked "
                "(kinds with rules: %s)" % (norm_kind(kind), ", ".join(known)))
    return None


def words(text):
    """Words of the text. Marks that attach to a letter (accents typed separately, Hindi vowel
    signs, Thai tone marks) are dropped first, or they would split one word into several."""
    plain = "".join(ch for ch in text
                    if ch not in "\u200c\u200d" and not unicodedata.category(ch).startswith("M"))
    return WORD.findall(plain)


def is_blank(text):
    """True when nothing in the text would show: no letter, digit, symbol or punctuation."""
    return not any(unicodedata.category(ch)[0] not in "ZC" for ch in text)


def lines_of(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def sentences(text):
    """Sentences of the body. Greeting, sign-off and name lines are left out,
    or "Hi Dana," and "Thanks," would drag every average down."""
    kept = []
    for line in lines_of(text):
        short_label = len(words(line)) <= 3 and line[-1] not in SENTENCE_END
        if line.endswith(",") or short_label:
            continue
        kept.append(line)
    parts = SENTENCE_SPLIT.split("\n".join(kept))
    return [part for part in parts if part and words(part)]


def mean_sentence_words(text):
    """Mean words per sentence, or None when the text has no full sentence."""
    found = sentences(text)
    if not found:
        return None
    return sum(len(words(s)) for s in found) / len(found)


def wordish(ch):
    return ch == "_" or ch.isalnum() or unicodedata.category(ch).startswith("M")


def spaced(ch):
    """A letter or digit of a script that puts spaces between its words."""
    return wordish(ch) and not NO_SPACE_CHAR.match(ch)


def phrase_in(phrase, flat):
    """True when the phrase appears in the flattened text as whole words. An edge of the
    phrase needs a word boundary only where a boundary can exist: "just" is not found inside
    "adjust", but "!!" is found in "wow!!", and a Japanese phrase is found inside a sentence."""
    target = flatten(phrase)
    start = flat.find(target) if target else -1
    while start != -1:
        end = start + len(target)
        left = not spaced(target[0]) or start == 0 or not spaced(flat[start - 1])
        right = not spaced(target[-1]) or end == len(flat) or not spaced(flat[end])
        if left and right:
            return True
        start = flat.find(target, start + 1)
    return False


def flatten(text):
    """Lower case, straight quotes, three dots for the ellipsis sign, single spaces."""
    text = unicodedata.normalize("NFC", text)
    for curly, straight in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'),
                            ("\u2026", "...")):
        text = text.replace(curly, straight)
    return " ".join(text.lower().split())


def written_out(text):
    """Forms that could have been contracted. Negatives always count ("they do not."). A positive
    form straight after a wh-word, "than" or "as" does not ("where it is now"). "Where is",
    "how is", "there is" and the like count only where they open a clause."""
    found = [(m.start(), m.group(0)) for m in EXPANDED.finditer(text)]
    found += [(m.start(), m.group(0)) for m in OPENING.finditer(text) if OPENS_CLAUSE.search(text[:m.start()])]
    positive = [form for start, form in sorted(found) if not AFTER_WH.search(text[:start])]
    # "what I have done" contracts as well as "I have done", so AFTER_WH does not apply here.
    perfect = [" ".join(m.group(0).split()[:2]) for m in PERFECT.finditer(text)
               if not AFTER_AUX.search(text[max(0, m.start() - 20):m.start()])]
    return NEGATIVE.findall(text) + positive + perfect


def is_signoff(line):
    """True for a closing word or phrase with nothing after it, or with a name after it."""
    match = CLOSER.match(line)
    if not match or line.rstrip().endswith("?"):
        return False
    tail = [word.strip(",.!;:-\u2013\u2014") for word in line[match.end():].split()]
    tail = [word for word in tail if word]
    if tail and match.group(0).lower() in CASUAL and "," not in line[match.end():]:
        if tail[1:] and tail[1].lower() not in ("x", "xx") and not all(word[0].isupper() for word in tail):
            return False
        if match.group(0).lower() == "love" and (tail[0].lower() in LOVED or tail[0].endswith("ing")):
            return False
    return len(tail) <= 2 and all(NAME_WORD.match(word) and word.lower() not in NOT_A_NAME for word in tail)


def mark_kind(line):
    """The kind of list mark a line starts with: "dash", one of the SOFT_MARKS names, the emoji
    it opens with ("emoji \u2705"), or None."""
    if BULLET.match(line):
        return "dash"
    kind = next((name for name, pattern in SOFT_MARKS if pattern.match(line)), None)
    if kind is None:
        opener = EMOJI_MARK.match(line)
        if opener:
            kind = "emoji " + opener.group(1)
    return kind


def list_lines(body, closers=()):
    """Indexes of the lines that are list items. A dash, star or dot counts on its own, unless
    it is a signature. Any other mark counts beside a line with the same kind of mark, or
    after an intro line that ends in a colon."""
    kinds = [mark_kind(line) for line in body]
    found = []
    for index, kind in enumerate(kinds):
        if kind == "dash":
            listed = not dash_signature(body, index, closers)
        else:
            beside = kind in kinds[max(0, index - 1):index] + kinds[index + 1:index + 2]
            listed = kind is not None and (beside or (index > 0 and body[index - 1].rstrip().endswith((":", "\uff1a"))))
        if listed:
            found.append(index)
    return found


def signoff_line(body):
    """The sign-off line near the end, or None. "Thanks!" followed by a sentence is not one."""
    for index in range(max(1, len(body) - 3), len(body)):
        rest = body[index + 1:]
        if is_signoff(body[index]) and all(
                len(words(line)) <= 3 and line[-1] not in SENTENCE_END for line in rest):
            return body[index]
    return None


def dash_signature(body, index, closers):
    """True when the last line is a name after a dash ("- Sam"), not a one-item list.
    A line after an intro that ends in a colon is a list. So is a dash line in lower case
    ("- milk"), unless the profile's own sign-off pattern is written that way."""
    line = body[index]
    if index != len(body) - 1 or index == 0 or not NAME_LINE.match(line) or len(words(line)) > 3:
        return False
    before = body[index - 1]
    if mark_kind(before) or before.rstrip().endswith((":", "\uff1a")):
        return False
    if any(closer.match(line) for closer in closers):
        return True
    names = re.sub(r"^[-\u2013\u2014]\s*", "", line).split()
    return all(name[0].isupper() for name in names)


def pattern_regex(pattern):
    escaped = re.escape(pattern).replace(re.escape("{name}"), r".+?")
    return re.compile("^" + escaped + "$", re.I)


def check(rules, kind, text):
    """Return a list of human-readable violations (empty = clean)."""
    problems = []
    body = lines_of(text)

    value = rule_for(rules, "banned_chars", kind)
    if value:
        for char in value.split():
            count = text.count(char)
            if count:
                problems.append("banned_chars: %r appears %d time(s)" % (char, count))

    value = rule_for(rules, "banned_phrases", kind)
    if value:
        flat = flatten(text)
        for phrase in items(value):
            if phrase_in(phrase, flat):
                problems.append("banned_phrases: %r appears" % phrase)

    if rule_for(rules, "emoji", kind) == "never" and EMOJI.search(text):
        problems.append("emoji: never, but the draft has emoji")

    if rule_for(rules, "bullets", kind) == "never":
        closers = [pattern_regex(p) for p in items(rule_for(rules, "signoff", kind) or "")]
        count = len(list_lines(body, closers))
        if count:
            problems.append("bullets: never, but %d line(s) are bulleted or numbered" % count)

    value = rule_for(rules, "contractions", kind)
    if value == "always":
        found = written_out(text)
        if found:
            problems.append("contractions: always, but found %r" % found[0])
    elif value == "never":
        found = CONTRACTED.findall(text)
        if found:
            problems.append("contractions: never, but found %r" % found[0])

    value = rule_for(rules, "max_words", kind)
    if value:
        try:
            limit = int(value)
        except ValueError:
            raise ProfileError("max_words must be a number, got %r" % value)
        count = len(words(text))
        if count > limit:
            problems.append("max_words: %d words, limit %d" % (count, limit))

    value = rule_for(rules, "mean_sentence_words", kind)
    if value:
        match = BAND.match(value)
        if not match:
            raise ProfileError("mean_sentence_words must look like 8-16, got %r" % value)
        low, high = float(match.group(1)), float(match.group(2))
        mean = mean_sentence_words(text)
        # A short message has no average worth checking: see MIN_BAND_SENTENCES.
        if len(sentences(text)) < MIN_BAND_SENTENCES:
            mean = None
        if mean is not None and not low <= mean <= high:
            problems.append("mean_sentence_words: %.1f, expected %s" % (mean, value.strip()))

    value = rule_for(rules, "greeting", kind)
    if value and body:
        first = body[0]
        if value.lower() == "none":
            if GREETING.match(first):
                problems.append("greeting: none, but the draft opens with %r" % first)
        elif not any(pattern_regex(p).match(first) for p in items(value)):
            problems.append("greeting: first line %r matches none of: %s" % (first, value))

    value = rule_for(rules, "signoff", kind)
    if value and body:
        tail = body[-4:]
        if value.lower() == "none":
            found = signoff_line(body)
            if found:
                problems.append("signoff: none, but the draft ends with %r" % found)
        elif not any(pattern_regex(p).match(line) for p in items(value) for line in tail):
            problems.append("signoff: last lines match none of: %s" % value)

    return problems


def contraction_label(text):
    contracted = len(CONTRACTED.findall(text))
    expanded = len(written_out(text))
    total = contracted + expanded
    if total < 5:
        return "unknown", contracted, expanded
    rate = contracted / total
    if rate >= 0.95:
        return "always", contracted, expanded
    if rate >= 0.6:
        return "usually", contracted, expanded
    if rate > 0.05:
        return "rarely", contracted, expanded
    return "never", contracted, expanded


def stats(texts):
    """Return suggested rule lines measured from sample texts."""
    joined = "\n\n".join(texts)
    out = ["# measured from %d sample(s): confirm each line with the person" % len(texts)]

    counts = sorted(len(words(t)) for t in texts)
    out.append("# words per sample: min %d, median %d, max %d"
               % (counts[0], counts[len(counts) // 2], counts[-1]))

    mean = mean_sentence_words(joined)
    if mean is None:
        out.append("# mean_sentence_words: no full sentences in these samples")
    else:
        out.append("mean_sentence_words = %d-%d   # measured mean %.1f over every sample given; texts and "
                   "emails differ, so measure one kind at a time and write mean_sentence_words.<kind>"
                   % (max(1, round(mean * 0.7)), round(mean * 1.3), mean))

    label, contracted, expanded = contraction_label(joined)
    if label == "unknown":
        out.append("# contractions: too few cases to tell (%d contracted, %d written out)"
                   % (contracted, expanded))
    else:
        out.append("contractions = %s   # %d contracted, %d written out"
                   % (label, contracted, expanded))

    emoji = len(EMOJI.findall(joined))
    out.append("emoji = %s   # %d seen" % ("never" if emoji == 0 else "ok", emoji))

    bullets = sum(len(list_lines(lines_of(text))) for text in texts)
    out.append("bullets = %s   # %d bulleted line(s)" % ("never" if bullets == 0 else "ok", bullets))

    unused = [name for name, char in (("em dash", "\u2014"), ("exclamation mark", "!"),
                                      ("semicolon", ";")) if char not in joined]
    if unused:
        out.append("# never used in these samples (ask before banning): " + ", ".join(unused))

    greetings, signoffs = Counter(), Counter()
    for text in texts:
        body = lines_of(text)
        if not body:
            continue
        if GREETING.match(body[0]) and len(words(body[0])) <= 5:
            greetings[body[0]] += 1
        for line in body[-3:]:
            if is_signoff(line):
                signoffs[line] += 1
    for name, counter in (("greetings", greetings), ("sign-offs", signoffs)):
        seen = ", ".join("%r x%d" % pair for pair in counter.most_common(3)) or "none"
        out.append("# %s seen: %s" % (name, seen))
    return out


def read(path, error):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except UnicodeDecodeError:
        raise error("%s is not plain text: extract the text first" % path)
    except OSError as problem:
        raise error("cannot read %s (%s)" % (path, problem.strerror or problem))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_check = sub.add_parser("check", help="check a draft against the profile's rules")
    p_check.add_argument("--profile", required=True)
    p_check.add_argument("--kind", required=True)
    p_check.add_argument("draft", nargs="?")
    p_stats = sub.add_parser("stats", help="measure writing samples")
    p_stats.add_argument("samples", nargs="+")
    args = parser.parse_args(argv)

    try:
        if args.command == "stats":
            texts = [t for t in (read(p, DraftError) for p in args.samples) if words(t)]
            if not texts:
                raise DraftError("the samples contain no words")
            print("\n".join(stats(texts)))
            return 0
        rules = parse_rules(read(args.profile, ProfileError))
        note = kind_note(rules, args.kind)
        text = read(args.draft, DraftError) if args.draft else sys.stdin.read()
        if is_blank(text):
            raise DraftError("the draft is empty: there is nothing to check")
        problems = check(rules, args.kind, text)
    except ProfileError as error:
        print("cannot check, the profile or the command is wrong: %s" % error, file=sys.stderr)
        return EXIT_PROFILE
    except DraftError as error:
        print("cannot check, the draft cannot be used: %s" % error, file=sys.stderr)
        return EXIT_DRAFT

    if note:
        print(note)
    if problems:
        print("\n".join(problems))
        print("FAIL %d rule(s) broken" % len(problems))
        return EXIT_BROKEN
    print("PASS no rule broken for kind %r" % norm_kind(args.kind))
    return 0


if __name__ == "__main__":
    sys.exit(main())
