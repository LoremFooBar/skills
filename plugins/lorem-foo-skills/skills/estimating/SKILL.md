---
name: estimating
description: Estimate how long a software task takes when AI agents write most of the code. Sizes the task by what still takes calendar time (deploy order across services, migrations, changes customers see, rollout, testing in real environments, waiting on people) instead of by lines of code, and gives two numbers - the time spent working with the agent, and the calendar time until the change is live. Use when asked "how long will this take", "estimate this", "size this ticket", "is this a day or a week", "when can this ship", before giving a time estimate for a whole task or plan, and when an earlier estimate turned out wrong.
---

# Estimating with AI agents

AI agents write code fast. The size of the diff, the number of files, and how hard the code looks are poor signals of how long a task takes. A 2,000-line change in one service can be live the same day. A 20-line change that adds a database column and a new status value can take a week.

Estimate by what still takes calendar time.

## What takes calendar time

Check each item. Each one that applies adds time, and most of that time is waiting, not typing.

1. **Services and deploy order.** How many repos and services change? Must one deploy before another (for example, the consumer of a new field before the producer)? Each step in the order is a separate deploy, review and check.
2. **Data changes.** Schema migrations, new enum values that older services do not know yet, data backfills. A backfill on a large table can run for hours or days, and it often needs a dry run first.
3. **Changes customers see.** Messages, notifications, emails, tickets created in customer systems, status values, UI text. These need a product decision on the exact behavior, and often an announcement.
4. **Rollout.** Feature flags, turning it on per customer or per tenant, monitoring after release, removing the flag later.
5. **Testing that needs a real environment.** Third-party integrations (Slack, Teams, cloud providers), staging data, load that only production has. Unit tests do not cover these.
6. **Waiting on people.** Open product decisions, code review, another team's work, access requests, a change window.

If none of these apply, the task is probably small, even if the code change is large.

## Give two numbers

When they differ, give both:

- **Working time:** the time the user spends reading, deciding, reviewing and testing with the agent.
- **Calendar time:** the time until the change is live in production and confirmed to work.

Name the item from the list above that makes the calendar time long.

Example: "About 2 hours of work together. 3–4 days until it is live, because the migration must deploy and finish before the API change can go out."

## How to estimate a whole task

1. Find out what must change. Read the code and the ticket. An estimate made from a ticket title is a guess. Say so if you have not read the code.
2. Go through the list above and write down each item that applies.
3. Give a range in concrete units ("1–2 days", not "a bit of work"). Say what would move it to the high end.
4. List the open decisions separately. They block the work, and the estimate assumes they are made.

## Calibration

| Effort | Typical shape |
|---|---|
| under half a day | config or catalog change, hide a setting |
| about 1 day | 1–2 repos, no migration, clear spec |
| 2–3 days | one service, new logic or query, a flag, some product questions |
| 5–8 days | many repos, a migration or a new shared enum, a change customers see |
| more than 8 days | split it into smaller tasks first |

## Passing estimates

For a short estimate in the middle of other work ("this fix takes about an hour"), skip the full process. Still use concrete units, and still give the calendar time when it differs from the working time.

## Common mistakes

- Sizing by the size of the diff.
- Treating "the code is written" as "done". Review, deploy, rollout and monitoring come after.
- Forgetting the wait for code review and for other people's decisions.
- Giving one number when the working time and the calendar time are far apart.
