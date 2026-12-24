# Craft rules for screens

Read before building or changing any screen of a website or web app. Each rule exists because the opposite shipped once and passed its checks. Turn the ones that apply into `C` or `F` lines in `.compass/CHECKS.md`.

## See the state, not the markup

A saved or selected mark must be visible in the rendered pixels. A build once shipped a "saved" tick that was in the markup, yet drew in the colour of its own background: every viewer saw a blank disc.

- Check: after the action, screenshot the control and compare the mark's colour with its background (contrast 3:1 or more), at phone and desktop width.

## Every state, smallest screen first

- Design at 390 wide first, then 1280. Check 320 too. No sideways scroll.
- Draw empty, loading, failed, full and just-changed states, not only the happy one.
- Use real content: the longest name, a large number, text enlarged to 200%.
- Tap targets 44 px or more on a phone. Nothing may cover the main action.

## Undo and recovery

- Close and remove are different actions: different words, different symbols.
- After a removal, name the thing ("Pleiades removed"), put Undo before any other button, restore it exactly once, and return focus to where the person was.
- A failed save says so in words, and one retry saves one copy.
- Reload keeps what was saved.

## Keyboard, motion, data

- Tab reaches every control in reading order. Escape closes. Focus is visible.
- With reduced motion on, nothing essential moves and nothing is blank.
- Numbers on screen come from data, never typed in by hand.

## Not generic

- Name the one idea that makes this product look like itself, in one line, before styling. Example: "a field guide with numbered plates", not "clean and modern".
- Imagery is about the subject. A night-sky planner shows the sky objects, not stock gradients.
- When showing options, change the first action or the layout, not only the palette. Two options with the same outline are one option.

## In the browser

Also check a deep link, reload, the back button, and a second browser engine (Safari if the person uses an iPhone).

## Test tooling

Use the project's own test runner. If it has none, use what is on the machine (`python3 -c`, `node --test`, `curl -s ADDRESS | grep PATTERN >/dev/null`), so a command still decides. Ask before installing anything.

- Never end a pipe with `grep -q`, `head` or another reader that stops early: under pipefail a large page fails a true check with exit 141 or 23.
- The gate refuses `sh -c`, `eval`, a subshell, `set +e`, `trap` and a background `&`: a check that needs a server starts it from a declared script file, which sets `set -e -o pipefail` itself.
- If a report says `steps that can fail unseen`, rewrite that check: drop the `||`, `if` or `!`, or split it, so every step can fail it.
- Read the site's address from `BASE_URL` from the first check on, so release reruns the same checks on the preview with no relock.

Keep `manual` for what no command can see: a slice of only `manual` checks cannot be locked.
