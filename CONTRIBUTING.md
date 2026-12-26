# Add your skill

A skill is a folder with instructions that an AI agent follows. No coding needed: only a GitHub account that is at least 30 days old, git, and Python 3.8 or later.

## What you send

Two folders, both named after your GitHub login and your skill:

- `community/your-login/skill-name/` holds the skill. `SKILL.md` is the only file it must have.
- `evals/your-login/skill-name/` holds one worked example: `prompt.md` (what you typed) and `output.md` (what came back).

At most 30 files and 200 KB; 3,000 words and 500 lines in `SKILL.md`; 8,000 words in all; 2,000 characters a line. Over 400 lines of script are marked for the reader, over 1,000 refused; commands in a text file count too. Plain text only.

## Steps

In every command, put your own login (spelled as on GitHub) for `your-login` and your skill's name for `skill-name`. On Windows, type them in Git Bash.

1. Fork `https://github.com/vishnuanapalli/skillbase` on GitHub, then get your fork:

   ```
   git clone https://github.com/your-login/skillbase.git
   cd skillbase
   ```
2. Copy the example under your own names:

   ```
   mkdir -p community/your-login evals/your-login
   cp -R examples/add-a-skill/community/*/meeting-notes community/your-login/skill-name
   cp -R examples/add-a-skill/evals/*/meeting-notes evals/your-login/skill-name
   ```
3. Write your own `SKILL.md`. The top part, between the `---` lines, needs:
   - `name`: the same as the folder. Lowercase letters, digits and single hyphens.
   - `description`: what the skill does and when to use it, on one line, in double quotes.
   - `license`: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, CC-BY-4.0 or CC0-1.0. Send only what is yours to share.
   - `agents`, indented under `metadata:`: where you tried it. Choose from claude, codex and cursor.
4. Replace both example files with real ones. Take out anything private: it will be public.
5. Check it:

   ```
   python3 scripts/check_submission.py community/your-login/skill-name
   ```

   FAIL lines say what to change. FLAG lines are fine: they show the reader where to look. Stop at `READY TO SEND`.
6. Commit the two folders, push, and open a pull request with nothing else in it:

   ```
   git add community/your-login evals/your-login
   git commit -m "Add skill-name"
   git push
   ```

## What happens next

1. The same check runs on your pull request. It reads your files and never runs them. On your first one, GitHub may wait until we start it.
2. **A person reads every file**, and may ask for changes or say no.
3. After the merge we add it to the list, and it shows on the site with your login, your licence and "No result here yet". We may test it later.

One person does this in spare time, so there is no promised date. One open pull request at a time. To update your skill, press **Sync fork** on GitHub, run `git pull`, then open a new one.

## What the check misses

It is a first sieve; passing is not a yes. It misses harm asked for in plain words, a path built inside a program, and `cp -R ~ out`. It marks but cannot judge `find ~ -delete`, browser cookies, and hooks in `.json` files. With download and start in two files, it may mark only the download. It refuses some honest scripts, such as one that fetches a version number and runs `git describe`. A pull request can rewrite the workflow that runs it.

Two of ours would not pass: Build Compass (1,033 lines of script) and My Voice (a `.gitignore` that keeps your voice profile private).

## Anything else

For a bug, an idea, or to take a skill down, open an issue. A skill reported for harm is hidden first and looked into after. Installed copies stay.
