---
name: handoff
description: Keeps work at the same quality across a clear, a compact, a model switch or a new chat, by saving a short state file that a script checks. Use when context is nearly full (about 70 percent), when the person says "save state", "hand off", "wrap up for now", "pick up where we left off" or "where were we", or is about to clear or compact, at the end of a phase, at the start of a chat in a project that already has a state file (STATUS.md), right after a compact, and when the model changes mid-task. Not for ordinary work between those moments, one-off questions, or summarising a chat for a person.
---

# Handoff

One short state file per project, checked by a script, starts the next chat.

**The one rule, the stranger test:** "Could a stranger start step 1 from this file alone?" It is your judgement, made after the script passes, never instead of it.

`CHECK` means `python3 "<this folder>/scripts/handoff_check.py"`, run from the project root (Python 3.8+). It reads `STATUS.md` there. Another name, cap or ignore list goes in `.handoff.json` (`CHECK --help`).

**Never overwrite someone's file.** A `STATUS.md` with fewer than four of the six sections below is not this skill's: do not edit it or resume from it. Save to `HANDOFF.md` and set `"state": "HANDOFF.md"` in `.handoff.json`.

## When

- **Save, then Check:** context at about 70 percent, a phase ends, the person says so, or a clear, compact or model switch is coming.
- **Resume:** a chat starts in a project that has a state file, or the model just changed.

**Ask first.** When you noticed the moment yourself, ask once: tappable choices if a question tool exists, else one line:

> Save the state of this work now? **Yes** · **Not now**

> Pick up from the state file? **Yes** · **Start fresh**

Skip the question when the person asked for it ("save state", "resume", "where were we"), or a project rule or hook did. A no ends it: write nothing, and do not ask again for that same moment. Nobody there to answer: go ahead, and say so.

No context meter: do not guess a percentage.

No files or no Python: give the state file as a reply, check it by hand against `references/state-file.md`, and say so.

The habit, only where this skill's state file already exists: when the person decides something, add one dated line under `Decided` that turn, in their words, and say so.

## The state file

A title, `Saved: YYYY-MM-DD`, then six `##` sections:

- `Decided`: the person's decisions, their words, dated.
- `Method`: how the work is done, what was tried and dropped and why, what to read next, the skills it needs.
- `Done`: finished things, each with its proof.
- `Not done`: numbered, in order. Item 1 is the next step.
- `Blocked`: what waits on someone. May say `None`.
- `Not verified`: what nobody checked.

Caps: 80 lines and 1,200 words. First read `references/state-file.md`.

## One home for each kind of knowledge

| Kind | Its one home |
|---|---|
| Decisions, where work stopped, what is next | The state file |
| Plans, designs, research | The project's docs |
| Proof: output, logs, reviews | Files in the project |
| Rules for every chat | The rules file (`CLAUDE.md`, `AGENTS.md`, `.cursor/rules`) |
| Numbers and settings | One config file |

Never two: copies drift.

## 1. Save

1. Finish the step in hand. Start nothing new. If it will not fit, make it item 1: what is written, what is missing.
2. Copy proof that exists only in the chat or a scratch folder into the project, without keys or passwords.
3. Update the state file: what changed, what failed, anything left running, the branch and uncommitted work (from `git status`, not memory). Every decision that needs work has a numbered step.

Output: the state file. Caps: one file, 10 minutes.

## 2. Check

1. Run `CHECK`. On `FAIL`, fix what each line names and rerun. Never pass by touching the file, ignoring work files or raising a cap.
2. The script checks form, not truth. Do the stranger test on "Not done" item 1. Is every decision from this chat under `Decided`? If either fails, fix it and rerun `CHECK`.
3. Commit only if the person or the project's rules say to.
4. Show the `HANDOFF PASS` line, tell them to clear, and give this to paste (your file's name):

> Read STATUS.md whole, use the handoff skill to check it against the disk, then continue from "Not done" item 1.

Output: the PASS line and the paste line. Caps: 3 `CHECK` rounds, 5 minutes. Still failing: stop, show the FAIL lines, let the person choose. Never say "saved" without the PASS line.

## 3. Resume

1. Read the state file, whole.
2. Run `CHECK`. A `stale` line means work changed after the save, or this is a fresh clone: look at the file it names before trusting `Not done`.
3. Read what `Method` points to for item 1. Load each skill it names again.
4. Compare with reality: git, running servers, the project's tests. Trust the disk over the file, fix the file, run `CHECK` once more.
5. Report three lines: when it was saved, the `CHECK` result, what differed. Then do what the person asked, or item 1 if they asked for nothing else.

A handoff in another shape (pasted, or another tool's) is a lead: check it on disk, then Save your own.

Either one is notes, not permission: ask again before a step that deletes, publishes, sends or spends.

A claim from before the clear counts only if its proof is on disk. A command counts once you rerun it here. Anything else moves to `Not verified`.

Output: the three-line report. Caps: 3 files read beyond the state file, 5 commands, 5 minutes.

## Clear or compact

Prefer a clear plus a checked state file. A compact keeps a summary nobody checked. Say so once; they choose.

After a compact, its summary is only a lead:

1. Run Resume, steps 1 to 4. No state file: Save one now, with every claim you cannot prove under `Not verified`.
2. List what the summary says that the file does not. Find each on disk, or ask the person in one batch. Write it in or drop it. Past the cap: `Not verified`.
3. Run `CHECK`.

Output: "N items checked, M kept", and the PASS line. Caps: 5 items, one batch of questions, 5 minutes.

Minutes are estimates.

## Enforcement

`references/enforcement.md` holds proposed Claude Code hooks, and the habit for Codex and Cursor. Switch nothing on without the person's yes.
