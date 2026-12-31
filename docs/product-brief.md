# Product brief

**User.** The operations lead who answers for what AI agents do to customers' money and accounts.

**Problem.** Approval steps are added for safety, but nobody measures them. As agents do more, reviewers get more requests than they can read. The approval log still looks perfect.

**Bet.** Teams will accept that some actions run without review if they choose the limit, can see the expected loss, and get proof that the remaining reviews are real.

**First version.** One queue, one daily time budget, planted requests, spot checks, and a loss limit that always applies.

## What we chose not to build

- **Automatic approval by another AI.** It hides the question of who is accountable.
- **Scores for individual reviewers.** Planted requests would become a way to police staff. The catch rate is for the whole team.
- **A rule editor in the app.** Changing what agents may do should go through code review.
- **Reasons sent to agents.** They would help an agent learn to avoid review.

## How we'd know it works

| Measure | Why |
|---|---|
| Loss from agent mistakes, per 1,000 actions | The outcome |
| Share of planted requests caught | Whether reviews are real |
| Mistakes found in spot checks | Whether the risk estimates are right |
| Time agents wait for a decision | The cost to customers |

## When we'd stop

- Reviewers catch over 95% of planted requests with no budget at all. Then fatigue isn't the problem.
- Teams won't let any action run without review, even with a low limit.
- Reviewers can tell planted requests from real ones.

## Still to learn

No users have been interviewed yet. The first questions: How many approvals do you handle on a bad day? When did you last reject one? Would planted requests feel fair to your team?
