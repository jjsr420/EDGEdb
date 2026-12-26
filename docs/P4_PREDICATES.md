# EDGEdb · Remaining conditions and timer evidence

The predicate report (`planning/p4-predicates.json`) accounts for every ID left open in the [decision study](P4_DECISIONS.md). The editions overlap. Read each row independently.

| Cache | Reviewed | Additional scenario rules | Still open | Open with an indexed TweakDB caller | Open without one |
|---|---:|---:|---:|---:|---:|
| 2.5 base | 213 | 82 | 131 | 18 | 113 |
| 2.5 EP1 | 206 | 82 | 124 | 19 | 105 |
| 2.51 base | 214 | 83 | 131 | 18 | 113 |
| 2.51 EP1 | 207 | 83 | 124 | 19 | 105 |

The check replays every newly reviewed record with no observations. All return **unknown**. Sixteen examples per edition provide passing, failing and missing-input scenarios. The 87 policy-dependent cooldown checks per edition appear in a separate inventory. Their native comparison remains unresolved.

## Follow a record

```python
import json
from pathlib import Path
from edgedb.p4_conditions import evaluate, search

edition = json.loads(Path("planning/p4-predicates.json").read_text("utf8"))["catalogs"]["stock251"]["editions"]["ep1"]
for x in edition["residualLedger"]:
    if x["inbound"]:
        print(x["name"] or x["id"], x["required"], x["callers"])
print(search("stock251", "ep1", "boundary")["total"])

streak = {"hit": {"history": [
    {"attackTime": 5, "targetId": "A"},
    {"attackTime": 5.5, "targetId": "A"}
]}}
print(evaluate("stock251", "ep1", "Items.RookWeaponModAbility_inline3", streak))
```

The Rook check accepts the second hit on A at exactly half a second. A longer interval resets the streak. A different target starts a new streak when the record requests one target. A miss clears the history. The compiled test takes the count modulo the required number, so a fourth qualifying hit can also succeed. Supply the complete relevant history through the current hit. The evaluator retains no actor state between requests.

Each residual ledger entry includes its decimal ID, name when available, handler, record byte offset, field data, indexed caller IDs and fields, reason and evidence required. The list puts linked records first. The callers are the inbound rows in the selected edition's TweakDB reference index. Script lookups, dynamic IDs and engine calls can still use a record with no indexed caller. A record with an empty parameter has no fabricated default here.

## What the checks establish

- **Damage and misses.** Supply health percentage, maximum health, computed health damage and duplicate-target history. A target with 400 maximum health at 25 percent needs 100 damage. A tracked breach uses a separate native calculation. The miss handler rebuilds a hit event only when the position is nonzero. The Micro Generator example then checks the attack type, weapon type and weapon slot.
- **Charge and equipment.** The stock overcharge expression is 49 + 25 × CanFullyChargeWeapon + 25 × CanOverchargeWeapon. The evaluator resolves the exact constant and additive combined modifiers in the selected cache. Only additive terms with a verified player stat and multiplication are supported in this pass. Native modifier evaluation has no script body. The perfect discharge example uses the instantaneous IsFulfilled interval from the weapon threshold and player window. It does not replay the persistent listener's charge latch. Supply complete equipment areas as ordered slots, including nulls for empty slots.
- **Squad selection.** Supply candidates in iteration order, including their own positions and resolved target positions. The score is the absolute difference between distance and ring radius. The script treats a zero score as an initialization sentinel. With equal nonzero scores, closest keeps the earlier candidate and furthest takes the later one. The target-spotted filter requires that candidate's hostile threat list. These are individual gates in a larger selection process.
- **Movement.** The record named DistanceToDestinationFriendlyTargetAbove20m actually compares a difference of two movement-policy distances against a stored lower bound of 10. The circling check measures displacement from the current position at each sampled instant. Supply interpolated samples and an observed leave-vehicle delay. The line-of-sight check uses strict horizontal and vertical bounds. Existing stock throw checks accept an equipped weapon before considering the separate trajectory, start direction and cover exposure checks.
- **UI and native fields.** A recovered field requires an exact glossary path, a reproduced TweakDB flat ID and a matching stored entry in this edition. Eleven fields per cache passed. The loot visualizer checks a stored tier below three. Tier, vision mode and nearby effect counts are direct field comparisons. Supply the full eligible entity set for the specified radius. Native collection and visibility are outside these rules. The wardrobe and inventory UI examples require the corresponding compiled controller override.
- **Limits.** Some records lack a state, slot, hit operand or comparison. Others delegate to native navigation, UI or breach logic. Multiple-stimulus conditions use a mismatch loop whose native type mapping is unresolved. The similarly named NPCIsAggressive and NPCIsAggressivePrereq handlers have no established binding. These cases stay open with their exact evidence requirements.

## Timer definitions and comparison

The study enumerates 489 AI action cooldown definitions under 193 names in each base cache. Each EP1 cache contains 516 definitions under 207 names. Multiple records can refer to the same owner timer with different durations and activation gates.

`AIActionHelper.StartCooldown` checks the owner context and timer name. For a valid owner and script context, the modeled branches are as follows.

| Stored definition | Registration branch |
|---|---|
| Negative duration or invalid name | Reject the start request |
| Zero duration | Request timer removal |
| Positive duration, no activation list | Request registration |
| Positive duration, activation list | Request registration if any activation check passes |

`evaluate(..., "Condition.ReloadCooldown")` exposes this branch separately as `registration`. The branch describes what the script would request if called. A timer may already exist through a different same-name record. A registration request cannot prove its current state. `timerEvidence.byName` retains all matching definitions, and `timerEvidence.checks` lists each of the 87 conditions with its selector ID, timer ID and required evidence.

Both script catalogs have a native declaration for `AIScriptUtils.CheckCooldownConditions`, zero bytecode body and no matching indexed call site. There is a separate voice-over routine that explicitly tests inactivity. That routine cannot establish the generic selector's polarity. The public API preserves the prior explicit-policy scenario for compatibility. Without the policy, the selector remains unknown even if expiry data is supplied. No new policy was inferred.

## Reproduction

Run from EDGEdb with the existing offline indexes, local dictionary and pinned stock caches available.

```powershell
python.exe tools/p4_predicates.py
python.exe tools/p4_predicates.py --check
python.exe tools/p4_decisions.py --check
python.exe -m unittest tests.test_p4_conditions_predicates -q
```

The builder stages and replaces only `.local/structures/p4-predicates.sqlite` and its report. The check validates snapshot, generation, cache and script hashes, exact prior IDs, timer definitions, field evidence, no-input replays, example outcomes and public search totals. Use `search(..., predicates=False)` to inspect the historical decision checkpoint. No game, save state or deployed mod is needed.
