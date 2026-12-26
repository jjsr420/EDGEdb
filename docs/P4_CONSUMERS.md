# EDGEdb · Missing resource consumers

Consumer evidence (`planning/p4-consumers.json`) · Missing link inventory (`planning/p4-gaps.json`) · Local trace index (`.local/structures/p4-consumers.sqlite`) · Typed archive fields (`.local/structures/p4-consumers-scan.sqlite`)

## Results across all four stock caches

The scan starts with every typed resource link in the TweakDB caches for which the stock archive catalog has no physical provider. It keeps each field occurrence and its array position. The expansion-inclusive caches overlap the base caches. Counts below apply independently to each cache.

| Evidence | 2.5 base | 2.5 EP1 | 2.51 base | 2.51 EP1 |
|---|---:|---:|---:|---:|
| Missing resource IDs | 160 | 175 | 160 | 175 |
| Fields and array members | 264 | 289 | 264 | 289 |
| IDs with at least one current owner | 112 | 127 | 112 | 127 |
| IDs found only on unowned flats | 48 | 48 | 48 | 48 |
| IDs reached through upstream selection fields | 8 | 8 | 8 | 8 |
| IDs whose direct owners appear in typed archive fields | 17 | 24 | 17 | 24 |
| IDs with an archive import or a typed reference to a consumer | 25 | 32 | 25 | 32 |
| IDs with a query member among consumers | 3 | 3 | 3 | 3 |
| IDs with a compiled script TweakDB literal among consumers | 5 | 5 | 5 | 5 |
| Distinct character records with a selection path | 2,211 | 3,286 | 2,211 | 3,286 |
| Selection record and missing resource pairs | 6,487 | 8,552 | 6,488 | 8,553 |
| All record and missing resource pairs | 7,867 | 10,701 | 7,868 | 10,702 |

An asset may have several kinds of evidence. For example, a script can refer to a record which has a route to an absent resource. The script literal proves the record reference only. It supplies no evidence that the corresponding resource was loaded. A missing provider does not make the consumer irrelevant.

## Weapon effects

`Character.Smasher.items[1]` references `Character.main_boss_adam_smasher_inline1`. Its `item` is `Items.Smasher_HMG`. The weapon’s `fxPackage` points to `WeaponFxPackage.TechShotgun`, whose `vfx_hitscan_trail_ricochet` stores the missing depot ID `6978246230271148369`. A `communitySpawnEntry.characterRecordId` field also identifies `Character.Smasher`. The receipt preserves each record ID, original field, flat key, array ordinal and byte position.

That same missing trail ID is reachable through stock selection fields from 3,233 distinct character records in each expansion-inclusive cache. The corresponding base-only count is 2,162. Separate trails and reflected impacts have their own consumer sets. An actor can appear in several of those sets. Its inventory, equipment and available attacks describe possible choices. These links do not establish a shot, ricochet or visual effect in play.

## Seven imports across three resource IDs

Earlier evidence recorded 14 archive rows in each cache. Seven are physical CR2W imports. Seven are matching archive dependency entries for the same provider and target pairs. The current index retains the two forms separately. It also reads each matching field from the Phase 3 structural pages.

- The photo mode background texture `background_cover.xbm` has a `CMesh` texture reference.
- The two debug Militech widget files have three external library imports each.
- The earlier world exception set of 1,090 IDs, 135 missing material parent IDs and 12 absent pilot resources have zero exact depot ID overlaps with this TweakDB cohort. Shared subject names do not justify a substitution.

## Archive references and orphan fields

The scan covered 489,834 distinct decoded first-block layouts and 69,990 compiled package layouts across both stock builds. It inspected 1,057,192 typed `TweakDBID` fields in structural pages and 8,905 in compiled packages. The archive table maps those layouts back to each physical provider separately. A full-width numeric match is required. The scan excludes zero values from its lookup table and makes no claim about opaque payloads.

Quest loading-screen nodes identify specific `InitLoadingScreen` records. Advertisement nodes store explicit override IDs. Dynamic vehicle spawn nodes refer to vehicle choice records. These are stronger connections than matching names. Which fields a native consumer eventually requests remains an open question.

Each cache also contains 102 unowned field occurrences in this cohort. One prefix, `Character.ma_teenager_crowd`, has a reproducible TweakDB key which occurs in typed community spawn fields. There is no matching record row in the active cache. The asset detail preserves this as `prefixHit` separately from the list of consumers.

## Query the local database

```python
from edgedb.p4_consumers import search, inspect

hits = search('stock251', 'ep1', 'Smasher')
first = inspect('stock251', 'ep1', '6978246230271148369', role='selection')
for entry in first['rows']:
    print(entry['name'], entry['depth'], entry['evidence'])
    for step in entry['steps']:
        print(step['from'], step['field'], step['idx'], step['value'], step['valueAt'])
```

Use `limit` from 1 to 200 and a nonnegative `offset` for paging. The search includes record names, labels, owner classes, resource IDs and candidate paths. The asset’s `name` retains the known path, if one exists. Proposed names remain in `proposals`. An empty result for a candidate name cannot establish that a resource is unreferenced.

Each `inspect` response includes every resource-field occurrence for one missing ID, its header imports, paired dependency rows and a page of record traces. The optional `role` restricts this page to one of three groups.

- `owner` means a schema-backed record owns a resource flat directly.
- `selection` means at least one route from this record to an owner uses only the explicit class and field pairs in [SELECT_FIELDS](../tools/p4_consumers.py). These cover weapon effects, inventory and equipment, vendor and crafting references, advertisement choices, vehicle pools, character gender choices and other stored selectors.
- `reference` retains all other incoming schema-backed routes, including comparisons and indirect associations. A presence check, exclusion or unrelated district reference cannot by itself become a selection.

A breadth-first traversal follows reverse typed links to exhaustion. It stops cycles by visiting each record once per target. If several paths reach one starting record, the display prefers the shortest selection path, then the shortest general path. All contributing source fields stay available through the SQLite `step` table. `depth` counts record links before the final resource field. `queries`, `scripts` and `archives` count physical evidence occurrences across the record set. Each record trace includes one example and the count for each evidence kind. Queries are declared memberships. Script evidence covers exact `TweakDBID` literals. Dynamic name construction remains outside this test.

For a complete list of typed first-block evidence, open `p4-consumers-scan.sqlite` and join `typed.sha` to `host.sha`. For package evidence join `compiled.pid` to `packageHost.pid`. Restrict `cat` to the chosen stock build, `k` to the requested record ID and `raw` to the same decimal string. Preserve the package and first-block offset spaces separately.

## Rebuild

The scan uses existing stock structure pages, the package index and read-only archives. The report depends on the current Phase 4 gap inventory, record, equipment and script indexes plus the earlier exception reports.

```powershell
python.exe tools/p4_consumers.py --scan
python.exe tools/p4_consumers.py
python.exe tools/p4_consumers.py --check
python.exe -m unittest discover -s tests -p test_p4_consumers.py
```

The first command refreshes the typed archive index. The second reuses that scan if its stock snapshots and structure generation match. Verification reopens all four TweakDB binaries, checks full cache digests, reads each selected flat and value at the recorded byte offsets and replays every stored path. It also checks the complete asset population through the paginated API. The scan does not launch the game, alter archives, modify the original pilot or change any gameplay record.
