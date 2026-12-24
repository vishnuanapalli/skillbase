# Voice profile
status: ready
updated: 2026-12-22
main kind: email

Sam Rivera is a made-up person. This profile shows the format and is never used as evidence that the skill works.

## Rules
```rules
kinds = email ; text
banned_chars = — !
banned_phrases = I hope this finds you well ; circle back ; touch base
emoji = never
bullets = never
contractions = always
mean_sentence_words.email = 6-14
# texts are fragments ("ok. sure. yes."), so the low end is 1 and only the top is checked
mean_sentence_words.text = 1-12
max_words.email = 110
max_words.text = 30
greeting.email = Hi {name}, ; Hey {name},
greeting.text = none
signoff.email = Thanks, ; Talk soon,
signoff.text = none
ask.email = ask
ask.text = always
```

## Habits
### email
- Says what is needed in the first two sentences.
- One request per message, with a day or time attached.
- Ends on the next step, not on a pleasantry.
### text
- No greeting, no sign-off, lowercase start.
- Short fragments, often without a full stop.

## Their sentences
### email
- "Quick one. Can we move Thursday's review to 3?"
- "I'll send the numbers tonight so you have them before the call."
### text
- "running 10 late, grab a table"

## Change log
- 2026-12-22 written by hand as the public example
- 2026-12-23 text band 2-12 changed to 1-12: one-word replies are in this voice
