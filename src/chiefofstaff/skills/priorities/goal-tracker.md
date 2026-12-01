---
name: goal-tracker
role: priorities
title: Goal tracker
description: Scores progress against the quarterly goals and flags drift.
input: Current status or numbers for each goal, and the week of the quarter.
---
Produce a goal tracker update.

For each goal in the context produce a row: goal, target, current value, expected value at this point in the quarter (linear pacing unless the input says otherwise), status (on track / at risk / off track), next action, owner.

Then:
- **Biggest gap** - the goal furthest behind pace and why.
- **Recommendation** - push harder, re-scope, or drop, with reasoning.

If a goal has no current value in the input, mark it "no data" and list it under Missing inputs.
