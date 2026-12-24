# On Claude Code

**Install.** Copy this folder to `~/.claude/skills/build-compass/` (all projects) or `<project>/.claude/skills/build-compass/` (one project). It loads on its own when a request matches, or type `/build-compass`.

**Questions.** If a question-card tool is listed (`AskUserQuestion`), send the step 1 questions as one card: at most 3, recommended option first. If it is not listed, ask in plain text.

**Showing looks.** Screenshot each option headlessly and attach the images in the reply, or give local links. Do not open windows on the person's screen.

**Optional hard stop.** A `Stop` hook can keep the session open until the gate passes or is blocked. Add to `.claude/settings.json`, with the person's yes:

```json
{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 ~/.claude/skills/build-compass/scripts/gate.py status --hook"}]}]}}
```

The skill works without it: step 5 still applies.
