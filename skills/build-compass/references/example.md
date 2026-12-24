# Worked example

Request: "Build a night-sky planner for a coastal observatory. Pick a night, compare viewing windows, save a watchlist. Use simulated data."

## Step 0

"This is a New job. I will write a short brief, then checks, then show two looks."

## .compass/BRIEF.md

```
# Brief

Goal: A visitor picks a night and sees which targets are worth staying up for.
User: A first-time visitor on a phone, planning tonight or this weekend.
Done when: They can pick a night, compare each target's viewing window on one time scale, save targets to a watchlist, and find them again after a reload.
Not doing: Accounts, real weather data, telescope booking.

ASSUMED: Single page, data generated in the browser from the date.
ASSUMED: Watchlist is stored on this device only.
Q: Should a saved target remember the night it was saved for? (Recommended: yes)
Q: Can a target be saved twice? (Recommended: no)
```

Two questions: the answers change C3 and C4. "Dark or light theme?" is not asked: it changes no check, and step 3 settles it by showing.

## .compass/CHECKS.md

```
- C1 | WHEN a visitor moves to the next night THEN the windows and conditions change | run: npx playwright test night.spec.ts | files: tests/night.spec.ts
- C2 | WHEN two targets are listed THEN their windows sit on one shared time scale | run: npx playwright test compare.spec.ts | files: tests/compare.spec.ts
- C3 | WHEN a target is saved THEN the watchlist count rises by one and the saved mark is visible | run: npx playwright test save.spec.ts | files: tests/save.spec.ts
- C4 | WHEN the page reloads THEN the saved target and its night are still listed | run: npx playwright test reload.spec.ts | files: tests/reload.spec.ts
- F1 | WHEN a target is removed THEN it is named, Undo restores it once, and focus returns | run: npx playwright test undo.spec.ts | files: tests/undo.spec.ts
- F2 | WHEN storage is unavailable THEN the page says so and a retry saves one copy | run: npx playwright test storage.spec.ts | files: tests/storage.spec.ts
- C5 | WHEN the owner sees both looks at phone width THEN they pick one | manual
```

Then, before any product code: write the six declared spec files, `GATE caps`, `GATE lock`, `GATE run` (six fail, because nothing is built).

## Gate output at the end

```
  C1   pass
  C2   pass
  C3   pass
  C4   pass
  F1   pass
  F2   fail  exit 1  Error: expected 1 saved item, found 2
  C5   manual
not verified (manual): C5
GATE: FAIL 5/6 | failing: F2
```

The reply to the person says exactly that: five pass, F2 fails because a retry saves twice, C5 is waiting on their pick. It does not say "done".

## A Change, for contrast

Request, weeks later: "The saved tick disappears on the phone."

```
- C6 | WHEN a target is saved at 390 wide THEN the tick contrasts with its background | run: npx playwright test tick.spec.ts | files: tests/tick.spec.ts
```

Add the line, write `tests/tick.spec.ts`, `GATE relock "new slice: tick on phone"` (already locked, so not `GATE lock`), `GATE run` (it fails: bug reproduced), fix, `GATE run` (PASS). No brief, no questions, no look options.
