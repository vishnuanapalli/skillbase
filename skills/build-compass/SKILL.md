---
name: build-compass
description: Workflow for building a new website or web app. Use whenever someone asks to build a site, web app, dashboard, landing page or browser prototype, including vague requests like "make me a site for X", even if they never mention process, planning or testing, and for later changes or fixes to a project this skill started (it has a `.compass/` folder). Writes a short brief and runnable checks before code, settles the look by showing options side by side, and reports "done" only when a bundled gate script says the checks pass. Do not use for native mobile apps, explanations, code review, or work with no runnable product.
---

# Build Compass

Three promises:

1. They can click something real in the first session.
2. "Done" is the gate script's verdict, never your own opinion.
3. If the work cannot be finished, you say BLOCKED and why.

Below, `GATE` means `python3 <this folder>/scripts/gate.py` (Python 3.8+, no installs), run from the project root.

Before the first question or screenshot, read the reference for your agent: `references/claude-code.md`, `references/codex.md` or `references/cursor.md`. On any other agent, ask in plain text.

## Step 0. Size the job

Say which.

| Job | Signal | Steps |
|---|---|---|
| New | Nothing exists yet, or the whole look is being redone | All. |
| Change | A fix, tweak or feature in a product that exists | 2, 4, 5. No brief, look options or questions (unless you cannot reproduce it). One new or updated check. |

On "just do it", skip the questions and step 3; still run `GATE init`, fill the brief and end with the gate.

A Change adds to the old checks in `.compass/`. With no `.compass/`, start with `GATE init --fix`.

## Step 1. Brief first, questions second

Run `GATE init`. Fill `.compass/BRIEF.md` yourself from their words and the repo: `Goal:`, `User:`, `Done when:`, `Not doing:`. Mark each guess `ASSUMED:`. Show the brief in the chat.

Then ask only what would change a check: one batch, at most 3 questions, recommended answer first. Unless it only shows fixed content, one asks what to refuse or cap (limits, times, duplicates). Each is a `Q:` line in the brief, replaced by its answer. With no answer, or on "go", continue on the recommended answers, marked `ASSUMED:`.

If they name products they like or ask how others do it, read `references/extras.md` first.

Publishing, deploying, installing, paying, deleting data and sending messages are never assumed: each needs a plain yes.

## Step 2. Checks before code

Checks written after the code describe the code, bugs included. Write them from the brief, first.

Fill `.compass/CHECKS.md`, one line per check:

```
- C1 | WHEN a visitor saves a film THEN the list count rises by one | run: npx playwright test save.spec.ts | files: tests/save.spec.ts
- F1 | WHEN saving fails THEN the page says so and a retry saves once | run: python3 tests/save_fail.py | files: tests/save_fail.py
- C2 | WHEN the owner sees both layouts THEN they pick one | manual
```

- Describe what a user would see, not how the code works.
- `C` is normal behaviour. `F` is what goes wrong and how the person recovers. Include at least one `F`.
- `files:` lists the test files the command runs, from the project root; the gate locks only those. Without it: `test files not declared`.
- In `a; b` the first failing step fails the check. Refused: a nested shell (`sh -c`, `eval`, `( ... )`), `set +e`, `trap`, a background `&`. Put that logic in a declared script file.
- Commands read the product's address from `BASE_URL`, so release can rerun them on the preview.
- Visual work: read `references/craft.md` now (rules added later need `relock`).
- `manual` is only for what no command can see. Reported as not verified.
- A check that needs what you lack (a key, an account, live data) calls the real thing (its test mode counts) and fails without it: never `manual`, skipped or faked.

Then, in order, before any product code:

1. Write the declared test files. A fresh-context helper, if any, writes them from the brief and the checks alone. With no test runner, use `python3 -c` or `curl ... | grep X >/dev/null`, not `manual`.
2. Run `GATE caps`, then `GATE lock`. If the project is already locked, run `GATE relock "new slice: <what>"` instead. A check whose declared file is missing is `not ready` and does not run.
3. Run `GATE run` once. Every new check should fail; rewrite one that passes.

After that, editing a check or a locked test file stops the gate until `GATE relock "why"`. The check is then `never seen failing` until it fails again. Never loosen a check to get a pass.

Worked example: `references/example.md`.

## Step 3. Settle the look by showing

Only for new visual work.

Build 2 or 3 options as real pages with the same content, phone width first. Each pair differs in at least two of: layout, first action, type, colour, imagery. Show them side by side with what differs. The person picks or mixes.

If they gave a reference or design, build that one and show it beside what exists. On "you pick", pick, and record it as `ASSUMED:`.

## Step 4. Build one slice end to end

Make the first check pass with the thinnest working path, then widen. Run `GATE run` after each meaningful change. Before changing a working screen, note what must survive and check that it does.

## Step 5. Done, or blocked

- `GATE run` ends with `GATE: PASS`. Report the gate's own lines: what passed and every warning below it: `not verified`, `not declared`, `never seen failing`, `can fail unseen`, `not watched`, `relock`, `over cap`. New job: fresh-eyes pass in `references/extras.md` first.
- After 3 real attempts on one check, or when the rest is built but what was asked needs something you lack, however many checks pass: run `GATE block "what is missing and what you tried"`, say BLOCKED. Rerunning can erase it.
- Never write "done", "ready" or "works" unless the last gate line is `GATE: PASS` for the current files.

## Step 6. Release

Only on a plain yes, and preview first: `references/extras.md`.

## Caps

When a cap is hit, stop, show what exists, and go on only with the person's yes. For the checks cap, record that yes: `GATE relock --over-cap "<their yes>"` (`GATE lock --over-cap` on a first lock). Times are guidance: say when one runs out.

| Activity | Cap | Time guide |
|---|---|---|
| Questions before building | 3, one batch | 10 of the person's minutes |
| Brief | 300 words | |
| Checks in one slice | 12 new since the last PASS | first click within 60 minutes |
| Look options | 3 options, 2 rounds | 45 minutes |
| Attempts on one failing check | 3, then block | |
| Fresh eyes | 1 round | 30 minutes |
| Release | 1 preview | 15 minutes |

`GATE caps` enforces the first three.
