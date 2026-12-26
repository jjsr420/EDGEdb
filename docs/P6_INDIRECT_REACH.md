# P6 — Indirect Scene → `.anims` Reachability (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Question: can named scenes reach `.anims` sets **indirectly** — through `workWorkspotResource` hosts, `entEntityTemplate` hosts or nested scenes — beyond the direct scene → `.anims` typed imports of the P5 × P6 join?
- Sources: stock251 catalog import edges, `.local/p6/scenes.sqlite`, `planning/p5-motion-index.json`, `.local/types/types.sqlite`. `runtimeClaimsMade = false`.
- Counting convention: names deduped into a k → last-name dict, extensions tested there; edge counts are raw catalog rows (SQL name joins duplicate rows because `names` holds multiple rows per key).

## Result

- **On the earlier 30-set smart-object sample, the workspot route recovers exactly 1 of the 25 sets the direct join misses**: `base\animations\vehicle\special\v_militech_wyvern\av_militech_wyvern.anims` (`depot:8239717494808580561`), adding 4 pairs and 8 events.
- Combined scene coverage on that 30-set sample becomes **6 of 30 sets, 84 of 622 pairs, 601 of 3,952 events**; 24 sets, 538 pairs and 3,351 events stay unreachable from named scenes via import edges on that sample.
- **Current status:** superseded for population coverage by the full decoded census of all 3,509 existing scene-referenced sets (`docs/P51_ANIMSET_CENSUS.md`, `planning/p51-animset-census.json`): every existing scene-referenced set joins directly through scene import edges (`seam.joinComplete = true`, zero remaining; 35,604 pairs, 86,659 events). The other 17,320 scene-referenced `.anims` keys across all scene copies (17,315 named-scene + 5 unnamed-only) have no stock provider and remain absent negative evidence. This study remains the closed `P6-indirect-scene-reachability` route record.
- **The entity-template route has no scene entry point**: named scenes hold **0** `→ .ent` import edges, while 207,800 `entEntityTemplate → .anims` edges exist elsewhere in the graph. Unreachable from scenes by construction.
- The nested-scene route adds nothing by construction: a nested scene's own `.anims` imports are already inside the 20,824-key scene-referenced population (1479 scene → scene edges, 906 distinct nested targets).
- Neither second hop is a typed animation selection field: `.local/types/types.sqlite` shows 21 `animAnimSet`-typed properties across 20 classes, and neither `workWorkspotResource` nor `entEntityTemplate` is an owner. Reachability through these routes is import-exposure evidence, not selection evidence.

## Population (recomputed, matches the P5.1 study)

| Metric | Count |
| --- | ---: |
| Named scenes | 8,612 |
| Scene-referenced `.anims` keys | 20,824 |
| …existing in stock | 3,509 |
| …absent in stock | 17,315 |

## Route W — scene → workspot → `.anims`

| Metric | Count |
| --- | ---: |
| Named scene → `.workspot` edges (raw rows) | 44,402 |
| Distinct scene → workspot pairs | 22,201 |
| Distinct workspot hosts | 2,484 |
| Host → `.anims` edges from those hosts | 46,118 |
| Distinct `.anims` targets | 2,517 |
| Already scene-referenced | 1,868 |
| Indirect-only keys | 649 (648 existing, 1 missing) |

## Route E — scene → entity template → `.anims`

| Metric | Count |
| --- | ---: |
| Named scene → `.ent` edges | 0 |
| `entEntityTemplate → .anims` edges in the graph | 207,800 |
| `workWorkspotResource → .anims` edges in the graph | 99,152 |

## Route S — scene → nested scene → `.anims`

| Metric | Count |
| --- | ---: |
| Named scene → `.scene` edges | 1,479 |
| Distinct nested scene targets | 906 |

## P5.1 indexed-set join after the indirect route

| Metric | Direct join | Indirect adds | Combined |
| --- | ---: | ---: | ---: |
| Sets | 5 | 1 | 6 of 30 |
| Pairs | 80 | 4 | 84 of 622 |
| Events | 593 | 8 | 601 of 3,952 |

## Example chain (the recovered set)

- `base\open_world\mini_world_stories\westbrook\mws_wbr_01\scenes\mws_wbr_01.scene` → `base\workspots\drone\drone_scan_placeholder.workspot` → `base\animations\vehicle\special\v_militech_wyvern\av_militech_wyvern.anims`

## Limits

- Reachability is computed over stored import edges of the stock251 catalog only; dynamic construction, gameplay selection and playback remain unobserved.
- The workspot route is generic (no typed animset field on `workWorkspotResource`), so a reached `.anims` set is exposure evidence, not a selection claim.
- Entity templates do import `.anims` in stock, but no scene imports an entity template, so the template route cannot extend scene reachability through import edges.
- Deeper chains (template → template, workspot → workspot) were not followed; the direct scene join and these two-hop routes bound the studied paths.
- No runtime claim is made; `runtimeClaimsMade = false`.
