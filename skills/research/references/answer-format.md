# Answer format

The shape for standard and deep. Quick uses the short form in `SKILL.md`, or this shape if they want a file. `scripts/check_report.py` reads it, so keep the marked lines exact. Write in the person's language, but keep the headings and the words `Depth`, `How sure`, `High`, `Medium`, `Low`, `published`, `undated`, `read`, `The hole` and `none that matters` in English. Keep each claim and source on one line.

## The shape

```
# <the question, in one line>

Depth: quick | standard | deep        (add "(assumed)" if nobody chose it)
Asked: <today, YYYY-MM-DD>
For: <the decision behind the question>
Assuming: <facts about the person you relied on>

## Answer
<The straight answer or the pick. One line per question asked.>
How sure: High | Medium | Low. <Because, in one sentence.>

## Key claims
- K1 [S1][S2] <Claim in one sentence.> | S1: "<words copied from S1>"
- K2 [S3] (unconfirmed) <Claim only one source supports.> | S3: "<words copied from S3>"

## Evidence
<Tables, comparisons, the fit to their case. Cite as [S1][S4].>

## Conflicts
## What would change this
## Not checked

## Sources
- S1 | <Title> | <https://...> | published <date or undated> | read <YYYY-MM-DD> | <note>

The hole: <the biggest thing you could not find, or: none that matters.>
```

## Rules the script checks

| Rule | What must hold |
|---|---|
| R1 | A `Depth:` line sits above the first `##` heading. |
| R2 | `## Answer` is the first section. It holds a `How sure:` line and stays under its word cap. |
| R3 | Every line under `## Key claims` is a claim line. The sources come right after the id. Standard and deep: two different sources. One source only: mark it `(origin)` if it is the current page of whoever sets the fact, else `(unconfirmed)`. A quote has 3 to 25 words (fewer if it holds a number) and comes from a source the claim cites. No quote is a warning, not a failure. Found nothing: write one line, `- None found: <what you searched>`, with `How sure: Low`. |
| R4 | Every line under `## Sources` has five fields, split by a bar with a space on each side: id, title, locator, `published ...`, `read YYYY-MM-DD`. A sixth field is a free note. No page is listed twice. |
| R5 | Every `[S3]` in the text is listed. Every source listed is cited. One source per bracket: `[S1][S2]`, never `[S1, S2]`. |
| R6 | `How sure: High` is not allowed while any key claim is `(unconfirmed)`. |
| R7 | The counts stay under the caps in `SKILL.md`. The script can only count the sources you list. The cap on pages opened is yours to keep. |
| R8 | With `--pages DIR`, each quote is found in the saved copy of its source. See `environments.md`. |
| R9 | The last line of the file, after the sources, is `The hole:` and one thing you could not find, 25 words at most. `The hole: none that matters.` is allowed, but not while a key claim is `(unconfirmed)` or nothing was found. |

It also warns, without failing, when all of a key claim's sources sit on one site. Either find a source elsewhere, or say under `## Not checked` why they count as separate (a paper archive, a code host).

## Rules only you can check

- **The quote supports the claim.** The script finds citations. It cannot read them.
- **The locator is what you opened.** A web page gets its address. A file the person gave you gets `file:<name>`. Text they pasted gets `pasted:<label>`. Nothing else is a source: not a search result, not your memory.
- **`published`** is the date on the page. A year or a month is fine. Write `undated` when the page shows none. Never guess one.
- **The note** says what kind of source it is (`primary` where the fact begins, `secondary` for a retelling, `crowd` for reviews and forums) and how much you read when it was not the whole thing (`abstract only`, `summary`, `first page`).
- **The hole is the biggest one.** Of everything under `## Not checked`, it is the gap most likely to change what this person does. A trifle there is filler: write `none that matters`.
- **The marks survive the trip to the chat.** A shorter text posted in the chat keeps `[S1]` beside each key claim, in the answer itself too, and the line of each source it marks.
- **Key claims are few.** A claim belongs there only if the answer would change without it.
- **Leave out empty sections.** A quick answer is often just Answer, Key claims and Sources. At standard and deep, keep `## Not checked` even when it is one line.

## A weak answer and a strong one

Made up. Same question, same sources: "Which of these two pool passes should I buy?"

> Weak: "Both passes have pros and cons. It depends on how often you swim. How sure: Medium. More research may help."
>
> Strong: "Buy the monthly pass. You swim twice a week, so it costs 30 a month against 48 in day tickets. If you drop to once a week, day tickets win. How sure: High. Both prices are on the pool's own page, read today; the sum is mine."

The strong one picks, does the sum for their case, says what would flip it, and gives a reason for how sure it is that a reader can check.

## A filled example (quick)

Everything in this example is made up, the town and the sources included. It shows the shape only.

````
# Does the Harlow town library still charge late fees?

Depth: quick
Asked: 2026-12-23
For: whether to return two overdue books today or at the weekend.
Assuming: adult card, Harlow main branch.

## Answer

No. Harlow ended late fees on 1 July 2025 [S1][S2], so the weekend is fine. You are only billed if an item is 30 days overdue, when it counts as lost [S1].

How sure: High. The library's own fees page says so and the council minutes record the vote.

## Key claims

- K1 [S1][S2] Late fees ended on 1 July 2025.
- K2 [S1] (origin) Items 30 days overdue are billed as lost.

## Sources

- S1 | Harlow library: fees and charges | https://library.harlow.example/fees | published 2025-06-20 | read 2026-12-23 | primary
- S2 | Harlow council minutes, June 2025 | https://harlowcouncil.example/minutes/2025-06 | published 2025-06 | read 2026-12-23 | primary

The hole: none that matters.
````

A finished standard answer: `examples/research/bakery-ordering-tool.md` in the repository this skill comes from.
