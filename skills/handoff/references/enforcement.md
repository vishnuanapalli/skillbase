# Enforcement

**Proposed, not switched on.** Nothing below has been run. Copy it only with the person's yes, and try it in one project first. A rule in a file is advice; a hook is the lowest-prose thing that bites.

`SKILL` below means the folder this skill is installed in.

## Claude Code

Three hooks. Put the script in the project as `.claude/hooks/handoff_gate.py` and the entries in that project's `.claude/settings.json`.

| Hook | What it does |
|---|---|
| `Stop` | Past the context limit, sends the agent back once per turn when the state file does not pass. It is a push, not a wall: the second stop goes through. Below the limit it does nothing |
| `PreCompact`, typed compacts only | Blocks the compact until the state file passes, and shows the reason to the person, not to the agent: they then ask for a save. An automatic compact is left alone |
| `SessionStart` for a new chat, or after a clear or compact | Puts one line in front of the chat: resume from the state file first |

```json
{
  "hooks": {
    "Stop": [{"hooks": [{"type": "command", "timeout": 30,
      "command": "python3 -I \"$CLAUDE_PROJECT_DIR/.claude/hooks/handoff_gate.py\" stop"}]}],
    "PreCompact": [{"matcher": "manual", "hooks": [{"type": "command", "timeout": 30,
      "command": "python3 -I \"$CLAUDE_PROJECT_DIR/.claude/hooks/handoff_gate.py\" compact"}]}],
    "SessionStart": [{"matcher": "startup|clear|compact", "hooks": [{"type": "command",
      "command": "echo 'This project has a state file. Before anything else, use the handoff skill: Resume.'"}]}]
  }
}
```

```python
#!/usr/bin/env python3
"""Proposed gate. Exit 2 blocks: Stop shows the message to the agent, PreCompact to the person."""
import json
import os
import subprocess
import sys

CHECK = os.path.expanduser("~/.claude/skills/handoff/scripts/handoff_check.py")  # SKILL/scripts/...
LIMIT = float(os.environ.get("HANDOFF_LIMIT", "0.70"))        # share of the context window
WINDOW = int(os.environ.get("HANDOFF_WINDOW", "0"))           # tokens this model holds. 0: ask the hook input


def tokens_in_context(transcript):
    """Read the last reply's token count from the transcript. 0 when it cannot tell."""
    count = 0
    try:
        with open(transcript, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                    usage = entry["message"]["usage"]
                except (ValueError, KeyError, TypeError):
                    continue
                if not entry.get("isSidechain"):
                    count = sum(usage.get(key) or 0 for key in (
                        "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    except OSError:
        pass
    return count


event = json.load(sys.stdin)
mode = sys.argv[1] if len(sys.argv) > 1 else "stop"
root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or "."
window = WINDOW or (event.get("context_window") or {}).get("context_window_size") or 200000
has_state = any(os.path.exists(os.path.join(root, name)) for name in ("STATUS.md", ".handoff.json"))
if not has_state:
    sys.exit(0)                      # this project has not opted in
if mode == "stop" and (event.get("stop_hook_active")          # already blocked once: never loop
                       or tokens_in_context(event.get("transcript_path", "")) < LIMIT * window):
    sys.exit(0)
if not os.path.isfile(CHECK):
    sys.stderr.write("handoff gate: no check at %s, letting this through\n" % CHECK)
    sys.exit(0)                      # a missing script must not lock the person out
run = subprocess.run([sys.executable, "-I", CHECK, "--root", root],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if run.returncode == 0:
    sys.exit(0)
sys.stderr.write(run.stdout + "The state file does not pass. Use the handoff skill: Save, then Check.\n")
sys.exit(2)
```

What to know before the yes:

- Past the limit, every stop is blocked once while the file is stale. That is the point: finish the step, save, stop. It also means one more reply per turn.
- `stop_hook_active` keeps it from blocking twice in a row, so it cannot loop. It also means a file that still fails gets through on the second stop.
- The token count is read from the transcript. The window size comes from the hook input on Claude Code 2.1.345 or later. On an older version set `HANDOFF_WINDOW`, or a large window makes the gate fire early.
- To compact anyway, remove the `PreCompact` entry, or clear: a full chat cannot write the file.
- It trusts exit codes only: 0 from the check lets the stop through. Empty output with a non-zero exit blocks.

Read in the public hooks reference on 2026-12-23, not run: `stop_hook_active`, `transcript_path`, `context_window`, exit 2 blocking `Stop` and `PreCompact`, the `manual` matcher, and the `SessionStart` matchers `startup`, `resume`, `clear`, `compact` and `fork`.

Not verified: the transcript's own fields (`message.usage`, `isSidechain`), which the hooks reference does not describe, and how far the transcript lags behind the chat. If they change, the count reads 0 and the `Stop` gate goes quiet without a word.

## Codex and Cursor

No hook is assumed. The habit goes in the rules file the agent reads at the start of every chat: `AGENTS.md` for Codex, a rule in `.cursor/rules` set to always apply for Cursor. Three lines:

```text
At the start of a chat: if STATUS.md exists, read it whole and run
  python3 SKILL/scripts/handoff_check.py
before anything else. Trust the disk over the file, and fix the file.
At the end of a phase, or when asked to save state: update STATUS.md, run the same check until it
prints HANDOFF PASS, and show that line. Never say "saved" without it.
```

There is no context percentage to read in these tools, so the trigger is the phase end and the person's word. If your version of either tool has hooks that run a command when the agent stops, the same gate idea applies. That is not tested here.
