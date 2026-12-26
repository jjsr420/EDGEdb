# EDGEdb | Stock physical references beyond the twelve

The 2.51 supplement contains **1,400 distinct IDs** after excluding the twelve pilot keys. All lack a direct provider in the fresh stock archive catalog. Sixty-five also occur in the external import study, leaving 1,335 additional IDs. The replay checks each ID against the stock catalog, indexed structures and the two fresh gameplay caches. No game process, settings or installed mods enter the test.

Evidence by ID (`planning/classify-physical.json`) | [Replay tool](../tools/classify_physical.py) | Fresh inventory (`planning/fresh-imports.json`)

| Evidence | IDs | IDs flagged for review | What establishes a review case |
|---|---:|---:|---|
| Numeric placement origins | 1,026 | 0 | Stored placement metadata; no archive import requests it |
| EP1 sector resources | 13 | 13 | Serialized import and placement without the requested provider |
| Cooked mesh references | 50 | 46 | Placed slot with no explicit hidden state on at least one owner |
| Drone animation set | 1 | 1 | Absent authored reference alongside a separate compiled Wyvern route |
| Material parents | 135 | 11 | Named selection, every stored look on a referenced mesh, or a placed effect |
| Gameplay resource fields | 175 | 13 | Upstream selection, direct import or an actual cache-dependent template |
| **Total** | **1,400** | **84** | |

The `risk` flag identifies a concrete static route needing review. It does not predict an error in play. One of those 84 also has a `compiled` route and two have a `conditional` route. This study found no grounds to mark a key `handled`. The classification layer marks the 1,026 placement origins as `metadata` and counts them as explained without a risk flag. The other 290 keys stay unflagged in this study and remain open.

## Placement origins and the assets on their nodes

We reread 38,173 packed placement rows and checked each source value at offset `144 × record index + 104`, along with its owning chunk and instance. For every tracked cooked slot we also checked the role, key and byte position in the sector tail. The source value matches an owning node's `sourcePrefabHash` for 626 IDs, a different node for 81, and only cooked records for 319. A matching hash supports source provenance. It cannot establish a file load. The review layer records all 1,026 origins as retained placement metadata and closes them as review items. This does not prove that native or dynamic code never reads the number as a file key.

Of those records, 34,048 have a nonzero tracked asset link. Direct coverage is complete on 34,040 records, including **all records for 807 origin IDs**. All 76 IDs without any linked asset have a matching `sourcePrefabHash` on an owning node. Other records can have no relevant resource field. A zero decal slot is excluded from asset counts.

Eight placement records have separately missing links. The indicated prefab paths are inferred from the stored ID. The five linked asset spellings come directly from stock import headers.

| Placement origin | Owner field | Missing linked asset | Records |
|---|---|---|---:|
| `319147729049413380`, q108 exit | `worldAISpotNode.spot → resource` | `stand_check_reflection.workspot`, `q108_04_alt_exit.workspot` and `q108_04_alt_just_a_bastard.workspot` | 3 |
| `527149272825405380`, q000 Misty | `worldStaticParticleNode.particleSystem` | `dust_medium.particle` | 2 |
| `5680805884665393720`, q000 deal break | `worldStaticParticleNode.particleSystem` | `steam_fans.particle` | 3 |

These missing dependencies belong to their own keys. Their presence cannot convert a placement origin into a failed request. The machine report keeps source coordinates, field offsets, import slots and paths under `absentDetails`.

A separate material join identifies 59 placements across 17 origin IDs that link to supplied mesh keys with an assigned missing parent on a stock copy. The mesh can have other looks or copies. The join does not prove a particular material was selected. Likewise, a supplied proxy, another owner's embedded mesh or a similarly named base sector cannot establish substitution for a missing mesh or EP1 sector resource.

## What can be supplied in particular contexts

**Drone jump.** The authored `drone_jump_down.smartobject` stores `drone_base.anims` in `bodyTypes[0].animsets[0]`. The compiled Wyvern body has both `walk_down_startup` and `walk_down_recover` on all 133 inspected jump nodes. The separate supplied `av_militech_wyvern.anims` agrees on both gates and the rig. The `compiled` flag covers only this jump route. The original key is still absent in stock. See [the world evidence](CLOSE_WORLD.md).

**Gameplay editions.** `Character.NightlifeMaleBig` and `Character.ServiceSpecialistMale` use supplied templates in the base cache. In EP1 each identical `entityTemplatePath` flat holds a different, absent key. Both sides were verified at the actual value bytes. `conditional` means selection of a different gameplay cache changes that exact field. No retry on failure has been established. The 13 missing Chimera template keys sit outside the main boss list. All 17 selected weakspot records and their supplied template keys were checked against the fresh EP1 bytes. This exclusion applies only to that list.

The replay also checks every field and array entry for the 175 gameplay keys. All 264 base occurrences recur at the same flat and array ordinal in EP1, which has 289 occurrences. The two reads therefore give 553 checks, with overlap. A missing owner, an unrelated getter call or matching widget layout alone does not establish a request. The report retains per-edition selector steps and exact pooled value offsets.

**Materials.** The replay joins 477 `baseMaterial` fields to their owner flow and verifies 770 appearance assignments against the mesh, entry, look and part ordinal. Of 127 parent IDs with assignments, two have an explicit matching component look and eight more have a component route affecting every stored look on a mesh with no explicit disable. One other parent is used in a placed fire effect. Visibility, mask selection, material load handling and rendered results remain unknown. See [the material study](TRACE_MATERIALS.md).

## Reproduce

Run from EDGEdb with the current stock251 publication, matching read-only indexes, planning reports, world evidence artifacts and the two registered stock files under `D:\Games\Comparison251\r6\cache`. The first command checks the exact saved result. The second regenerates the JSON.

```powershell
python.exe -B tools/classify_physical.py --check
python.exe -B tools/classify_physical.py
```

The tool rejects a changed publication, input cache hash, field offset, resource key, selector path, mesh assignment or cohort count. The top-level `byID` object uses unsigned decimal `depot:` names. Counts of occurrences are scoped to their respective data sources.
