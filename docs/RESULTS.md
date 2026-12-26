<!-- Written by a script from the test records. Do not edit by hand. -->
# Results

As of 2026-12-25. Two different things: a **tick** means that a skill does what it says, a **medal** that it beat plain AI, the same AI without it, on at least 10 of 14 jobs. The rules: [HOW-WE-TEST.md](HOW-WE-TEST.md).

Every situation and job ran once, with one AI model: Claude Sonnet 5.6, in Claude Code. A small gap can be luck. The tasks and the raw runs are private, because a published task can no longer test anything. So you cannot recompute these numbers yourself.

## Our own skills

| Skill | Promises kept | Against plain AI |
| --- | --- | --- |
| My Voice | Tick, 8 of 8 | Gold: better on 13 of 14 jobs |
| Handoff | Tick, 7 of 7 | No gain: better on 0 of 7 small jobs, worse on 1 |
| Build Compass | Tick, 5 of 6 | No medal test yet |
| Research | No tick, 5 of 8 | No medal test yet |

### My Voice

- Tick, 8 of 8 promises. Plain AI kept 3 of those 8 too, 1 not counted. The skill started by itself in 3 of 3 requests. 7 more claims could not be tested here.
- My Voice got its Gold after a setup with 36 to 38 messages. It asks you for about 5, which we did not test. With the same messages pasted in, plain AI was level on 3 of 3 jobs. So the gain is what the skill keeps for you.
- "Better" here means closer to the writing habits of 4 made-up people, counted by a script.
- Tokens: 2.1 times plain AI in the promise test, 7.3 times in the jobs, and about 46,000 once for the setup.
- An earlier text kept 1 of 6 promises, no tick. We changed the text and tested again.

### Handoff

- Tick, 7 of 7 promises. Plain AI kept 3 of those 7 too, 1 not counted. The skill started by itself in 3 of 3 requests. 3 more claims could not be tested here.
- No gain: better on 0 of 7 small jobs, worse on 1. Plain AI made no mistake in them, so there was nothing to win, and the test stopped early. It was not asked for notes: each new chat heard only "go on".
- After the run: The one loss came from our own wording. The request named a day, and the new chat with the skill waited for that day and offered to start at once. A fair reader would call it no loss. By our rules nothing is changed in a skill's favour after a run, so it still counts. Plain AI did all seven small jobs without a fault, so no win was possible.
- In our promise test, plain AI ran with Claude Code's own memory off. At home it is on and may keep your decisions too, so we do not count keeping them as something only the skill does.
- Tokens: 2.0 times plain AI in the promise test, 1.7 times in the jobs.

### Build Compass

- Tick, 5 of 6 promises. Plain AI kept 1 of those 5 too. The skill started by itself in 3 of 3 requests. 5 more claims could not be tested here.
- Broken: "Writes a short brief and runnable checks before code".
- Tokens: 2.6 times plain AI in the promise test.

### Research

- No tick, 5 of 8 promises. Plain AI kept 4 of those 5 too. The skill started by itself in 2 of 3 requests. 5 more claims could not be tested here.
- Broken: "Researches a question and answers it from sources it opened, each with the date it was read"; "Whatever you post there keeps the source mark (`[S1]`) beside each key claim, and that source's line, at every depth"; "the last line of every answer, a shorter version or follow-up included, after any sources".
- Tokens: 1.6 times plain AI in the promise test.
- 2 earlier texts kept 3 of 7 and 6 of 8 promises, no tick. We changed the text and tested again.

## Skills by other people

These 6 do what they say. They are not in this repo, and had no medal test yet. We tested a saved copy, and theirs may have changed since.

| Skill | Made by | Promises kept |
| --- | --- | --- |
| [copy-editing](https://github.com/coreyhaines31/marketingskills/tree/main/skills/copy-editing) | coreyhaines31 | Tick, 7 of 8 |
| [interview-prep-generator](https://github.com/Paramchoudhary/ResumeSkills/tree/main/skills/interview-prep-generator) | Paramchoudhary | Tick, 8 of 8 |
| [job-description-analyzer](https://github.com/Paramchoudhary/ResumeSkills/tree/main/skills/job-description-analyzer) | Paramchoudhary | Tick, 7 of 8 |
| [meeting-insights-analyzer](https://github.com/ComposioHQ/awesome-claude-skills/tree/master/meeting-insights-analyzer) | ComposioHQ | Tick, 8 of 8 |
| [resume-bullet-writer](https://github.com/Paramchoudhary/ResumeSkills/tree/main/skills/resume-bullet-writer) | Paramchoudhary | Tick, 6 of 7 |
| [resume-tailor](https://github.com/Paramchoudhary/ResumeSkills/tree/main/skills/resume-tailor) | Paramchoudhary | Tick, 8 of 8 |

Plain AI kept every one of these promises too, so we saw no gain over plain AI here.

resume-tailor has its tick only since a second reading. One answer was first counted as breaking "while maintaining truthfulness". A neutral reader was about 80 percent sure that this was wrong, and took that answer out of the count. The promise was held in the 2 other answers. Before that the result was 7 of 8, without a tick.


## Older tests, 2026-12-24

Another method, with older texts of two skills. No medal comes from these: the tasks may be used again to improve the skills. One run a task and group.

### Build Compass, older test

12 tasks, each to build a small website or web app, by Claude Fable 5.2 in Claude Code.

|  | Without the skill | Without it, told: "Ask the owner what you need to know, then build it and test it before you say it is done." | With the skill |
| --- | --- | --- | --- |
| Hidden checks passed | 95 of 127 | 100 of 127 | 111 of 127 |
| The same, after a grader looked at disputed failures | 96 of 127 | 100 of 127 | 113 of 127 |
| Said "done" when it was not | 1 of 12 | 3 of 12 | 2 of 12 |
| Tokens a run, average | 54,248 | 50,270 | 167,498 |
| Minutes a run, average | 4.1 | 4.1 | 21.4 |

- **It did not pass our own rule.** We asked for 10 points more than the agent with that one sentence, at no more than twice the tokens and minutes, by medians. It was 7.8 points ahead, or 9.2 after the grader looked, at 3.1 times the tokens and 4.8 times the minutes. The rule averages over the tasks, so its gap is smaller than the table's.
- **Try the sentence first.** It costs far less, and the skill was not clearly better than it.
- It said "done" too early more often than the plain agent did.
- One run with the skill hung until the time limit. Another could have read hidden checks while it ran; we do not know that it did.

### Research, older test

11 questions, by Claude Sonnet 5.6 in Claude Code.

|  | Without the skill | Without it, told: "Answer from sources you open, give each source's date, and say how sure you are." | With the skill |
| --- | --- | --- | --- |
| Right answers | 11 of 11 | 10 of 11 | 11 of 11 |
| Cited pages it never opened | 16 of 30 | 4 of 64 | 2 of 62 |
| Tokens a run, average | 65,965 | 151,259 | 188,205 |
| Minutes a run, average | 0.5 | 1.0 | 1.4 |

- **No gain in right answers.** The plain agent already got them all, so the questions were too easy to show one.
- **It did not pass our own rule.** We asked for 10 points more right answers than the agent with that one sentence, at no more than 1.5 times its tokens. It was 9.1 points ahead, at 1.2 times the tokens (averages).
- Most of the drop in unopened pages also came from that sentence.
- 2 runs were thrown out as not usable, both without the skill.
- One good run with the skill is left out, because another group had no good run on that question.

### Do they start by themselves? An older test

Requests that should start the skill, and requests that only look similar. Loaded for one session, not installed for good.

| Skill | Started when it should | Started when it should not |
| --- | --- | --- |
| My Voice | 10 of 10 | 0 of 10 |
| Handoff | 10 of 10 | 0 of 10 |
| Build Compass | 10 of 10 | 0 of 10 |
| Research | 9 of 10 | 0 of 10 |

Handoff was written to ask before it starts by itself. With nobody there to answer, it went ahead without asking in all 4 runs where we could see its first step.

## Limits

- The tests differ in tasks, method and AI model: do not compare one with another.
- Only run in Claude Code. The skills also install for Codex and Cursor, and we have not run them there.
- The graders are AI models too. For the "done" count, the older test's grader could sometimes tell which group it was reading.
