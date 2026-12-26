# Skillbase

Skills for AI agents, with honest test results. Check out some of my skills and a collection of others. Add your skill and join the community.

Browse them, and skills by other people, at **[useskillbase.com](https://useskillbase.com)**.

| Skill | What it does |
|---|---|
| [Build Compass](skills/build-compass) | Turns a rough idea into a working website or web app, and says "done" only after its checks ran |
| [My Voice](skills/my-voice) | Drafts messages that sound like you, and learns from your edits. It never sends anything |
| [Research](skills/research) | Looks up answers, and says how sure it is |
| [Handoff](skills/handoff) | Saves the state of your work, so a fresh chat can pick it up |

## Install

You need git and Python 3.8+.

```bash
git clone https://github.com/vishnuanapalli/skillbase.git
cd skillbase
python3 install.py all claude
```

Then open a new session in Claude Code and say "research ...", "build me a ...", "set up my voice" or "save state".

- One skill only: `python3 install.py research claude`
- Every option: `python3 install.py --help`

The installer only copies files. It uses no network, changes no settings, and replaces nothing without `--force`. It also copies them for Codex and Cursor: not run there yet.

## Results

<!-- numbers: readme -->
Two different things: a **tick** means that a skill does what it says, a **medal** that it beat plain AI, the same AI without it, on at least 10 of 14 jobs.

| Skill | Promises kept | Against plain AI |
| --- | --- | --- |
| My Voice | Tick, 8 of 8 | Gold: better on 13 of 14 jobs |
| Handoff | Tick, 7 of 7 | No gain: better on 0 of 7 small jobs, worse on 1 |
| Build Compass | Tick, 5 of 6 | No medal test yet |
| Research | No tick, 5 of 8 | No medal test yet |

- My Voice got its Gold after a setup with 36 to 38 messages. It asks you for about 5, which we did not test. With the same messages pasted in, plain AI was level on 3 of 3 jobs.
- Everything ran once, with one AI model: Claude Sonnet 5.6, in Claude Code.
<!-- end -->

More: [all results](docs/RESULTS.md) with losses and cost, and [how we test](docs/HOW-WE-TEST.md).

## Add your skill

No coding needed: see [CONTRIBUTING.md](CONTRIBUTING.md). A script checks it, then a person reads every file.

## Good to know

- A skill has your agent's rights: read it before you install it, ours too.
- Found a security problem? See [SECURITY.md](SECURITY.md).

## Licence

[MIT](LICENSE). Skills in `community/` carry their authors' own licence.
