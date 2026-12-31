# Design decisions

**Price each minute instead of using a fixed risk cutoff.** A fixed cutoff overfills the queue on busy days and wastes time on quiet ones. The price comes from the last 300 actions and the time left today, so it follows traffic. The cost: the same action can be reviewed in the morning and not in the afternoon.

**A loss limit sits above the budget.** Without it, a large refund could run just because the minutes were gone. The team may therefore go over budget, and the app shows it.

**Learn from risk-weighted counts.** Reviewers mostly see suspicious actions. Counting their findings at face value would make every action look dangerous, so each review counts in proportion to how risky the action already looked.

**A planted request copies an older request, not the current one.** The first version copied the current one. While testing the app I saw the same customer twice in the queue, which gave it away.

**Planted requests use review time.** Leaving them out of the meter would let a careful reviewer work out how many were waiting.

**Approval is tied to a fingerprint of the action.** Otherwise an agent could get $10 approved and run $10,000.

**SQLite.** One file makes the demo easy to run, and a single writer makes "only one person can decide" simple to guarantee. Several servers would need PostgreSQL.
