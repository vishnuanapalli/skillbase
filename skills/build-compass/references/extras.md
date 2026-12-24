# Extras: other products, fresh eyes, release

Three short procedures. Each is optional for a small job and capped.

## Looking at other products

When the person names products they like, or asks how others do it.

1. Walk at most 3 products, one journey each: the journey closest to the brief's `Done when:`.
2. Write the borrow list in its own file, `.compass/BORROW.md`, never in the brief: one line per behaviour, **keep**, **change** or **drop**, each marked **seen** (you watched it happen) or **guessed**. Cap: 200 words, checked by `GATE caps`. Time guide: 30 minutes.
3. Turn every **keep** and **change** into a check, or drop it.

Borrow behaviour; never copy a brand, wording, images or code. One or two journeys done well set the bar, not a full clone.

## Fresh eyes before reporting PASS

For a New job, when the agent can start a helper with fresh context.

1. Give the helper only the brief and the address of the running product. Not the code, not the checks.
2. It uses the product once as the `User:` in the brief, tries the `Done when:` journey and one `F` case, and reports what it could not do or did not understand.
3. Fix what it found, or list it in the final report as not done. One round.

Without a helper, do the same walk yourself in a fresh browser session and say that you were the reviewer.

## Release

Only on a plain yes from the person.

1. Deploy a preview, never straight to the public address.
2. Rerun the checks against the preview: `BASE_URL=<preview address> GATE run`. Commands that read `BASE_URL` need no relock, and the report prints the address used. Name every check that does not read it: it was not run on the preview.
3. Report the preview link with the gate's own lines from that run.
4. Going public is a second, separate yes.
