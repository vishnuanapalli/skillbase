# Skillbase

Skills for AI agents, with honest test results. Check out some of my skills and a collection of others. Add your skill and join the community.

Browse: **[useskillbase.com](https://useskillbase.com)**.

| Skill | What it does |
|---|---|
| [Build Compass](skills/build-compass) | Turns a rough idea into a working website or web app, and says "done" only after its checks ran |
| [My Voice](skills/my-voice) | Drafts messages that sound like you, and learns from your edits. Never sends anything |
| [Research](skills/research) | Looks up answers, and says how sure it is |
| [Handoff](skills/handoff) | Saves the state of your work, so a fresh chat can pick it up |

## Install

You need git and Python 3.8+.

```bash
git clone https://github.com/vishnuanapalli/skillbase.git
cd skillbase
python3 install.py all claude
```

Then open a new Claude Code session and say "research ...", "build me a ...", "set up my voice" or "save state".

One skill only: `python3 install.py research claude`. All options: `--help`.

The installer only copies files, also for Codex and Cursor (not run there yet). No network, no settings changed, nothing replaced without `--force`.

## How we test

1. The same AI gets real requests, with the skill and without it (plain AI).
2. We check which promises from the skill's own text held. A second reader goes over broken ones.
3. **Tick:** starts when it should, breaks one promise at most.

## Results

<!-- numbers: readme -->
**Medal:** better than plain AI on 10 of 14 jobs or more.

| Skill | Promises kept | Against plain AI |
| --- | --- | --- |
| My Voice | Tick, 8 of 8 | Gold: better on 13 of 14 jobs |
| Handoff | Tick, 7 of 7 | No gain: better on 0 of 7 small jobs, worse on 1 |
| Build Compass | Tick, 5 of 6 | No medal test yet |
| Research | No tick, 5 of 8 | No medal test yet |

- My Voice got its Gold after a setup with 36 to 38 messages. It asks you for about 5, which we did not test. With the same messages pasted in, plain AI was level on 3 of 3 jobs.
- Everything ran once, with one AI model: Claude Sonnet 5.6, in Claude Code.
<!-- end -->

[All results, losses and cost](docs/RESULTS.md). [All test rules](docs/HOW-WE-TEST.md).

## Add your skill

No coding needed: see [CONTRIBUTING.md](CONTRIBUTING.md). A script checks it, then a person reads every file.

## Safety and licence

A skill has your agent's rights: read it before you install it, ours too. Security problem? See [SECURITY.md](SECURITY.md).

[MIT](LICENSE). Skills in `community/` carry their authors' own licence.
