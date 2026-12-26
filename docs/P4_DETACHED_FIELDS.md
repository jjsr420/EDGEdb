# EDGEdb · Detached record-prefix loose flats

[Pilot](P4_FLATS.md) · [Live routes](P4_FLAT_LIVE.md) · Study report (`planning/p4-detached-fields.json`)

The [flat-field pilot](P4_FLATS.md) found 4,789 loose flats whose dictionary spelling
carries the exact prefix of a named record in the same cache. This study asks what they
are. Stored data only; no runtime claims.

## Verdict

The group is **template-structured, not noise**: 34 field-sets are shared by ≥5 owners
each, covering 2,310 of the 2,532 owners and 4,340 of the 4,789 flats. The families are
led by:

| Family fields | Owners | Owner kinds |
|---|---:|---|
| `revealOrder` | 706 | FocusClue 422, device_scanning_data 177, device_role_action_desctiption 55 (game-data spelling), device_gameplay_role 42, ScannableData 10 |
| `saveStatPools` | 297 | WeaponItem 149, Character 76, Weakspot 72 |
| `minimumReloadTime`, `weaponSwapOnAttackDelay` | 284 | WeaponItem |
| `statusEffectParamsPackageName` | 200 | Character 198, SubCharacter 2 |
| `unlockedBy` | 88 | AttachmentSlot (all of them) |
| `minimumReloadTime`, `projectileSmartTargetingAngle`, `projectileSmartTargetingDistance`, `weaponSwapOnAttackDelay` | 83 | WeaponItem |
| 35-field projectile round set (`chargeAction*`, `collisionAction*`, `canTarget*`…) | 35 | WeaponItem |

Every owner is a **named record that exists** in the same cache; the detached fields are
slots its shipped field list does not carry.

## Unknown to the shipped schemas

Of the 111 family field names, **exactly one** (`deltaX` on GyroEntry) has shipped-schema
support on its owner's kind. The other 110 have no same-kind evidence in any of the four
caches; 24 evidence rows exist under *other* kinds (`price`, `lifetime`,
`gravitySimulation`…) — short-name coincidences, not these fields. The flats are detached
from the shipped class schema in **both** builds.

## Frozen across builds

All 4,789 keys, their owners and their spellings are identical in stock 2.5 and 2.51
(both editions). This is a longstanding schema-generation artifact, not a 2.51
regression. The values are tuning-shaped: Float 2,649, Int32 861, Bool 740, String 345
across 12 of the 22 flat types.

## The live subset

89 detached keys are read inside compiled-script getter calls (102 occurrences, led by
`GetFloat` 74) in 52 classes, led by `BaseScriptableAction.GetCost` (7),
`ConsumeAction.ProcessPermanentFood` (6), `AccessPointControllerPS.GetQuickhackReward`
(5) and `ProjectileLaunchHelper.SpawnProjectile` (5). These behave like **deliberate
flat bags queried by computed name**: scripts ask for a record's field by hash without
any record wiring, which is why the flats can sit loose in the pools.

## Residual

222 owners carry 449 detached fields outside the ≥5-owner families — small sets and
true singletons awaiting the same treatment if this queue is ever pressed further.

## Queue consequence

The record-prefix group is now explained as two coherent classes:

1. **Detached schema-generation strata** — family-shared field sets unknown to both
   shipped schemas, carried by no record, frozen across builds. Explained as a class;
   no per-field work is implied.
2. **Deliberate script flat bags** — the 89 live-by-hash keys, already traced to call
   sites in the [live-route study](P4_FLAT_LIVE.md).

Together with the pilot's no-record remainder (76,805, no stored route to execution)
and the 14 unlabelled values, the loose-flat queue is fully sized. Whether the detached
strata were ever read at run time remains unverified; the flat remains available in
every case.

## Method and verification

`tools/p4_detached_fields.py` groups the field audit (`.local/structures/p4-fields.sqlite`)
record-prefix rows by owner and field-set, checks every family field name against the
shipped class column tables (the candidate-evidence index in
p4-records.sqlite (`.local/structures/p4-records.sqlite`)) in all four caches, pins
build identity from the 2.5 cache, and reuses the script call index (`.local/structures/p4-scripts.sqlite`)
for the live subset. The report pins the audit generation and audit sha.
[tests/test_p4_detached_fields.py](../tests/test_p4_detached_fields.py) pins every
number above.
