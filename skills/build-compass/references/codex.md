# On Codex

**Install.** Copy this folder to `~/.agents/skills/build-compass/` (all projects) or `<repo>/.agents/skills/build-compass/` (one repo). It loads on its own when a request matches, or type `$build-compass`, or pick it from `/skills`.

**Questions.** If this session lists a tool for asking the user structured questions, send the step 1 questions through it as one batch: at most 3, recommended option first. Otherwise ask in plain text, numbered, with the recommended answer marked, and stop for the reply. Never pause with a timer.

**Showing looks.** Save a screenshot of each option in the project and name the files in the reply, or give local links.

**Optional hard stop.** Codex has a `Stop` hook event configured in `.codex/hooks.json`. A hook that runs `gate.py status --hook` prints a block decision while the gate is failing. The skill works without it: step 5 still applies.
