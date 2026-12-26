# EDGEdb · Gameplay conditions

Spatial checks and remaining IDs (`planning/p4-spatial.json`) · Earlier rule audit (`planning/p4-rules.json`) · Condition inventory (`planning/p4-conditions.json`) · Local SQLite index (`.local/structures/p4-conditions.sqlite`) · [Evaluator](../edgedb/p4_conditions.py)

The evaluator reads explicit observations supplied by a person or an EDGEkit tool. It never inspects a save, launches the game or infers the player's state. A result describes a stored predicate under that scenario. It cannot establish that a script ran or an effect appeared.

## Current coverage after the spatial pass

An additional read-only index (`.local/structures/p4-spatial.sqlite`) supplies new rules to search and evaluation. The two earlier summaries retain their own checkpoints. Use the spatial audit for current totals. Both builds have 1,219 additional rules in the base file and 1,247 in the expansion file. A condition appearing in more than one cache counts once per file.

| Stock | Previously without rules | Geometry and rings | Navigation and movement | Cover | Targets | Other | Still without rules |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2.5 base | 2,064 | 457 | 160 | 64 | 217 | 321 | 845 |
| 2.5 EP1 | 2,070 | 458 | 161 | 64 | 217 | 347 | 823 |
| 2.51 base | 2,065 | 457 | 160 | 64 | 217 | 321 | 846 |
| 2.51 EP1 | 2,071 | 458 | 161 | 64 | 217 | 347 | 824 |

The expansion pass includes every one of the 433 AISpatialCond and 25 AIOptimalDistanceCond records. Every AICalculatePathCond, AIIsOnNavmeshCond, AITargetCond and cover condition has a scenario rule. A rule can still return unknown. Examples include missing future positions, missing observations of navigation results, and absent actor state. Four movement records per file require a policy, an offset destination or an unspecified template. The audit lists every outstanding ID grouped by reason.

### Replaying stored world positions

Three stored origins from the [Phase 3 world example](WORLD.md) provide a reproducible comparison. In the same smart resource, chunks 3 and 4 are 9.687 metres apart. Chunks 3 and 5 are 22.441 metres apart. The first pair passes the 10 metre limit. The second falls inside the stored Far ring of 20 ± 6 metres. Assigning an actor to each origin is a test premise. These measurements do not establish who occupies a cover position, when it streams, whether a wall intervenes or whether a route exists.

```python
import json
from edgedb.p4_conditions import evaluate

with open("planning/p4-spatial.json", encoding="utf8") as f:
    report = json.load(f)["catalogs"]["stock251"]
owner, near, far = [row["position"] for row in report["world"]["origins"]]
for other in (near, far):
    scenario = {"positions": {"Owner": owner, "CombatTarget": other}}
    for name in ("Condition.TargetBelow10m", "Condition.OptimalDistanceFarRing"):
        result = evaluate("stock251", "ep1", name, scenario)
        print(name, result["result"], result["observations"])
```

The source record, ordinal, smart resource fingerprint, sector links and chunk offsets accompany both examples. The world reference is intentionally a single comparison control. Condition coverage comes from scanning all four gameplay caches. No universal mapping between cover positions and AI condition records is implied.

### Spatial inputs

Each supplied observation describes the current check and its named subject. Use the scenario, alternative and absent controls in the audit as editable examples.

| Input | Interpretation |
|---|---|
| `positions` | Role names map to three coordinates. Distance uses full 3D separation. Height uses absolute Z difference. Nonpositive limits are disabled for spatial comparisons. For checks with prediction, supply `prediction.seconds` and `prediction.positions` at that exact horizon. |
| `signedAngle`, `uprightForward` | Supply the signed angle measured around the correct pivot axis for directional constraints. For an unsigned cone an explicit horizontal forward vector in an upright frame permits a geometric check. A 90 degree cone accepts up to 45 degrees on either side. An optional third target needs a position or an explicit null. |
| `distanceMultiplier`, `activeRing` | A nonuniform spatial hint requires an observed positive multiplier. A missing explicit ring list requires the current ring name, such as AIRingType.Far. Ring data, record IDs and byte offsets are stored in the local ring table. |
| `navigation` | Key observations by the full condition name or its numeric ID for unnamed records. A path result can also require a dynamic clearance test and a wall probe. A positive-radius navmesh check needs center, behind, right and left observations. The response preserves the exact query parameters. |
| `movement`, `restrictedArea` | Supply evaluated movement policy fields, distances or an assigned area and containment by target. Static world positions cannot determine pathfinding success or current movement policy. |
| `covers`, `selectedCovers` | Supply the relevant current, selected or desired cover. A non-owner check uses that actor's covers. Selected candidates have a positive cover ID and, where needed, a squad ring and a line-of-sight observation. A point index in the world atlas cannot substitute for a live cover ID. |
| `actors` | Target checks use present, isAlive, isActive, visibility, detectionPercent and tracking inputs as applicable. The stored detection fraction is converted to percent. Hit checks use the simulation time and timestamp of the required hit. Named stat pools take explicit percentages. |
| Other inputs | Squad tickets, eligible commands, ammunition, vehicle state, weak spots and counter checks require supplied observations. Fixed temporal rules compare the lapsed timer value at callback time. Randomized durations remain unsupported. |

The spatial audit includes 14 positive, negative and incomplete examples per file, 168 checks in total. All 8,270 formerly unsupported records replayed as unknown with empty observations. The audit captures compiled method identities, call offsets and source fingerprints. Explicit comparisons approximate stored script behavior. Native trace, cover, navigation, scheduling and perception calls require supplied evidence.

## Coverage at the earlier rule checkpoint

The selection checks every record type against the pinned RED4 schema in the four independent TweakDB files. The scope includes IPrereq and descendants, hit conditions, AI action and ticket conditions, object-action prerequisites, UI conditions and prerequisite checks. One record can be referenced many times. The counts retain each file independently.

| Stock | Records tested for inclusion | Condition records | Links to conditions | Fields | Script suffix matches | No evaluation rule |
|---|---:|---:|---:|---:|---:|---:|
| 2.5 base | 196,423 | 17,036 | 19,582 | 232,069 | 6,986 | 2,064 |
| 2.5 EP1 | 213,586 | 18,154 | 20,826 | 248,619 | 7,867 | 2,070 |
| 2.51 base | 196,568 | 17,078 | 19,653 | 232,291 | 7,038 | 2,065 |
| 2.51 EP1 | 213,731 | 18,196 | 20,897 | 248,841 | 7,919 | 2,071 |

Each base cache contains 23 unresolved nonzero reference occurrences in this scope. The two EP1 files have none. No condition back edge appeared in the four graphs. A record with an evaluation rule can still return unknown. For example, a threshold derived from stat modifiers may need additional context.

## Reviewing every previously unsupported condition

The second pass examined every original record without a rule. It added 21 evaluation modes. Each counted result represents a condition record within one cache. The records repeat across versions and editions.

| Cache | Previously without rules | New scenario rules | Still without rules |
|---|---:|---:|---:|
| 2.5 base | 5,610 | 3,546 | 2,064 |
| 2.5 EP1 | 5,710 | 3,640 | 2,070 |
| 2.51 base | 5,644 | 3,579 | 2,065 |
| 2.51 EP1 | 5,744 | 3,673 | 2,071 |

The rule audit preserves every remaining ID by reason, counts by handler, matched function IDs and call offsets. All 22,708 original cases returned unknown without observations. A supported group can still have an unsupported child. In 2.51 EP1, the largest remaining groups involve spatial and navigation state (624), AI selection and target state (591), and time, randomness or history (254).

The new dictionary audit found nine conflicting suffix matches in each cache. For instance, a candidate `Vendors.wat_lch_gunsmith_01_inline55.value` actually shares a numeric key with `GyroData.jumpGyroPattern_8_inline17.deltaX` in the full flat dictionary. The builder now withholds such a candidate when its known full spelling disagrees with the proposed owner or property. The rejected table and the JSON preserve both names and the original offsets. None of the nine conflicts removed a graph link.

## Try a real condition

```python
from edgedb.p4_conditions import search, evaluate

print(search('stock251', 'ep1', 'ItemInSlotPrereq')['total'])
for item in ('Items.Preset_Nue_Jackie', 'Items.Preset_Liberty_Default', None):
    observation = {'equipment': {'AttachmentSlots.WeaponRight': item}}
    result = evaluate('stock251', 'ep1', 'Items.JackieNuePrereq', observation)
    print(result['result'], result['reason'])
print(evaluate('stock251', 'ep1', 'Items.JackieNuePrereq', {})['result'])
```

The weapon check expects the Nue_Jackie tag on the item in the right weapon slot. The first item supplies it. Liberty and an explicitly empty slot fail. Omitting the observation gives unknown. The result includes both the condition fields and the supplied item's relevant stored fields. The user's slot assignment is a premise. No runtime equip operation is implied.

A more complex example is Prereqs.KatanaHeldPrereq. Its OR operands check the right slot against ItemType.Wea_Katana and ItemType.Wea_Sword in stored order. Either matching type is sufficient. AND returns false when any operand is false. OR returns true when any operand is true. Other groups with missing operands return unknown. Inversion preserves unknown. Empty groups, unresolved handlers, cycles and explanation limits also yield unknown. The evaluator retains the other operands even when one decides the result.

## Scenario contract

Use an exact record name or decimal TweakDB ID. Supply one JSON object. Omitted keys leave the corresponding observation unknown. Lists are complete for their named context and an empty list explicitly says none are present. Use stored case for names.

| Input | Meaning |
|---|---|
| `equipment` | Map from attachment slot name to item name, ID or null. Item tags, type, category and evolution come from the selected cache. |
| `facts` | Map of exact quest fact names to supplied numeric values. Prereqs.WakakoReward tests sq_q001_add_reward greater than zero. |
| `stats` | Map of qualified stat names such as Owner.StreetCred or Player.Strength to numeric values. |
| `tags`, `visualTags` | Separate lists of gameplay or visual tags. |
| `statusEffects`, `statusTags` | Lists of exact effect names or tags for the current subject. The explicit Player target uses playerStatusEffects or playerStatusTags. |
| `difficulty` | Stored numeric difficulty scale. Condition.IsHardGameDifficulty checks at least 3. |
| `time` | Elapsed seconds supplied for a fixed delay check. Effectors.Phase1_inline0 expects at least 120. Repetition, activation and stat-derived timers need separate evidence. |
| `district`, `npcType`, `isPlayer`, `perks` | Exact record names, a boolean player flag and a map of perk names to numeric levels. |

The full summary includes eight positive examples, alternatives and missing-input controls per file. Call `search(cat, edition, q, limit, offset)` with a literal query over name, numeric ID, kind, handler or mode. Maximum page size is 200. Call `evaluate(cat, edition, key, scenario)` to obtain the result, explanation, ordered children, provenance, scenario and source fingerprints. Traversal is bounded at 40 levels and 512 expanded nodes per explanation.

## Additional scenarios

The rule audit contains 14 further examples in each file. Each has a true case, false case and missing-input control, for 168 additional evaluations. These examples include the record's stored fields, criterion and matching byte offsets.

| Input | Meaning |
|---|---|
| `actors.Owner`, `actors.CombatTarget` and other target names | Each actor object has its own statusEffects, statusTags, statusTypes, states, abilities, rarity and equipment. A missing or different actor leaves the check unknown. |
| `recipes`, `quickhacks` | Complete lists of known recipe names and quickhack names. The quickhack observation includes both the cyberdeck and software shards. Missing lists leave absence predicates unknown. |
| `firstTaggedQuality` | Map a tag to the quality of the first inventory item returned for that tag. The compiled handler compares the two converted qualities. The audit records all 11 ranks in order. |
| `equippedCyberdeckQuality` | Numeric Quality record value of an equipped cyberdeck. The compiled function compares it by equality despite the field name minimumQuality. Quality 6 passes LootTables.QuickhackTable_inline9 while 8 fails. |
| `pools.Subject.Health.percent` | Current percentage of the subject's health pool. Perks.IsPlayerInLowHealth checks at most 40. Only a single additive constant modifier is accepted. Other rules identify the precise object, pool and unit in criterion.path. |
| `states.TimeDilationPSM`, `npcRarity`, `previousAttack`, `previousAttackDirection`, `signals` | Current state-machine value, NPC rarity, previous attack name or numeric direction, and a complete signal list. A transition, timing window or unresolved target can require additional information. |
| `hit` | Event fields and predicate-specific values such as weaponTypes, attackType, flags, zones and Target.statusTypes. The predicate criterion stores the exact input path. Weapon types and zones are lists of matching checks, so an observed shotgun may also be ranged. |

To try the hit group for `Perks.IsWeaponMelee`, use the following scenario.

```json
{
  "hit": {
    "callbackType": "HitTriggered",
    "pipelineStage": "Process",
    "pipelineType": "Damage",
    "weaponTypes": ["Melee"],
    "isMiss": false,
    "selfInflictedPressureWave": false
  }
}
```

Changing weaponTypes to only Ranged makes the group false. Supplying only a melee weapon leaves the event context unknown. For a true once-per-shot operand the observation `hit.firstEligible` must map its condition ID to an explicit boolean. The evaluator keeps no shot history. Event checks describe a supplied hit. They cannot establish registration, delivery, timing or a live callback. Miss handling remains outside this model.

## Evidence boundaries and rebuild

The source database is the read-only selection-equipment index. The builder verifies the TweakDB bytes, schema and stock fingerprints. It reads each stock final.redscripts string pool independently. A script suffix match needs a literal dotted field token, a TweakDB ID recomputed from the record ID and that suffix, and a matching previously unassigned typed flat in the same cache. Ambiguous matches within this search are withheld. Each recovered field retains the script token offset, flat directory offset, pool offset and byte count. This candidate matching cannot establish direct access by a particular script. Schema-derived fields are identified separately. The original unassigned rows remain intact.

SQLite node, link and item tables are scoped by source key s. Links retain the field, flat ID, directory location, array index and target. Join link.dst to node.k within s when isCondition is 1. Other links may be followed in selection-equipment.sqlite. Use the per-file byKind, byHandler and byMode maps for coverage audits.

Rebuild the Phase 4 dictionary and script indexes first. The rule tool upgrades a retained initial index or audits the enriched index built by the condition tool.

```powershell
python.exe tools/p4_conditions.py
python.exe tools/p4_rules.py
python.exe tools/p4_spatial.py
python.exe tools/p4_conditions.py --check
python.exe tools/p4_rules.py --check
python.exe tools/p4_spatial.py --check
python.exe -m unittest tests.test_p4_conditions tests.test_p4_conditions_extra tests.test_p4_conditions_spatial
```

The original check verifies file fingerprints, SQLite integrity, cross-table counts, graph references, search totals and all 96 initial scenario results. The rule audit checks the prior boundary, every missing-input result, targeted controls and per-cache counts. Additional tests exercise all 14,438 newly modelled records. They vary observations for direct predicates, check mismatched callbacks and ordered hit operands, and compare empty slots to unknown items. These synthetic variations test evaluator behavior. They do not simulate an actual game session.
