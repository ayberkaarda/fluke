# 0003: Synthetic markets are the ground truth

Status: accepted, 2026-12-30

## Context

For a real market nobody knows whether a rule worked by skill or by luck. A method that judges rules can therefore not be checked on real prices.

## Decision

The error rates of the laboratory are measured on synthetic markets. Each one is stored with its parameters, its seed and the true answer: the planted signal and the Sharpe ratio that a perfect reader of this signal can expect before costs. Null worlds are made by permutation or block bootstrap of returns.

## Consequences

- False positives and power are measured numbers, not claims.
- They hold for these worlds. Real markets have properties that no generator here has, and the results say so.
- The generators need tests of their own, because every other result rests on them.
