# On Cursor

**Install.** Copy this folder to `~/.cursor/skills/build-compass/` (all projects) or `<project>/.cursor/skills/build-compass/` (one project). It loads on its own when a request matches, or type `/` in Agent chat and pick `build-compass`.

**Questions.** If this session lists an ask-questions tool, send the step 1 questions through it as one batch: at most 3, recommended option first. Otherwise ask in plain text, numbered, with the recommended answer marked.

**Showing looks.** Save a screenshot of each option in the project and name the files in the reply. If a built-in browser is available, open each option there.

**Terminal.** The gate needs permission to run `python3`. If commands need approval, ask once for `python3 .../scripts/gate.py`.

**Hard stop.** Do not rely on a stop hook here. Follow step 5.
