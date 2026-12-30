# 0005: Prices are downloaded by the user and not redistributed

Status: accepted, 2026-12-30

## Context

Real prices make the lessons concrete, but few sources let others pass them on. The data library of Kenneth French allows statistics, charts and figures and forbids redistribution in any form. The public files of Binance were looked at, too, and are not used: a download binds the user to a duty of compensation, and derived figures would need a licence that does not fit this repository ([terms](../data.md)).

## Decision

- `fluke data` downloads from the French library only, to a folder of the user outside the repository, and shows where the terms are.
- All other prices come as a CSV file of the user.
- Repository, tests, logs and site contain synthetic data and derived figures only. Tests of the readers use made-up files in the format of the sources.
- A file from the network is hostile input: a fixed host, limits on size and strict validation.
- Published figures that were derived from real prices name their source.

## Consequences

- Results on real prices cannot be reproduced offline, and a source can change or disappear.
- The laboratory works completely without real prices.
