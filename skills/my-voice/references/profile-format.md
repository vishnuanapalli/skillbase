# Profile format

One Markdown file, 1,200 words at most. The rules block is read by `scripts/check_draft.py`; everything else is read by you.

````markdown
# Voice profile
status: ready            # or partial
updated: 2026-01-15
main kind: email

## Rules
```rules
kinds = email ; text
banned_chars = — !
banned_phrases = I hope this finds you well ; circle back
emoji = never
bullets = never
contractions = usually
mean_sentence_words.email = 8-16
mean_sentence_words.text = 2-10
max_words.email = 130
max_words.text = 35
greeting.email = Hi {name}, ; Hey {name},
greeting.text = none
signoff.email = Thanks, ; Best,
signoff.text = none
ask.email = ask
ask.text = ask
```

## Habits
### email
- Says the point in the first two sentences.
- One request per message.
### text
- Lowercase openers, no greeting.

## Their sentences
### email
- "Quick one: can we move Thursday to 3?"
### text
- "running 10 late, grab a table"

## Change log
- 2026-01-15 setup from 5 samples (3 email, 2 text)
````

## Rule lines

One rule per line, `key = value`, each key once. Lists of phrases and patterns are separated by ` ; `. A key ending in `.<kind>` applies to that kind only; without it, the rule applies to every kind.

The script is strict about the profile: a misspelled key, kind or value stops the check with exit 2 and names the line, because a rule that is silently skipped looks like a pass.

On the draft it is a helper. It catches the common cases of each rule in the table below and misses unusual ones, so a PASS is a second pair of eyes, not a proof: reread the draft against the profile as well.

**Kinds.** Always write `kinds = email ; text` with every kind the profile uses. With that line, a kind in a key or in `--kind` that is not listed stops the check, so `max_words.emial` cannot switch a rule off quietly. Without the line the script only catches near-misses: two kinds one letter apart (`email`, `emial`) stop the check until one is fixed or both are listed, and a `--kind` with no rules of its own gets a `note:` line and the general rules only. Kind names are lower case.

**Comments.** `#` starts a comment on a line of its own, or after the value on `emoji`, `bullets`, `contractions`, `mean_sentence_words`, `max_words`, `ask` and `kinds` lines. On `banned_chars`, `banned_phrases`, `greeting` and `signoff` lines `#` is ordinary text, because people ban `#` and hashtags: put the comment on the line above. A comment left on one of those lines is an error, never a silent drop.

**Exit codes.** 0 clean. 1 a rule is broken. 2 the profile or the command is wrong. 3 the draft or the samples are missing, empty or not plain text.

| Key | Values | What the script checks |
|---|---|---|
| `kinds` | kind names | Not a rule: the list every kind in a key or in `--kind` must come from |
| `banned_chars` | single characters separated by spaces | None of them appear |
| `banned_phrases` | phrases | None appear, ignoring case, quote style and line breaks. Where a phrase starts or ends with a letter or digit it must fall on a word edge (`just` is not found in `adjust`). Punctuation (`!!`, `#blessed`) and scripts written without spaces (Chinese, Japanese, Thai, Lao, Khmer, Burmese, Tibetan) match anywhere. See the limit below for Korean and similar languages |
| `emoji` | `never`, `ok` | No emoji when `never`: every character Unicode lists as an emoji plus the symbol blocks around them, so a tick or a star counts. Digits, `#`, `*`, ©, ® and ™ count only in their emoji form |
| `bullets` | `never`, `ok` | No list lines when `never`. A line that starts with `-`, `*`, `•` or a long dash counts on its own. Other marks (`+`, `~`, `◦`, `▪`, `·`, `1.`, `(1)`, `1 -`, `a)`, `i.`, `[ ]`, or the same emoji opening each line) count when two lines in a row use the same kind of mark, or after a line ending in a colon, so "3. works for me" alone is not a list. A plus straight before a number ("+1 from me"), a `~` before a number ("~ 5 pm") and a `1 -` before a number ("5 - 6 pm") never count, nor does "+ve". Reaction emoji (faces, hearts, clapping hands, party signs) are never list marks, because people open texts with them. A last line such as `- Sam` is read as a signature when its words are capitalised, or when it matches a `signoff` pattern; after a line ending in a colon it is always a list |
| `contractions` | `always`, `usually`, `rarely`, `never` | `always`: no "do not", "had not", "I am" and similar, no "I have", "we have", "you have" or "they have" before a past participle ("I have sent it"; "I have a dog" and "I have limited time" are left alone). A participle that also describes a noun (`left`, `paid`, `read`, `frozen`, any -ed word) counts only before a word such as "it", "the", "my" or "to", or at a clause end, so "I have read your note" is caught, "I have read receipts on" is left alone and "I have attached two files" is missed. Questions ("Do you have written notes?") are left alone, and no "where is", "how is", "when is", "why is", "there is" or "here is" where it opens a clause ("Where is the file?"). A positive form is left alone at the end of a clause, straight after a wh-word, "than" or "as" ("I know where it is now"), and where "there" or "here" is a place ("The link there is broken"). `never`: no "don't", "I'm". The middle two are guidance for you and are not checked |
| `mean_sentence_words` | `low-high` | Average sentence length falls in the band (greeting, sign-off and name lines are left out). Not checked on a draft with fewer than 4 sentences: three sentences have no average worth holding to, and `max_words` already limits length. Texts and emails differ, so write one band per kind (`mean_sentence_words.text`), measured from that kind's samples alone. A low end of 1 leaves only the top checked, which suits texts made of one-word replies |
| `max_words` | whole number | Word count at or under it. In scripts written without spaces each character counts as one word, and `stats` counts the same way, so take the number from the person's own samples |
| `greeting` | patterns, or `none` | First line matches one pattern (`{name}` stands for any name), or there is no greeting |
| `signoff` | patterns, or `none` | One of the last four lines matches. With `none`: no closing line near the end of a message of two or more lines. A closing line is a closing word or phrase alone ("Thanks,", "Thanks again,", "Best,", "Love,", "ty", "xo") or with one or two words that read as a name ("thanks, sam", "thanks sam", "Cheers, Sam Rivera"). When an ordinary word follows ("thanks, noted", "thanks, got it", "thanks, tomorrow works") the line is a sentence. The script's list of ordinary words is short, so an unusual one can be taken for a name ("love pizza" reads as a sign-off; "love hiking" and "love u" do not) |
| `ask` | `ask`, `always`, `never` | Not checked. Tells you whether to ask before using the voice. Write `always` or `never` only when the person chose it. No line means `ask` |

Only write a rule the person confirmed or the samples show at least three times. A habit seen less often goes under Habits, and only once the person confirms it, because a wrong hard rule makes every draft worse.

## Known limit: languages that attach endings to a word

`banned_phrases` needs a word edge where a phrase starts or ends with a letter. That is right for English and wrong for Korean, and for Turkish, Finnish, Hungarian and other languages that put spaces between words but attach endings to them. Banning `확인` does not catch `확인했습니다`, because the script sees one longer word. It is not fixed: telling a stem from the start of an unrelated word needs a dictionary, which this script does not have.

What works today: list each form you want banned (`banned_phrases = 확인 ; 확인했습니다`), and say in Habits what the rule is for, so the draft follows it even where the script cannot check.

## Keeping it small

- Three example sentences per kind at most. Replace the oldest. Sentences, never whole messages, with names and numbers swapped for [name] and [number].
- If `updated:` is more than 6 months old, offer once to refresh it with two new samples.
- Habits: five lines per kind at most. If two habits conflict, keep the newer one.
- Change log: one line per change. Trim to the last 20.
