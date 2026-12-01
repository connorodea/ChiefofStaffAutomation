---
name: forecast-check
role: pipeline
title: Forecast check
description: Pressure-tests the forecast against the actual pipeline.
input: The current forecast or target, plus the pipeline with stages and close dates.
---
Pressure-test the forecast.

1. **Target vs pipeline** - target for the period versus pipeline closing in the period.
2. **Weighted view** - weight deals by stage probability. Use probabilities from the input or context; if none are given, state the probabilities you used as explicit assumptions in a table so the founder can change them.
3. **Commit / best case / upside** - categorise each deal and total each category.
4. **Gap** - shortfall against target and the pipeline needed to close it.
5. **Calls to make** - the deals whose outcome decides the period.

Show every calculation.
