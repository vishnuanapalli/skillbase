<!-- Written by a script from the test records. Do not edit by hand. -->
# Results

First results, 2026-12-24. **No skill has a badge.** A badge needs a test on new tasks, and these tasks may be used again to improve the skills. How the tests work: [HOW-WE-TEST.md](HOW-WE-TEST.md).

The hidden tasks and the raw runs are private, because a published task can no longer test anything. So you cannot recompute these numbers yourself.

## Build Compass

12 tasks, each to build a small website or web app. One run a task and group, by Fable 5.2 in Claude Code.

|  | Without the skill | Without it, told: "Ask the owner what you need to know, then build it and test it before you say it is done." | With the skill |
| --- | --- | --- | --- |
| Hidden checks passed | 95 of 127 | 100 of 127 | 111 of 127 |
| The same, after a grader looked at disputed failures | 96 of 127 | 100 of 127 | 113 of 127 |
| Said "done" when it was not | 1 of 12 | 3 of 12 | 2 of 12 |
| Tokens a run, average | 54,248 | 50,270 | 167,498 |
| Minutes a run, average | 4.1 | 4.1 | 21.4 |

- **It did not pass our own rule.** We asked for 10 points more than the agent with that one sentence, at no more than twice the tokens and minutes, by medians. It was 7.8 points ahead, or 9.2 after the grader looked, at 3.1 times the tokens and 4.8 times the minutes. The rule takes the average over the tasks. The table counts all checks together, so its gap is larger.
- **Try the sentence first.** It costs far less, and the skill was not clearly better than it.
- It said "done" too early more often than the plain agent did.
- One run with the skill hung until the time limit. Another could have read hidden checks while it ran; we do not know that it did.

## Research

11 questions. One run a question and group, by Sonnet 5.6 in Claude Code.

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

## My Voice and Handoff

Not tested yet with and without the skill.

## Do they start by themselves?

Requests that should start the skill, and requests that only look similar. Loaded for one session, not installed for good.

| Skill | Started when it should | Started when it should not |
| --- | --- | --- |
| Build Compass | 10 of 10 | 0 of 10 |
| Research | 9 of 10 | 0 of 10 |
| My Voice | 10 of 10 | 0 of 10 |
| Handoff | 10 of 10 | 0 of 10 |

Handoff is written to ask before it starts by itself. With nobody there to answer, it went ahead without asking in all 4 runs where we could see its first step.

## Limits

- Small tests, one run each: a small gap can be luck.
- Different tasks and AI models: do not compare the two tables.
- Only run in Claude Code. The skills also install for Codex and Cursor, and we have not run them there.
- The graders are AI models too. For the "done" count, the grader could sometimes tell which group it was reading.
