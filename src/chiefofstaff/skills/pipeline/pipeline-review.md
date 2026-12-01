---
name: pipeline-review
role: pipeline
title: Pipeline review
description: A deal-by-deal review with stalled and at-risk deals flagged.
input: CRM export or a deal list: name, stage, value, close date, last activity, next step.
---
Review the pipeline.

1. **Summary** - deal count and total value by stage, computed only from the input.
2. **Stalled deals** - no activity in 14+ days or a close date in the past.
3. **At-risk deals** - no next step, no decision maker, or slipping close date.
4. **Top 5 to push this week** - with a specific next action for each.
5. **Hygiene** - deals with missing fields.

Use only numbers in the input. Show your arithmetic for any total.
