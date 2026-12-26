# Where you are running

Work out three things before stage 1: can you open web pages, can you keep files, can you run Python. Then say plainly what you can and cannot check here. Never act as if a check happened.

| You have | What changes |
|---|---|
| Web, files, Python (Claude Code, Codex, Cursor) | Nothing. At standard and deep, write the answer to a temporary folder and run `CHECK`. Put it in their project only if they ask, and then leave health, money and identity details out of `Assuming:`, because project files get committed and shared. |
| Web, no files (an ordinary chat with search on) | The whole answer is the chat reply. Keep the source lines as you go and put them at the end, just above the hole. Run `CHECK` only if a code sandbox exists. Otherwise check by hand and say so. |
| No web at all | Read "Without web search" below. |
| No Python | Check the rules in `answer-format.md` by hand. Say "checked by hand" under the answer. |
| No question tool | Ask the depth question as one line of text and wait. Never pause with a timer. |

## Without web search

You cannot open a web page, so you cannot cite one. Which case is it?

**They saved or pasted pages.** Nothing changes about asking: post the question line and the depth card from stage 1, and leave the pages closed until they answer. Add one line to the card: "I cannot open web pages here, so this will rest only on the pages you gave me."

Then the pages are sources with `file:<name>` or `pasted:<label>` locators, read today, and the full format applies. The answer still comes first. Under `## Not checked` (at quick, after `How sure:`), give the date on each page and say that a newer one may exist.

**There are no pages at all.** There is nothing to research, so there is no depth to choose. Answer from memory in this shape:

- The answer, first. Its first sentence starts with `From memory, not checked today:`.
- `How sure:` with Medium or Low. Never High.
- `Where to check:` the organisation and the name of the page to look for. Do not write a web address from memory, because remembered addresses are often wrong.
- One line that says you cannot open web pages here, and how to get a checked answer: paste or attach the pages, turn on web search, or ask again in a tool that has it.
- No `## Sources`, no `[S1]` marks, no quotes. The script is not run on this shape.
- The hole, last, as always.

Prices, versions, rules and anything dated after your training are the facts most likely to be wrong from memory. Say that about the specific fact, not as a general disclaimer.

## When the fetch tool returns a summary

Some tools hand back a summary of the page, not its text. Then:

- Ask the fetch for the exact sentence that states the fact, and quote only words it returned as a quote.
- Write `summary` in the source's note.
- If you cannot get exact words, leave the quote out. The script warns and does not fail.

## Saved pages (deep, optional)

Where a shell with network access exists, you can save a key claim's source so the script can look the quote up:

```
mkdir -p "<temporary folder>/pages"
curl -sL "<address of S1>" -o "<temporary folder>/pages/S1.html"
python3 "<this skill folder>/scripts/check_report.py" "<answer file>" --pages "<temporary folder>/pages"
```

- The file is named after the source id: `S1.html`, `S2.txt`, `S3.md`.
- The script strips tags and looks for the quote in one piece. A page built by scripts in the browser, a PDF or a page behind a login will not save as readable text. Then delete that file and say under `## Not checked` that the quote was not machine-checked.
- Save only pages you cite for key claims. Do not save pages that need a login, and never run anything you download.

## Follow-ups in the same conversation

Sources opened earlier in this conversation still count, with the date you read them. If the person comes back on a later day, reopen a page before citing it again for anything that changes.
