# The state file

One per project: `STATUS.md` at the root, unless `.handoff.json` names another. If the project already has a `STATUS.md` that is not in this shape, leave it alone and name another. Every new chat reads it first, whole. So it is short, and it points to detail instead of holding it.

## Rules, section by section

| Part | What goes in | What the check wants |
|---|---|---|
| Top | A title, and `Saved: YYYY-MM-DD` with the phase it was saved at | A real date above the first `##` |
| `## Decided` | The person's decisions in their own words, the day beside each. A decision that overtakes an older one says which. Their reason too, if they gave one | A date on every decision, or on a line above them. None later than the save date |
| `## Method` | How the work is done: the docs to read for the next step, the skills it depends on by name, the command that proves a step, what was tried and dropped and why (one line each, so nobody tries it again), the branch, uncommitted work, anything left running and how to start it | Not empty |
| `## Done` | One line per finished thing, each with its proof | A file inside the project that is not empty, or a command, in backticks on every item. Output under `proof/` is newer than the files on its line. May say "Nothing yet: why" |
| `## Not done` | What is left, in the order to do it. Item 1 passes the stranger test: it can be started from this file alone | Numbered 1, 2, 3 in one list. No step that only says "continue" or "TODO" |
| `## Blocked` | What waits on someone or something, and on whom | May say `None` |
| `## Not verified` | What was not checked. If all of it was, say how, not just "None" | Not empty, not just "None" |

A heading may say more after its name (`## Not done (in order)`). Other sections are allowed and count toward the caps.

## Rules for the whole file

- **Backticks mean a path or a command, nothing else.** The check looks up every backticked path on disk. Write a library or a site name plain.
- Write paths from the project root. A bare file name passes only if a file of that name is somewhere in the project.
- A file that does not exist yet: say `(not made yet)` right after it. Take the mark off when the file exists, and say if it is half done.
- Proof is a file in the project, or a command the next chat can rerun. Output that exists only in the chat or in a scratch folder is saved into the project first.
- Caps: 80 lines, 1,200 words. Over a cap, move detail to the project's docs and point to it.
- Never in it: passwords or keys (say where they are kept), email addresses or phone numbers nobody needs, anything the docs already say, a diary of the chat. The check knows common key shapes only: read the file yourself.
- Write days as dates. "Yesterday" means nothing in the next chat.

## A filled example

A made-up project. This file passes the check when the files it names are on disk.

```markdown
# Status: Larder, a pantry list that says what to use first

Saved: 2026-12-23, at the end of phase 2. On resume: read this file whole, run the handoff check on it, then start at "Not done" item 1.

## Decided
Dana's words, each with the day she said it.
1. 2026-12-21: "It runs from the command line. No app, no account."
2. 2026-12-21: "Show dates the way I write them: 24 Dec, not 12/24."
3. 2026-12-22: "If something has no date, show it last. Do not hide it."
4. 2026-12-23: "Leave the shopping list out for now." This overtakes step 4 of `docs/plan.md`.

## Method
- What and why: `docs/plan.md`. Read its section 2 before item 1 below.
- Standard library only. Every number lives in `larder/settings.py` and nowhere else.
- A step is done when `python3 -I -B -m unittest discover -s tests` passes and its output is saved under `proof/`.
- Tried and dropped: sorting on the date as Dana writes it. As text, "10 Dec" comes before "9 Dec", so `larder/pantry.py` makes real dates first.
- No skill beyond handoff is needed for this work.

## Done
- Reading the pantry file: `larder/pantry.py`, with a sample in `data/pantry.csv`.
- Sorting, soonest first and undated last (decision 3): `larder/order.py`, tested by `tests/test_order.py`.
- Test run of 2026-12-23, 4 tests, all pass: `proof/tests-2026-12-23.txt`.

## Not done
1. Print dates as "24 Dec" (decision 2): add a function to `larder/order.py`, test first.
2. The command itself, `larder/cli.py` (not made yet): read the file, sort, print.
3. One page on how to run it, `docs/usage.md` (not made yet).
4. Ask Dana to try it on her own list.

## Blocked
- Dana's own pantry list has not arrived. Until it does, only `data/pantry.csv` is used.

## Not verified
- Dates before 2000, or with a two-digit year: never tried.
- A pantry file saved from a spreadsheet on Windows: never tried.
- That decision 4 needs no change in `larder/order.py`: read, not tested.
```
