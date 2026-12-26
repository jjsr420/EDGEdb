# EDGEdb public checkpoint

[Handoff](HANDOFF.md) · [Study index](docs/STUDY_INDEX.md) · [Evidence rules](docs/RULES.md) · [Script order](docs/RUN_ORDER.md)

## Complete PostgreSQL publication

The [full database](docs/FULL_DATABASE.md) covers 32 application tables in `public` and 315 structure tables in 73 study schemas. Those 347 tables contain 129,942,874 rows. The [release inventory](pg/reference-tables.json) covers each table, both catalog splits, and fingerprints of the projected evidence. The [release checksums](pg/publication.json) identify the matching private inputs.

The release test started from the 304-file source ZIP, built an empty PostgreSQL 18.3 database, then restored its backup to a separate empty database as a non-administrator owner. Both comparisons passed with identical results, including 315 structure manifest entries and eight detailed row projections. The restored database passed both catalog checks and all 133 API checks with texture previews disabled. Large tables were compared by schema and exact row counts. See [verification coverage](docs/FULL_DATABASE.md#check-the-result) for details.

## Reference counts

Each profile in [game-builds.json](edgedb/game-builds.json) covers 57 stock archives including EP1 and three caches. The game executable selects the profile. SHA-256 checks authenticate the listed inputs. See [the toolchain and acquisition notes](docs/TOOLCHAIN.md) for the build IDs and the retained GOG copy.

| Catalog | GOG release | File version | Providers | Inspections | Edges |
| --- | --- | --- | ---: | ---: | ---: |
| `stock25` | `2.5_RedModFix` | `3.0.5813403` | 592,631 | 592,631 | 5,044,207 |
| `stock251` | `2.51` | `3.0.5832351` | 592,669 | 592,669 | 5,045,615 |

The 2.51 total includes 856,912 archive dependencies, 4,113,596 header imports and 75,107 media rows. A dependency and its corresponding import are two records. The archive dependency correspondence check found zero unmatched rows. Provider counts include duplicate file copies. The inventory alone has fewer edges than the published deep database.

Compare counts and source digests across machines. Snapshot and generation identifiers incorporate file metadata, input order or worker source hashes. They can change even when stock content matches. Keep old evidence bound to its recorded identifiers.

## Later studies

The [P5/P6 join](docs/P6_ANIM_JOIN.md) records `joinComplete = true` after closing `P5.1-graph-ownership`, `P5.1-animset-population-coverage`, `P5.1-scene-anims-absent-in-stock` and `P6-indirect-scene-reachability`. The [P7 report](docs/P7_EXIT.md) depends on P6. Read the [P8 report](docs/P8_EXIT.md) together with its [reproduction notes](docs/P8_REPRODUCTION.md). Five checks passed for a single recorded observation. Fourteen predictions remain unobserved.

## Verify a rebuild

1. Run `python -B -m edgedb catalogs`. Verify the selected catalog has the inspection and edge counts above.
2. Run `node pg/etl.mjs --core-only --catalog stock251 --check` for a 2.51 catalog, or substitute `stock25`. This checks local inputs without connecting to PostgreSQL.
3. After importing and starting the API, run `node pg/test-core.mjs`. For the optional deep tables, match the published ledger hash and the import counts. For P8, check the observed row has both a runtime claim and the recorded session.
4. Run the offline tests listed in [the README](README.md#tests). Missing private studies are reported as skips where applicable. A successful public test run does not certify the private reports.
