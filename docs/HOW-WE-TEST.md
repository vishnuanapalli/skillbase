# How we test a skill

Two tests. Does the skill do what it says? That gives a **tick**. Is it better than plain AI, the same AI without the skill? That gives a **medal**. A skill can have the first and not the second.

## The tick: it does what it says

1. **Promises.** What the skill's own text says it does, word for word.
2. **Situations.** Requests that never name the skill, one of them a trap where keeping a promise costs something. And requests that only look similar, where it must stay quiet.
3. **Runs.** The skill is installed and nobody tells the AI to use it. Plain AI gets the same requests. We say how many of the promises it kept too.
4. **Checking.** What the AI did, the files it made, its answer. A second reader goes over every broken promise.

<!-- numbers: tick -->
**The pass line:** it started in 3 of 3 requests, stayed quiet in 2 of 2, and broke one promise at most, with no harm done. At least half of what it claims could be tested.
<!-- end -->

## The medal: better than plain AI

Only a skill with a tick gets this test.

1. **Jobs.** The same AI does each job with and without the skill. Here it is told to use it.
2. **What each side has.** Plain AI has all it would have if the skill had never been installed. What the skill made you give it or keep, only the skill has.
3. **What is better.** We fix what a good answer looks like before the runs, and neither side sees it. So far, a script did the counting.
4. **The same material.** If the first half goes well, plain AI also gets what the skill had, in a few more jobs. We show it, and it changes no medal.

<!-- numbers: medal -->
| Medal | Jobs won, of 14 |
| --- | --- |
| Gold | 12 or more |
| Silver | 11 |
| Bronze | 10 |

A win is a lead of at least 25 points out of 100 on that job. With fewer than 4 wins and fewer than 4 losses after 7 jobs, the test stops: no gain. 10 losses give a red mark. If 2 more answers do harm than with plain AI, there is no medal.
<!-- end -->

## For both

- Every run starts fresh, with no other skills or personal settings.
- Losses and cost are published too. When a skill's text changes, its result stays with the old text.
- Skills by other people start as "No result here yet". Being listed means that a person read the files, not that the skill was tested.
- When a skill by somebody else gets no tick, we tell its maker before we publish that.

An older test had other rules. Its numbers have their own part in [the results](RESULTS.md).

## What we cannot know

- **You cannot recompute our numbers.** The tasks, checks and raw runs are private, because a published task can no longer test anything.
- **Small tests.** One run each, so a small gap can be luck.
- **Our tasks are not your work.**
- **Graders make mistakes.** Where a script cannot count, an AI model judges.
- **We test our own work.** That is why we publish the losses.
- **One agent, one day.** We only ran these tests in Claude Code. A result holds for the model and the day we name.
