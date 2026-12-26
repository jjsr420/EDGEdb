# Phase 7.4 — Activation Rules & Explicit P6 Route Join (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Strict rule: only explicit CR2W import/reference edges count as links; spatial proximity is never promoted to a causal link (`runtimeClaimsMade = false`).

## Streaming Category Breakdown (`sector_descriptors`)

| Category | Descriptor Count | Share |
| --- | ---: | ---: |
| `Exterior` | 31,335 | 62.6% |
| `Navigation` | 7,657 | 15.3% |
| `Interior` | 5,934 | 11.8% |
| `Quest` | 5,153 | 10.3% |
| `AlwaysLoaded` | 8 | 0.0% |

## Conditional / Layer Variants (`sector_variants`)

| Metric | Count |
| --- | ---: |
| Total variant rows | 34,544 |
| Distinct sector keys with variants | 5,197 |
| Distinct variant names | 3,044 |
| Distinct `variant_id` values | 5,328 |
| Distinct `node_ref` targets | 2,864 |

### Top 10 Variant Names

| Name | Count |
| --- | ---: |
| `(null)` | 2,588 |
| `assets_variant` | 1,775 |
| `default` | 1,728 |
| `on_off_switch` | 1,501 |
| `loot` | 1,338 |
| `gps_path` | 966 |
| `bodies` | 749 |
| `final_loot` | 711 |
| `prolog_blockades` | 506 |
| `Cyberspace_110` | 458 |

## Explicit P6 ↔ P7 Import/Reference Join

| Direction | Edge Rows | Distinct `(src, dst)` Pairs | Distinct P7 Keys | Distinct P6 Keys |
| --- | ---: | ---: | ---: | ---: |
| `quest -> p7` | 0 | 0 | 0 | 0 |
| `scene -> p7` | 0 | 0 | 0 | 0 |
| `p7 -> quest` | 0 | 0 | 0 | 0 |
| `p7 -> scene` | 3,410 | 1,949 | 1,118 | 433 |

- Among distinct P6 scenes imported directly by P7 resources: **4** also have at least one P6 quest caller (joining P7 world/sector assets → P6 scene → P6 quest caller).

## Sample Explicit `p7 -> scene` Links

| P7 Resource Key | Scene Key | Scene Path | Has Quest Caller |
| --- | --- | --- | --- |
| `depot:1001817158799381164` | `depot:16579692714767556542` | `ep1\openworld\scene\chats\golden_pacific\cz_golden_pacific_chat_011.scene` | `no` |
| `depot:1001817158799381164` | `depot:9937783574023609407` | `ep1\openworld\scene\conversations\civilians\ep1_combat_zone_conversation_012.scene` | `no` |
| `depot:10052966590254825825` | `depot:14057611671471734075` | `ep1\openworld\scene\chats\container_zone\cz_container_zone_chat_012.scene` | `no` |
| `depot:10052966590254825825` | `depot:5276887694363536694` | `ep1\openworld\scene\chats\container_zone\cz_container_zone_chat_024.scene` | `no` |
| `depot:10061982511221093990` | `depot:11395661568262234018` | `base\open_world\scenes\generic_vendors\antique_generic_store.scene` | `no` |
| `depot:10061982511221093990` | `depot:3909330075475257599` | `base\open_world\scenes\generic_vendors\grill_generic_store.scene` | `no` |
| `depot:10061982511221093990` | `depot:4257733801176767167` | `base\open_world\scenes\generic_vendors\chinese_food_store.scene` | `no` |
| `depot:10064557127909433551` | `depot:4257733801176767167` | `base\open_world\scenes\generic_vendors\chinese_food_store.scene` | `no` |
| `depot:10069223603514714017` | `depot:12208199803118552305` | `base\open_world\scenes\generic_vendors\audio_generic_store.scene` | `no` |
| `depot:10069223603514714017` | `depot:4981789640306329765` | `base\open_world\scenes\chats\wellsprings\hey_spr_chat_22_sts_wat_lch_01.scene` | `no` |

## Limits

- Only direct CR2W import/reference edges are counted in `explicitP6Join`; indirect entity/device/workspot indirection is not expanded here.
- Spatial proximity between a trigger/sector and a quest/scene resource is never treated as a causal link.
- All 34,544 conditional `sector_variants` rows remain discoverable in `.local/p7/world.sqlite` regardless of runtime toggle state.
