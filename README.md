# Review Budget

Companies ask people to approve what AI agents do. When there are too many requests, people start clicking Approve without reading.

Review Budget treats human attention as limited. You tell it how many minutes of review your team has each day. It spends those minutes on the actions where a mistake would cost the most, lets low-risk actions run, and plants fake bad requests to check that the reviews are real.

![The review queue](docs/queue.jpg)

## Try it

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
cd web && npm install && npm run build && cd ..
uv run review-budget demo
```

Open http://127.0.0.1:8400. The demo is a made-up shop: the customers, agents and earlier reviews are scripted, and no AI model is called.

## How it decides

1. An agent asks to do something, such as refund $80. It gets back an ID and a status, never the reason, so it can't learn to work around the rules.
2. The gateway estimates the expected loss: the chance that the action is wrong, times what it would cost. The chance starts from the policy file and is updated by what reviewers find.
3. Recent traffic sets a price for a minute of review. Actions worth more than that price go to a person.
4. Some actions always need a person: anything marked that way, and anything above a loss limit, even when the minutes have run out.
5. An approved action can run once, and only exactly as approved.

Two checks keep it honest:

- **Planted requests.** Some queue items are clearly wrong on purpose. They look like the others and can never run. If reviewers approve too many, the gateway sends more actions to people until they improve.
- **Spot checks.** A random sample of the actions that skipped review is checked afterwards.

![Whether reviews are working](docs/overview.jpg)

## Does it work?

Only in simulation so far. This is 200 runs of a 20-day month in the made-up shop, with 200 actions a day, where reviewers get worse the more they read (74% of bad actions caught after 50 items):

| Strategy | Loss per day | Review time per day |
|---|---|---|
| Review nothing | $1,116 ± 53 | 0 min |
| Review at random | $938 ± 48 | 26 min |
| Review everything over $100 | $725 ± 35 | 24 min |
| Review everything | $450 ± 34 | 146 min |
| **Review Budget** | **$297 ± 23** | **30 min** |

If reviewers never got tired, reviewing everything would win easily: $47 a day against $243. The case for this tool depends on fatigue being real and on review time being short. The policy also knows which warning signs matter in this shop. When I made it underestimate all of them, its loss went from $297 to $321.

[All results](docs/simulation-output.txt), or run them yourself: `uv run python -m review_budget.simulation`

## Put a tool behind it

```python
from review_budget.client import GuardedTool

refund = GuardedTool(url, token, "issue_refund", run=payments.refund)
refund(idempotency_key="order-1182", amount=80, order_total=120, customer="Ada")
```

`payments.refund` runs only after the gateway approves. In production, keep the payment credentials out of the agent: an agent that holds them can skip the gateway.

To run it for real, set `REVIEW_BUDGET_TOKENS` (see `.env.example`), edit [the policy](src/review_budget/policy.yaml), and use `uv run review-budget serve`.

## Code

| | |
|---|---|
| `risk.py` | Chance and cost of a mistake |
| `allocator.py` | Price of a minute, and the review decision |
| `attention.py` | Planted requests and the catch rate |
| `service.py` | Rules for agents, reviewers and managers |
| `store.py` | SQLite, and a ledger that shows tampering |
| `web/` | React app |

Tests: `uv run pytest`. More: [product brief](docs/product-brief.md), [design decisions](docs/decisions.md).

## Limits

- One server and one SQLite file. Tokens stand in for real sign-in.
- The gateway trusts the facts an agent sends. A real setup should look up amounts and customers itself.
- The ledger shows edits, but someone with full database access could rebuild it. Store its latest hash somewhere else.
- Planted requests only measure mistakes a careful reader can see.
