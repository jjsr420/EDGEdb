# EDGEdb | Material parent gaps

Machine-readable breakdown (`planning/chain-gaps.json`) · Original render census (`planning/render-evidence.json`) · [Rebuild script](../tools/p3_chain_gaps.py)

**All 477 incomplete material chains per build stop at the first external parent.** The references occur in 257 physical files and point to 135 distinct resource IDs. Neither stock catalog supplies a provider for any of those IDs. No gap was attributable to a deeper missing parent, traversal depth or a loop.

## Coverage

| Full traversal | Stock 2.5 | Stock 2.51 |
| --- | ---: | ---: |
| Physical `baseMaterial` fields | 901,164 | 901,650 |
| Reached one template layout | 900,687 | 901,173 |
| Reached several template layouts | 0 | 0 |
| Missing direct parent | 477 | 477 |

The missing IDs and their individual occurrence counts agree across builds. Of the 477 references, 243 live in packed material buffers and 234 in ordinary object chunks. Mesh files account for 391 fields, cooked prefabs for 41, entity templates for 35, material instances for seven and world effects for three.

| Parent identity in each build | IDs | Fields |
| --- | ---: | ---: |
| Level design test kit | 7 | 193 |
| Other recorded paths | 25 | 55 |
| No recorded path | 103 | 229 |

The 193 kit references include 141 to `ld_kit_checker_orange.w2mi`. One example is the three-metre pipe mesh `ld_kit_pipe_3m_a.w2mesh`. A test path alone does not establish whether a file appears in play.

The most frequent unnamed ID, `depot:9938835897891305118`, occurs 17 times across slots including `1_red_decal`, `skin` and eye makeup. One example is `hx_004_pwa_c__young_iris_makeup_02.mesh`. Neither stock catalog supplies a path for this ID. The slot labels describe the owning mesh only.

## Alternative evidence

A case-insensitive filename comparison found other decoded materials with matching filenames for five missing IDs covering 30 fields.

| Missing filename | Fields | Other paths per file | Evidence |
| --- | ---: | ---: | --- |
| `cyberware_01.mi` through `cyberware_03.mi` | 15 | 1 each | The references use the male base head texture folder. The existing materials use the common facial customization folder. |
| `glass.mi` | 12 | 4 | The missing reference is in the Pacifica container zone. Other paths include a spotlight texture folder. |
| `balckbodyradiation_v2.mt` | 3 | 1 | The spelling is preserved in the EP1 and base shader paths. |

The IDs differ. No substitution is justified by the filename alone. A useful follow-up would compare the parameters expected by each affected child with those exposed by the candidate template, beginning with the three cyberware IDs and the shader.

## Reproduce

Run `python.exe -B tools/p3_chain_gaps.py` from EDGEdb after the render census. The script checks snapshots and generation, opens both catalogs and the materials and geometry indexes read-only, then replays all parent branches including embedded references. It requires the same aggregate counts as the render census before publishing. It checks each failed ID against the provider and name tables in both builds.

Each `catalogs[build].targets` entry contains the missing ID, available names, occurrence count, observed slot labels, a physical source example and any alternative filenames. The example includes the source key, provider ID, ordinal, owner and field offset. For a negative owner, the offset is relative to the packed material buffer. The numeric owner is an internal identifier and cannot be used directly as an object chunk index. Counts are physical field occurrences, independent of engine load order or visible draw calls.
