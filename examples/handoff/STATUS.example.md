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
