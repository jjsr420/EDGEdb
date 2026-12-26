# EDGEdb · Seven gameplay families

Inspect the seven traces per cache (`planning/p4-domains.json`) · Open the local index (`.local/structures/p4-domains.sqlite`) · [Gameplay conditions](P4_CONDITIONS.md) · [Conditional item example](P4_CHAIN.md)

## What the scan measures

Every definition in each of the four pinned TweakDB caches was tested for membership. The seven groups comprise all `WeaponItem` records, `Item` records with the exact `itemType` reference to `ItemType.Cyberware`, both `Perk` and `NewPerk`, `GameplayAbility`, `Vehicle`, `ConsumableItem` and `AIAction`. Names and folders do not determine inclusion. Test records, legacy classes and unnamed IDs stay visible. These counts describe stored gameplay options. They include records that may be unreachable in normal play.

The following counts matched across 2.5 and 2.51 for the same cache type. The base and expansion-inclusive columns overlap. The two builds have different fingerprints, field locations and overall definition counts.

| Family | Base roots | Expansion-inclusive roots | Expansion-inclusive with gate | Expansion-inclusive with status |
|---|---:|---:|---:|---:|
| Weapons | 1,591 | 1,828 | 1,783 | 1,728 |
| Cyberware | 1,149 | 1,383 | 1,022 | 413 |
| Perks | 439 | 439 | 189 | 27 |
| Abilities | 196 | 196 | 170 | 10 |
| Vehicles | 1,038 | 1,379 | 1,379 | 7 |
| Consumables | 237 | 258 | 88 | 222 |
| AI actions | 5,311 | 5,712 | 4,491 | 629 |
| **Total** | **9,961** | **11,195** | **9,122** | **3,036** |

The expansion-inclusive cache has 168,406 distinct source links in this projection. Counting each link once for each starting record that can reach it gives 587,991 links. The corresponding base-only counts are 146,165 and 493,385. These totals include shared attack records and common packages. A fan-in can therefore increase the per-root total without changing the source data.

One selected source field in each cache has no target definition. `NewPerks.Tech_Central_Perk_3_3.levels[0]` contains `91068214685`. The dictionary identifies that key as `RTDB.NewPerkLevelData`. The JSON preserves the original flat, offsets, dictionary location and missing definition. No replacement level or inheritance behavior is inferred.

## Seven routes to inspect

1. **Jackie’s Nue.** The weapon's `attacks[4]` resolves to `Attacks.BurningBulletEffect`. Its status data names the BurningTrigger resistance pool, a stack count of 1 and the Burning status. The array also contains other attacks. The comparison concerns a stored attack option.
2. **Raven cyberdeck.** The first object action is the data extraction class hack. Its first instigator prerequisite compares `Owner.HasCyberdeck` to zero. The third completion effect points to the target and `BaseStatusEffect.WasQuickHacked`. Passing the owner check leaves the other prerequisites open.
3. **Focus perk.** The first level of `NewPerks.Cool_Left_Perk_2_1` links to a package whose effector requires `NewPerks.DeadlyFocusPrereq`. Its three-part AND contains a damage event at the post-process stage, a held-weapon condition and an aiming condition. The stored status is `BaseStatusEffect.FocusedCoolPerkSE`.
4. **Optical camo.** The first use prerequisite checks `Owner.CanUseOpticalCamo`. The package's effector has a separate AND condition including a slot check. Its status field points to `BaseStatusEffect.Cloaked`. A UI validation condition or use prerequisite cannot establish activation on its own.
5. **Panam’s Panzer.** The first mount references `AttachmentSlots.PanzerCannon` and the event `shoot_cannon`. The mounted item’s projectile links to a separate explosion attack with tag `bullet_explosion_panzer` and range 7. The projectile and explosion carry their own values.
6. **Judy’s drink.** The Drink action's completion effect points to `BaseStatusEffect.Sated`. The duration group stores an additive 450 for `BaseStats.MaxDuration`. A separate buff modifier adds approximately 0.05 to `BaseStats.StaminaRegenRateMult`. The JSON preserves the exact decoded floats.
7. **NPC Berserk.** Five activation checks include an inverted check for an existing Berserk status. The first subaction requests that very status on the owner. The associated visual has the label `status_berserk`. The condition branch and the requested status have different roles despite sharing an ID.

The deck and camo examples replay the relevant owner stat as 1, as 0 and absent through the shared condition engine. The JSON contains the input, result and explanation for each test. The results apply only to that selected check.

## How to follow a branch

```python
from edgedb.p4_domains import search, inspect

rows = search("stock251", "ep1", "Vehicles", "panam_panzer")
trace = inspect("stock251", "ep1", "Vehicle.panam_panzer", limit=100)
for step in trace["steps"]:
    print(step["from"], step["field"], step["idx"], step["target"], step["at"])
```

The reader returns a page of typed reference edges in breadth-first order. Use an exact name or decimal ID with `inspect`, and pass `offset` for later pages. The page limit is 1–200. Every edge retains the source ID, target ID, source type, destination type when present, flat ID, array ordinal, record location, flat directory location and the offset and size of the pooled value. A pooled array position is the start of the array. The member index distinguishes its entries. The 28 selected examples also display scalar values and nested condition fields through exact readbacks from the Phase 3 cache index.

Each starting record expands a given owner at most once. Separate array occurrences remain distinct. A gate ends that branch of this projection, so a checked status cannot become a requested status solely because it appears in a condition. Follow a gate ID through the shared condition reader for its internal tree. Required perks also appear as gates. Stat prerequisites may be unconditional under some inputs. A trigger indicates an event, action, attack, package or mount field that can lead to another record. It does not establish that the transition occurred.

The complete field selection lives in `EVENTS`, `GATES` and `MISC` in [the builder](../tools/p4_domains.py). It includes equipment events, ability and perk packages, attack variants, object actions, vehicle weapons, AI phases and subactions, cooldowns, status effects, visual references and selected modifiers. General record fields such as pricing, most drive settings and item crafting data remain in the full record index. A record with zero selected edges is retained. Record counts alone cannot establish active combat, scripts, firing conditions or final graphics.

## Rebuild

Use the existing selection-equipment, dictionary and condition indexes for the same pinned stock snapshots.

```powershell
python.exe tools/p4_domains.py
python.exe tools/p4_domains.py --check
python.exe -m unittest discover -s tests -p test_p4_domains.py
```

The index is built in a new staging database. Each selected reference must agree with its typed pool and exact member ordinal. The checker verifies SQLite integrity, both builds, all cache fingerprints recorded by the index, the 28 example readbacks and 24 scenario results. Synthetic tests cover cycle termination, convergent links, duplicate occurrences, condition boundaries, typed membership, pagination, exact substring search and damaged projections.
