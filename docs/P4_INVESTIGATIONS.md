# EDGEdb · Phase 4 investigations

Open the reader (`artifacts/Gameplay.html#view=investigate`) · Combined evidence (`planning/phase4.json`) · [Rebuild instructions](PHASE4.md)

Use the build and cache selectors independently. Gameplay data comes from the four pinned stock TweakDB files. The two editions of the same build share its compiled script file. The base and expansion-inclusive inventories overlap.

## Completed offline review

[Exit evidence and operations](P4_EXIT.md) · [Record names](P4_RESOLUTION.md) · [Predicates](P4_PREDICATES.md) · [Receiver cases](P4_RECEIVERS.md) · [Physical providers](P4_PROVIDERS.md)

The final coverage is 124 unsupported conditions per expansion cache and 131 per base cache. In each build 1,234 competing virtual calls narrow in at least one context. The following totals reflect the earlier passes.

## Build comparison

[Compare records and archives](P4_VERSIONS.md) · [Trace compiled functions](P4_EXECUTION.md) · [Review changed instructions](P4_SCRIPT_DIFF.md) · [Test AI decisions](P4_DECISIONS.md) · [Check fallback evidence](P4_FALLBACKS.md)

The expansion-inclusive 2.51 cache had 207 remaining unsupported conditions at this checkpoint. That caller review narrowed 1,180 of 3,394 virtual sites in at least one context. The earlier totals below retain their checkpoint scope.

## Player states, callers and resource use

Open Player states (`artifacts/Gameplay.html#view=investigate&area=5`) to follow sprint to slide and inspect incoming and outgoing transitions. The [field guide](P4_OWNERSHIP.md) covers all 33 listed machines, parameter use, class comparisons and checks for fields that occur in both editions. The field roles (`artifacts/Gameplay.html#view=investigate&area=8`) include a [comparison of the purchase and restore paths for a Cool perk](P4_PERK.md).

In Spatial & AI (`artifacts/Gameplay.html#view=investigate&area=6`) try the 10 metre test. The three positions come from the same compiled cover resource in both catalogs. They give two distances, 9.687 and 22.441 metres, and opposite test results. Removing the observations gives an unknown result. The positions are real. The chosen actor roles are illustrative. [The guide](P4_CONDITIONS.md) explains what a navigation or line-of-sight check still needs. Spatial JSON (`planning/p4-spatial.json`) retains every remaining condition ID and reason.

| Cache | Previously without rules | Added in this pass | Still unsupported |
|---|---:|---:|---:|
| 2.5 base | 2,064 | 1,219 | 845 |
| 2.5 with Phantom Liberty | 2,070 | 1,247 | 823 |
| 2.51 base | 2,065 | 1,219 | 846 |
| 2.51 with Phantom Liberty | 2,071 | 1,247 | 824 |

Call context (`artifacts/Gameplay.html#view=investigate&area=7`) retains every ambiguous call from the previous pass. In each build, 900 of 3,394 sites narrow for one or more caller or receiver contexts. 788 have a single target in at least one case. At the same GetDevicePS instruction the turret and camera examples reach different declarations. The [script guide](P4_CONTEXT.md) also follows the scanner UI field to a writer, listener and removal site.

Resource use (`artifacts/Gameplay.html#view=investigate&area=9`) traces all 160 base and 175 expansion-inclusive missing IDs in each build. Eight per cache have upstream selection paths. These include 3,286 distinct characters in each expansion-inclusive cache. [The consumer guide](P4_CONSUMERS.md) distinguishes selection, general association, direct owners, loose fields and archive evidence. None of these missing IDs matches a material-parent, world exception or original pilot gap by exact depot ID.

The six additional query groups share the local API. A resource detail accepts an optional role in the `kind` argument. A script context uses the compiled function ID for the selected catalog.

```powershell
python.exe -m edgedb gameplay stock251 machines
python.exe -m edgedb gameplay stock251 state --key playerStateMachineLocomotion.sprint
python.exe -m edgedb gameplay stock251 ownership --kind "literal getter"
python.exe -m edgedb gameplay stock251 context --key 44119
python.exe -m edgedb gameplay stock251 consumers --q ricochet
python.exe -m edgedb gameplay stock251 consumer --key depot:6978246230271148369 --kind selection
```

## Seven systems, 28 example traces

[Seven gameplay families](P4_DOMAINS.md) · Stored paths (`planning/p4-domains.json`)

Launch **Open EDGEcore.cmd** and choose **Gameplay & scripts**. In **Investigations** choose **Vehicles** to follow Panam's Panzer through a weapon, projectile and explosion. **Cyberware** and **Abilities** each have a condition with three supplied scenarios. Follow **Full record trace** to page through the selected links for one record. Every row identifies the owner, field, member index where applicable, and source offsets.

Each expansion cache contains 11,195 starting records in these seven families. 9,122 reach a condition or required perk and 3,036 reach a status field. The 587,991 links counted across these traversals come from 168,406 distinct field or array positions. Shared references can contribute to many different starting records. A condition that checks a buff and an action that applies it have different roles. A trace describes a stored possibility. It does not predict that an NPC will take that action.

## Condition rules before the spatial pass

Try the additional conditions (`artifacts/Gameplay.html#view=investigate&area=1`) · [Rule guide](P4_CONDITIONS.md) · Rule evidence (`planning/p4-rules.json`)

| Stock cache | Initial unsupported nodes | Newly modelled | Remaining |
|---|---:|---:|---:|
| 2.5 base | 5,610 | 3,546 | 2,064 |
| 2.5 with Phantom Liberty | 5,710 | 3,640 | 2,070 |
| 2.51 base | 5,644 | 3,579 | 2,065 |
| 2.51 with Phantom Liberty | 5,744 | 3,673 | 2,071 |

All 22,708 original unsupported nodes were replayed without observations. All returned unknown. Fourteen additional examples per cache exercise matching, different and missing observations. Nine proposed suffix matches in each condition index conflicted with the full-name table and were removed from evaluation. The initial candidates remain available in the original gameplay scan. At that point in 2.51 EP1 the largest remaining groups needed spatial or cover information (624) and AI target or selection state (591).

## Script calls, callbacks and events

Inspect the six controls (`artifacts/Gameplay.html#view=investigate&area=2`) · [Dispatch guide](P4_DISPATCH.md) · Dispatch JSON (`planning/p4-dispatch.json`)

Receiver evidence narrows 293 previously ambiguous virtual sites per build. Of these, 154 now have one remaining type-compatible target and 139 still have alternatives. The original graph preserves every initial candidate. The second graph retains 3,394 ambiguous sites per build. In the engineering skill check, the return type of the preceding scoped call reduces thirteen potential implementations of `Evaluate` to one. For `GetCount` both known implementations still fit. The inventory quantity picker has separate local and nonlocal callback names. Both branches survive.

The compiled script file contains potential registrations, events, virtual receivers and constructed names. Neither a compatible listener nor a matching record identifier establishes that an event is delivered. Engine-native calls remain explicit boundaries.

## Field names and competing interpretations

Field explorer (`artifacts/Gameplay.html#view=investigate&area=3`) · Field evidence (`planning/p4-fields.json`) · Local audit (`.local/structures/p4-fields.sqlite`)

The earlier record reader read only the first table in the pinned WolvenKit TweakDB string resource. The additional reader verifies its header and exact end position, and reads all three tables. They contain 216,464 record names, 3,465,907 flat names and 490 query names. The library digest, decoded payload digest and positions are retained. The name source is an editor dictionary shared by the catalogs. It can supply a spelling for an ID that has no corresponding definition in an installation.

Each of the 12,883,596 raw directory entries was checked against its original key and pool index. The comparison retains all discrepancies. A name must reproduce the complete TweakDB identifier including length. The full name can still collide with a different spelling. A shared prefix alone never creates a record.

| Stock cache | Previously unassigned | Dictionary spelling | Existing record prefix | Prefix without a record | No dictionary spelling |
|---|---:|---:|---:|---:|---:|
| 2.5 base | 135,543 | 135,530 | 4,367 | 131,163 | 13 |
| 2.5 with Phantom Liberty | 81,607 | 81,594 | 4,789 | 76,805 | 13 |
| 2.51 base | 135,544 | 135,530 | 4,367 | 131,163 | 14 |
| 2.51 with Phantom Liberty | 81,608 | 81,594 | 4,789 | 76,805 | 14 |

In 2.51 EP1, 176,096 earlier candidate fields agree with the glossary, 48 have conflicting spellings and 404 lack a glossary entry. Of the 218 separate sparse proposals, 216 agree and two differ. The schema and glossary also disagree at 2,043 field positions. Reproducing an ID does not decide ownership in those cases. The browser exposes the proposed field and alternate spelling side by side. It preserves the original schema as a separate source.

For the last 13 or 14 IDs, the reader checks combinations of observed names and suffixes and recomputes the complete identifier for each result. Every ID has a proposed spelling. Four IDs per cache have alternatives. A plausible label such as `RTDB.NewPerkLevelData.onBuyDataPackage` is recorded only as a proposal. It stays outside the five dictionary-supported fields on that prefix.

## Missing links

Filter the investigation (`artifacts/Gameplay.html#view=investigate&area=4`) · All occurrences and byte positions (`planning/p4-gaps.json`)

| Per stock build | Base | Expansion-inclusive |
|---|---:|---:|
| Links without a record row | 715 | 57 |
| Distinct destination IDs | 458 | 24 |
| IDs with matching related fields | 458 | 24 |
| Fields under those names | 39,534 | 1,276 |
| IDs with a definition in the other edition | 434 | 0 |
| Resource links without a provider | 264 | 289 |
| Distinct missing resource IDs | 160 | 175 |
| Previously known resource paths | 3 | 3 |
| Additional candidate paths | 26 | 28 |

The base gameplay cache has 658 links to 434 IDs with an expansion-cache definition. Follow the edition link on these missing records to compare. Each of the 24 remaining IDs has fields in both editions. They stay available through **Fields by record prefix** even when the record list cannot supply a definition. For example, `NewPerks.Tech_Central_Perk_3_3.levels[0]` references `RTDB.NewPerkLevelData`. Its five dictionary-supported fields cover UI data, points cost, a data package and two localization keys. The record row is still absent.

For resources the reader uses the flat name and directories and extensions observed for sibling fields. Each proposed path has to reproduce the entire 64-bit depot ID. The Chimera front weakspot for variant 01 is one example. Its siblings give a plausible filename and the resulting ID matches, yet neither installation provides it. All 175 distinct expansion-cache IDs were checked against both archive catalogs. The inventory retains the original IDs and source occurrences. No replacements were made.

## Additional machine queries

The five additional `gameplay` groups share the CLI and local HTTP contract. A flat lookup includes glossary provenance and script uses. A missing record or resource with a known case includes `gapEvidence`. Conflicts stay visible in `nameEvidence`. Use `--limit` and `--offset` to request more results.

```powershell
python.exe -m edgedb gameplay stock251 domains --kind Vehicles --q Panam
python.exe -m edgedb gameplay stock251 domain --key Items.Preset_Nue_Jackie
python.exe -m edgedb gameplay stock251 dispatch --key 60989
python.exe -m edgedb gameplay stock251 fields --kind "candidate conflict"
python.exe -m edgedb gameplay stock251 prefix --key RTDB.NewPerkLevelData
python.exe -m edgedb gameplay stock251 resource --key depot:10110352735960677340
```

The equivalent service query for the field group is `GET /api/gameplay?catalog=stock251&edition=ep1&group=prefix&key=91068214685`. A field search defaults to the original unassigned population. Choose a state such as `schema conflict` or `candidate agreement` to inspect another evidence class. The field sidecar stores every exceptional row. Confirmed schema agreements are implicit for other validated entries in the primary directory. Decimal strings preserve identifiers at the JSON boundary.
