# EDGEdb · Names for stock archive entries

Read the report (`planning/close-names.json`) · Earlier name search (`planning/repair-names.json`) · [Gameplay references](CLOSE_RESOURCES.md)

The physical files already exist. The search adds full path candidates that reproduce the exact depot ID and agree with the decoded resource class. A match provides a way to search the local archive. It cannot establish which original source path a developer intended.

| Depot ID | Additional matching filename | Stock builds |
| --- | --- | --- |
| 12252414807608406630 | `mproxy_porsche_911turbo_cabrio.mesh` | 2.5 and 2.51 |
| 2695196000053194175 | `v_sport2_porsche_911turbo__ext01_interaction_collider_02.mesh` | 2.5 and 2.51 |
| 4007679156367596499 | `wex_mq062_wex_1.app` | 2.51 |
| 17792323072021480860 | `h0_000_ma_c__basehead.ent` | 2.51 |

## How to interpret the Porsche results

The collider candidate uses an observed stem under the Porsche mesh directory. The second candidate follows the stock manual proxy naming convention. It combines the Porsche 911 Turbo model, the Cabrio appearance and the `mproxy_` prefix. Both meshes are roughly 2.097 metres wide. They have different vertical bounds, bindings and buffer layouts. The report preserves their distinct archive ordinals.

## What remains unnamed

Three of the previous five files in 2.5 and nine of the previous thirteen in 2.51 remain unnamed. Both builds include a narrow mesh with body and light material labels, and two grayscale 1024 × 1024 textures. The textures use `TCM_QualityR`. Their decoded buffer sizes are 699,064 and 174,776 bytes. The smaller one has an explicit PC mip bias of one. No complete tested spelling matched either key. In 2.51 the six other entries comprise two appearance resources, two meshes and two cooked prefabs.

## Inspection and reproduction

Run `python.exe tools/close_names.py` or `python.exe tools/close_names.py --check` in EDGEdb. The reader uses the pinned local vocabulary shared with the gameplay spelling pass. It tests 113,738 directory prefixes and 393,674 stems under the observed class extension, then checks vehicle proxy variants. Verification rechecks full names, class, snapshot and the stock provider’s indexed header digest.

Each catalog contains `recovered` and `remaining` maps keyed by the original decimal depot key. The separate `evidence` rows include the source archive and ordinal, header digest, embedded labels, selected field values and buffer descriptors. Stored buffer checksums are metadata. No geometry equivalence is inferred from them.
