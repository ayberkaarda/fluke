# 0005: Prices are downloaded by the user and not redistributed

Status: accepted, 2026-12-30

## Context

Two sources give prices without an account: the public files of Binance and the data library of Kenneth French. Both allow this kind of local use. The library forbids redistribution in any form. Binance forbids hosting its files for others ([terms](../data.md)).

## Decision

- `fluke data` downloads prices to a folder of the user, outside the repository, and shows the source of the terms.
- Repository, tests, logs and site contain synthetic data and derived figures only. Tests of the readers use made-up files in the format of the sources.
- A file from the network is hostile input: fixed addresses, limits on size, a checksum if the source gives one, and strict validation.
- Published figures that were derived from Binance data name their source and stand under CC BY-NC-SA 4.0, not under the licence of the code.

## Consequences

- Results on real prices cannot be reproduced offline, and a source can change or disappear.
- The laboratory works completely without real prices.
