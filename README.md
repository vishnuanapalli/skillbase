# Skillbase

Skills for AI agents, with honest test results. Check out some of my skills and a collection of others. Add your skill and join the community.

Browse them, and skills by other people, at **[useskillbase.com](https://useskillbase.com)**.

| Skill | What it does |
|---|---|
| [Build Compass](skills/build-compass) | Turns a rough idea into a working website or web app, and says "done" only after its checks ran |
| [My Voice](skills/my-voice) | Drafts messages that sound like you, and learns from your edits. It never sends anything |
| [Research](skills/research) | Answers from sources it opened, with dates, and says how sure it is |
| [Handoff](skills/handoff) | Saves the state of your work, so a fresh chat can pick it up |

## Install

You need git and Python 3.8 or later.

```bash
git clone https://github.com/vishnuanapalli/skillbase.git
cd skillbase
python3 install.py all claude
```

Then open a new session in Claude Code and say "research ...", "build me a ...", "set up my voice" or "save state".

- One skill only: `python3 install.py research claude`
- Every option: `python3 install.py --help`

The installer only copies files. It uses no network, changes no settings, and replaces nothing unless you add `--force`. It can also copy the skills to where Codex and Cursor look for them, but we have not run them there yet.

## Results

The same AI did the same tasks with and without the skill. Build Compass: after a grader looked at disputed failures.

<!-- numbers: readme -->
| Skill | Without it | With it | Tokens |
| --- | --- | --- | --- |
| Build Compass, 12 build tasks | 96 of 127 checks passed | 113 of 127 checks passed | 3.1 times as many |
| Research, 11 questions | 11 of 11 right | 11 of 11 right | 2.9 times as many |
| My Voice | Not tested yet |  |  |
| Handoff | Not tested yet |  |  |
<!-- end -->

**No skill has a badge yet.** Both tested skills helped less than we asked of them before the test: neither clearly beat the same AI given one good sentence of advice. See [the full results](docs/RESULTS.md) and [how we test](docs/HOW-WE-TEST.md).

## Add your skill

Anyone can send one, no coding needed. [CONTRIBUTING.md](CONTRIBUTING.md) takes you through it. A script checks it, then a person reads every file before it is listed.

## Good to know

- A skill works with the same rights as your agent. Read it before you install it, ours too.
- Found a security problem? See [SECURITY.md](SECURITY.md).

## Licence

[MIT](LICENSE). Skills in `community/` belong to their authors and carry their own licence.
