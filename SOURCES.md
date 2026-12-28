# Sources and reuse

Original software, interface artwork, synthetic demo and generated evaluation fixtures are under the [MIT License](LICENSE) ([OSI text](https://opensource.org/license/mit)). No fonts, icon packs, model weights or package runtimes are vendored.

## Public data

Only [fixtures/penguins.csv](fixtures/penguins.csv) is third-party data. This is the unmodified [simplified CSV](https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/inst/extdata/penguins.csv) from Horst, Hill and Gorman, *palmerpenguins*, [CC0](https://allisonhorst.github.io/palmerpenguins/#license) ([dedication](https://creativecommons.org/publicdomain/zero/1.0/)). It contains 344 animal observations. SHA-256 is `f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93`.

Original data from Palmer Station Antarctica LTER and K. Gorman, Environmental Data Initiative, 2020. [Adélie](https://doi.org/10.6073/pasta/98b16d7d563f265cb52372c8ca99e60f), [Gentoo](https://doi.org/10.6073/pasta/7fca67fb28d56ee2ffa3d9370ebda689), [Chinstrap](https://doi.org/10.6073/pasta/c14dfcfada8ea13a17536e73eb6fbe9e). See also [Gorman et al., 2014](https://doi.org/10.1371/journal.pone.0090081).

## Design references and external tools

* [Python and standard library](https://docs.python.org/3/license.html) under the PSF license and applicable notices. SQLite core is [public domain](https://sqlite.org/copyright.html). The installed Python must expose [SQLite FTS5](https://sqlite.org/fts5.html) for indexing and weighted BM25 ranking.
* [PROV-O wasDerivedFrom](https://www.w3.org/TR/prov-o/#wasDerivedFrom) informed the upstream relationship. Shoal stores a simple directed graph and does not implement the PROV serialization.
* Optional browser tests use [Playwright Python](https://github.com/microsoft/playwright-python/blob/main/LICENSE) under Apache-2.0 and a separately installed [Chromium](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) with its own component notices.
