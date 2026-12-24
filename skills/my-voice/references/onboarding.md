# Setup: one sitting, about 10 minutes

Read this when there is no profile, or the person asks to set up or redo their voice. Setup can stop after any step and resume later: write what you have to the profile as you go, and mark it `status: partial` until step 5.

Every question is tappable choices where a question tool exists, otherwise a short numbered list. Never more than four questions at once, so step 3's five go as three and then two.

## Step 1. What do you write most? (1 question)

Choices: email, texts and DMs, posts, application and cover notes. More than one is fine. The first choice is the main kind, and setup is tuned to it. In the profile these are the kinds `email`, `text` (texts and DMs together), `post` and `cover note`.

## Step 2. Five samples (cap: 5 to start, more later)

Ask for five things they wrote and sent themselves, ideally of the main kind. Say in the same message: "This AI service will see what you share, like anything in this chat. Leave out anything confidential." Offer every route, and let them mix:

| Route | How |
|---|---|
| Paste | Paste messages straight into the chat |
| Files | Point to files or a folder of old essays, emails or posts |
| Google Drive | If a Drive connector is available, search with them and read only the files they pick. Otherwise ask them to download and attach |
| Write now | No samples to hand: answer three short prompts in their own words, such as "tell a friend you are running late" |

Rules for samples:

- Only text they wrote themselves and that was not drafted by an AI. Ask if unsure.
- Cut everything other people wrote before you measure or read for habits: quoted replies, forwarded text, the other side of a chat, signature blocks. Never put another person's words in the profile.
- If the samples are someone else's (a boss, a friend, a public figure), stop and say this only works with their own writing.
- Label each sample with its kind. If none match the main kind, say so plainly: the first drafts of that kind will be weaker until they add one.
- Longer documents count, but use at most 400 words from each so one essay does not drown out four emails.
- The measuring script reads plain text only. For a `.docx`, a PDF or a Google Doc, read the text with whatever file tool you have and save it as a `.txt` in a temporary folder first. Delete that folder when setup ends. Never delete their originals.
- Read samples where they are. Copy them into the profile folder only if the person agrees (`~/.my-voice/samples/`). In an ordinary chat, keep only the sentences that go in the profile.

Then measure them:

```
python3 "<this skill folder>/scripts/check_draft.py" stats "<sample 1>" "<sample 2>" ...
```

The output is a set of suggested rule lines with the numbers behind them. Treat them as suggestions to confirm in step 5, not facts. Sentence length differs by kind: when the samples mix emails with texts, run `stats` once per kind and write each band as `mean_sentence_words.<kind>`.

Then read the samples yourself, because the script counts only what its rules cover. Look for what repeats:

- **Edges:** the first words after the greeting and the last line before the sign-off.
- **Shape:** how many paragraphs, how long, one idea each or several.
- **Asking or telling:** how often a message contains a question.
- **Softeners and boosters:** words they lean on ("maybe", "just", "really") and ones they never use.
- **Mechanics:** capitals, ellipses, dashes, brackets, how they write numbers, times and dates.
- **Stock words:** how they say yes, thanks, sorry and "talk soon".
- **What they leave out:** subjects ("Running late"), greetings, sign-offs.

Write up to five habits per kind, one line each, under Habits for that kind, with the count ("4 of 5 emails open with the request"). Each must show in at least three samples of that kind, or in both if there are only two. Anything rarer is a guess: confirm it in step 5 or leave it out. Typos and spelling slips are not habits.

## Step 3. Five questions at most

Ask only what the samples cannot show. Skip any the samples already answer.

1. Who do you mostly write to? (friends, coworkers, recruiters or clients, a mix) On "a mix", compare the samples by reader. Where they differ, write the habit with its reader in front: "To recruiters: full sentences, always a sign-off."
2. Anything you never write? Offer what the samples suggest plus common ones: exclamation marks, em dashes, emoji, "I hope this finds you well".
3. How long should an email of yours usually be? Show the measured number as the first choice.
4. How do you open and close? Show the greetings and sign-offs seen in the samples.
5. Should I ask before using your voice every time, or use it always for some kinds?

## Step 4. Four pairs

Write one short message of the main kind two ways and ask which sounds more like them. Do this four times.

Make each pair differ on **one** thing the samples left unclear, and keep everything else the same. Useful axes: formal or casual, short or full, warm or direct, plain or playful. A pair that differs on several things at once teaches nothing, because the pick cannot be read.

"Neither" is a valid answer. Ask what is off in one line and move on.

## Step 5. Read back, correct, first draft

1. Write the profile from `references/profile-format.md`, with a `kinds = ...` line naming every kind from step 1.
2. Read it back in ten lines or fewer, hard rules first, as plain statements they can correct: "You never use exclamation marks. Emails run about 90 words. You open with 'Hi [name],' and close with 'Thanks,'."
3. Apply corrections. Set `status: ready`.
4. Write a real first draft straight away. If they came with a message to write, redo that one in their voice. Otherwise ask: "What do you need to send today?" Setup that ends without a draft has not been tested.

Where the profile is saved:

- Where files persist between conversations (an agent on the person's own computer): `~/.my-voice/profile.md` (or `$MY_VOICE_HOME`). Create the folder. Never put it inside a project or repository.
- Where they do not (an ordinary Claude chat, even one that shows a home folder): follow `references/chat.md`.
