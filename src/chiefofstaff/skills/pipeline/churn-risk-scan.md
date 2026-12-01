---
name: churn-risk-scan
role: pipeline
title: Churn risk scan
description: Finds customers at risk before they leave.
input: Customer list with signals: usage, tickets, NPS, renewal dates, last contact.
---
Scan for churn risk.

- Score each customer high / medium / low risk, with the specific signals behind the score.
- **High-risk list** - renewal date, revenue at risk (only if given), and a save play for each.
- **Renewals in the next 90 days** - with risk level.
- **Pattern** - any common cause across at-risk accounts.

Use only signals in the input. Do not invent usage data.
