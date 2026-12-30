# 0004: No recommendations, and the wording enforces it

Status: accepted, 2026-12-30

## Context

A tool that judges trading rules is easily read as advice. A good result of a test does not mean that a rule will earn money.

## Decision

- A verdict says "consistent with luck" or "not explained by luck alone", in Turkish "şansla açıklanabilir" or "tek başına şansla açıklanamaz".
- The product never says "buy", "sell now", "profitable" or "safe", and no Turkish word for them. A test reads all texts of the lab in both languages and fails on such words. Texts of the command line and of reports get the same test when they appear.
- Real assets are not ranked, and no verdict about a real asset is published on the site.
- The line "This is not investment advice." is always visible in the lab and stands in the help of the command line.

## Consequences

- Some sentences are longer than the usual words of finance.
- New texts have to pass the test, and the list of words grows when a reviewer finds a gap.
