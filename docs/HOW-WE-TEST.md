# How we test a skill

One question: does the AI do better work with the skill than without it?

## The test

1. **Tasks.** We write a set of tasks, the kind the skill was made for.
2. **Groups.** The same AI model gets every task, once with the skill and once without. For our own skills there is a third group: no skill, but one good sentence of advice. A skill that cannot beat one sentence is not worth installing.
3. **Clean runs.** Every run starts fresh, in its own folder, with no other skills or personal settings loaded.
4. **Hidden checks.** The checks are written before the runs, and the AI that does the task is not given them. Where a script can check the result, a script does.
5. **Blind grading.** Where judgement is needed, a different AI model grades. Run names are shuffled, and it is not told which group a result came from.
6. **Everything counts.** Losses, time and cost are published too. A run is thrown out only for a fault in the test itself, and we say how many were.

Before our own skills ran, we wrote down what each had to reach to pass. Build Compass and Research did not reach it. [The results](RESULTS.md) show by how much.

## Badges

<!-- numbers: badges -->
| Badge | What it needs, as an average over the tasks |
| --- | --- |
| Bronze | At least 5 points better out of 100. It may still be luck |
| Silver | At least 5 points better out of 100, and a gap like that comes up by luck at most 5 times in 100 |
| Gold | At least 10 points better out of 100, and a gap like that comes up by luck at most 5 times in 100 |
| Hall of Fame | Gold on the same new tasks with 2 different AI models, and better than one sentence of advice with each |

For any badge the tasks must be new and hidden. At least 10 must fit the skill's own description. Each side needs at least 12 good runs, and the AI without the skill must score 90 or less, or there is too little room to show a gain. A skill that adds, loses or changes more facts gets none.
<!-- end -->

A clearly worse result is shown too. No skill has earned a badge so far.

Skills by other people start as "Not tested yet". Being listed means that a person read the files, not that the skill was tested.

## What we cannot know

- **You cannot recompute our numbers.** The tasks, checks and raw runs are private, because a published task can no longer test anything. You have to take our word for them.
- **Small tests.** With about a dozen tasks, a small gap can be luck.
- **Our tasks are not your work.** A skill can help with ours and not with yours, or the other way round.
- **Models change.** A result holds for the model we name, on the day we name.
- **Blind is not perfect.** A skill can leave its style in the text, and a grader may notice.
- **Graders make mistakes.** They are AI models, and so was the "owner" who answered questions in the Build Compass test.
- **We test our own work.** That is why we publish the losses.
- **One agent.** We have only run these tests in Claude Code.
