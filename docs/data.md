# Data

The repository and the site contain synthetic data and derived figures only. Prices from real markets are downloaded by the user, stay on that computer, and are never committed. This page records what the sources allow. It is a summary by the authors and not legal advice; the linked texts decide.

| Source | Read on | Result |
|---|---|---|
| [Kenneth R. French data library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) | 2026-12-30 | used, on the computer of the user only |
| [Binance public data](https://data.binance.vision/) | 2026-12-30 | not used |

## Kenneth R. French data library

Read: the text on the page of the library. In its own words: "Since it is available, we allow others to use it as academics would, to produce summary statistics, charts, and figures. We do not allow redistribution of the data in any form, including in software that is distributed." The permission may be withdrawn in the future.

Copyright: Eugene F. Fama and Kenneth R. French. The returns are made from the CRSP database.

## Binance public data: looked at and not used

Read: the [Vision Dataset Terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md), version 1.1 of 2026-12-21.

Whoever downloads the files is deemed to accept a duty to compensate Binance for claims by others (1.4, 11.3) and the general terms of use, whose text could not be read for this check. Figures that are derived from the files would stand under CC BY-NC-SA 4.0 (2.4, 4.7), which does not fit a repository under Apache-2.0. Fluke therefore has no download for this source.

## What follows for Fluke

1. `fluke data` contacts only the host of the Kenneth French library, and only when the user asks for it.
2. Downloads go to the data folder of the user, outside any repository.
3. No raw price, no list of returns and no series that would allow to rebuild one is committed or published. Summary statistics, charts and figures are, with the name of the source. The [study on real returns](results.md#well-known-rules-on-real-returns) publishes ratios, p-values and counts.
4. Any other prices can be used as a CSV file of the user, who is responsible for the right to use them. The file stays on that computer.
5. Tests use files that were made up in the format of the source.
