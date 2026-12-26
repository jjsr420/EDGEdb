# EDGEdb · Player states and field ownership

Follow a player state (`artifacts/Gameplay.html#view=investigate&area=5`) · Compare field evidence (`artifacts/Gameplay.html#view=investigate&area=8`) · State graphs and audit totals (`planning/p4-ownership.json`) · Full field index (`.local/structures/p4-ownership.sqlite`)

## Sprint to slide

Start at **Locomotion** and **sprint**. Select **slide** on the outgoing side to follow the stored transition. The state list contains **sprint**, whose 44 fields include 15 transition tokens. They name 21 distinct possible destinations after resolving aliases within the same machine. Select **Transition order** to compare the actual array positions. The browser leaves a condition token like `=` intact. Neither the order nor a token proves which branch runs.

`SprintDecisions.EnterCondition` requests five matching parameters. The stock 2.51 script reads `minStickInputThreshold` through `GetStaticFloatParameterDefault` at byte 19,144,446. The gameplay value is approximately 0.8. The value of `enterAngleThreshold` is 55. The connection to the sprint class follows a naming convention. Other states such as `slide` name their classes explicitly. The reader distinguishes these cases and records the base-class depth of each parameter reader.

## Entire listed player graph

Each cache contains the following counts. The root is the exact `playerStateMachine.stateMachineListDefinitions` array. More definition-like groups exist outside that array. They remain searchable as ordinary flats.

| Evidence per cache | Count |
|---|---:|
| Listed machine definitions | 33 |
| State entries across the lists | 394 |
| Entries with no matched field group | 12 |
| Distinct matched package and state groups | 348 |
| Fields under those groups | 7,657 |
| Transition entries | 1,553 |
| Exact destination names | 1,263 |
| Destination aliases only | 287 |
| Tokens outside the machine list | 3 |
| Distinct fields matching a typed parameter reader | 2,237 |
| Of these, matched through an explicitly named class | 482 |

A machine has its own package, state list, initial state and optional pre- or post-physics list membership. Machines can share a package. A target resolves against names and aliases in the selected list only. Aliases may lead to multiple states. If both an exact name and an alias match, both are retained. A condition array is paired by index only when lengths agree. Missing state data, unaligned conditions and unlisted tokens stay explicit.

All three unlisted tokens are `reload` in HeavyWeapon (`artifacts/Gameplay.html#view=investigate&area=5&machine=playerStateMachineDefinitions.HeavyWeapon&state=safe`). They occur under `safe`, `quickMelee` and `noAmmo`. The shared `playerStateMachineWeapon.reload` fields exist. Other machines list `reload`. HeavyWeapon leaves it out. All four caches agree. Another gap is `playerStateMachineLocomotion.kerenzikovSlide`, which appears on the state list without a matched field group. This supplies no evidence that an absent dodge effect can load.

The stock bundles each contain 535 direct static parameter calls on StateFunctor. 531 have a literal, self-scoped first parameter. Of those, 499 sites match at least one listed state through field name, type and class hierarchy. The candidate class is a stored `scriptedDecisionsClassName` or `scriptedEventsClassName` when present. Otherwise the reader tests the capitalized state name plus `Decisions` or `Events` against actual compiled classes. An explicit empty name blocks that fallback. A method on a base class may be overridden or never reached. The index records a possible read, including its operand byte and function ID. It does not assert runtime state, actual inheritance of gameplay values, or entry into any method.

## What the flat fields tell us

| Per cache | 2.5 base | 2.5 with expansion | 2.51 base | 2.51 with expansion |
|---|---:|---:|---:|---:|
| Originally unassigned fields inspected | 135,543 | 81,607 | 135,544 | 81,608 |
| Same key present in other edition | 135,543 | 81,010 | 135,544 | 81,011 |
| Same stored type and value there | 135,027 | 80,647 | 135,028 | 80,648 |
| Same field under a matching record there | 54,532 | 0 | 54,532 | 0 |
| RTDB class fields matching an observed property and type | 6,785 | 6,799 | 6,785 | 6,799 |
| At least one equal value on that class | 5,105 | 5,121 | 5,104 | 5,120 |
| Equal for every observed occurrence on that class | 2,506 | 2,495 | 2,506 | 2,495 |
| Unlabelled IDs with a single class-supported suggestion | 13 of 13 | 13 of 13 | 13 of 14 | 13 of 14 |

The evidence categories above overlap. Each cache also has 303 exact literal getter calls to 261 distinct previously unassigned keys. Each call uses the complete spelling in its first TweakDBID argument to a direct typed TweakDBInterface getter and matches the stored type. A direct literal use elsewhere in a script is a weaker signal. Four of the 261 keys also belong to listed states. The combined total of distinct keys with a typed getter or a potential state parameter reader is 2,496.

The **Field roles** view gives each field one primary category, with direct getter evidence first. Related classes and edition matches stay on the same row. A matching typed field set requires at least five fields and 90% overlap in both directions against an actual record shape in the same cache. The index uses schema fields plus provisional fields with agreeing glossary spellings. It ranks qualified shapes by twice the shared fields divided by the combined sizes. Equal class scores remain alternatives. An exact `RTDB.` class name permits a separate property-by-property comparison. Matching values may be shared defaults, copies or explicit assignments. Only effective values survive in this cache. No category establishes an authored parent, an unused field or a new definition.

The [perk comparison](P4_PERK.md) tests the remaining 2.51 suggestion separately. `onBuyDataPackage` occurs only as a provisional suffix on the current class, so it misses the independent glossary requirement for this audit. The 2.51 bundle does have the getter. Both the matching loose key and all 236 proposed member keys first appear in 2.51. The related Tech level still lacks its own definition.

## Queries and reproduction

Use **Open EDGEcore.cmd** for source links. The full player graph and examples are also embedded in the offline reader. `state` accepts a package and state prefix, returning all listed machines sharing that group, or a definition and state name to narrow the search to one list. `ownership` accepts an optional `kind` matching the primary category. `flat` now includes `ownership` for an originally unassigned field. All IDs crossing the JSON boundary are decimal strings for TweakDB or depot keys. Script symbol IDs and positions are integers.

```powershell
python.exe -m edgedb gameplay stock251 machines
python.exe -m edgedb gameplay stock251 state --key playerStateMachineLocomotion.sprint
python.exe -m edgedb gameplay stock251 state --key playerStateMachineDefinitions.HeavyWeapon.safe
python.exe -m edgedb gameplay stock251 ownership --kind "literal getter"
python.exe -m edgedb gameplay stock251 ownership --q RTDB.NewPerkLevelData
python.exe tools/p4_ownership.py
python.exe tools/p4_ownership.py --check
```

See [the full rebuild order](PHASE4.md). The local evidence table uses `(s,k)` for the stock cache and flat key. Join to `source` by `s` for both edition and script identity. Always preserve the selected stock build when following a compiled method.
