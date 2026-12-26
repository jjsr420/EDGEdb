# EDGEdb · Conditional item effects

Gameplay trace JSON (`planning/p4-chain.json`) · Donor audit JSON (`planning/p4-pilot.json`) · Gameplay database (`.local/structures/p4-chain.sqlite`) · [Condition engine](P4_CONDITIONS.md) · [Script graph](P4_SCRIPTS.md)

## What can this item do?

The stock record `Items.AdvancedKerenziovBoostSystemLegendaryPlus` occupies the frontal cortex equipment area. The spelling `Kerenziov` comes from the record itself. Its first `OnEquip` package has two separate branches.

1. The package declares an additive modifier of approximately 0.17 on `BaseStats.TimeDilationKerenzikovPlayerTimeScale`. The JSON preserves the exact decoded float.
2. An effector checks for `BaseStatusEffect.KerenzikovPlayerBuff` by record identity. With that condition satisfied, it can apply `BaseStatusEffect.KerenzikovsBoostSystemBuff`. The latter has nine additive stamina cost reduction modifiers with stored values of 1.0. These include handgun, light machine gun and revolver costs. The actual effect of those numbers depends on the engine’s stat calculation.

This distinction matters for editing. Removing the required buff from the supplied scenario excludes the conditional branch. It leaves the package-level time scale modifier outside that exclusion.

### Follow the visual and script

The applied status uses `VFX[0]`, a `StatusEffectFX` whose `name` is `status_increased_stats`. Across both stock builds, the whole compiled package scan found 382,104 effect descriptors in 69,990 distinct package layouts. Each visual row follows a specific `entEffectSpawnerComponent.effectDescs[i]` handle to an `entEffectDesc`, the CName on that object and its typed world effect import. The tool reopens each affected package and verifies its SHA-256 before decoding the CName. Host records retain repeated archive providers.

In 2.51, 1,842 physical occurrences on 1,834 host depot IDs pair that label with `base\fx\characters\npc\_common\status_stats_increased.effect`. The same target appears in 1,841 occurrences in 2.5. A single physical provider exists for the effect in each stock catalog. The label matches are search candidates. The game still chooses the actor, spawner and timing.

The class names on the actual records match two compiled script classes. `StatusEffectPrereq.Initialize` reads the check type, status and inversion. `IsFulfilled` contains calls to `HasStatusEffect`. Within `ApplyStatusEffectEffector`, the compiled function index links `ActionOn` to `ProcessAction`, which can invoke the local `ApplyStatusEffect`. Two call sites inside that method point to native `StatusEffectSystem.ApplyStatusEffect`. The trace retains source and target signatures, symbols, byte positions and native flags. A matching class name alone does not prove that the engine binds this specific record or runs a particular branch.

## Four complete caches

Each row is a separate shipped cache. The expansion-inclusive cache overlaps the base cache. Counts preserve repeated item, package and effector array entries.

| Stock | Cache | Item-family records | Event links | Effector paths | Direct status paths | With prerequisite, visual and buff stats |
|---|---|---:|---:|---:|---:|---:|
| 2.5 | Base | 8,579 | 9,751 | 6,061 | 700 | 82 |
| 2.5 | Expansion-inclusive | 10,203 | 11,643 | 7,671 | 906 | 105 |
| 2.51 | Base | 8,580 | 9,752 | 6,066 | 705 | 86 |
| 2.51 | Expansion-inclusive | 10,204 | 11,644 | 7,676 | 911 | 109 |

Every definition in the Item family participates in the census. It checks `OnAttach`, `OnEquip` and `OnLooted` links into gameplay logic packages, direct `effectors` and their `statusEffect` and `prereqRecord` fields. The final column also requires a `VFX` entry on the status and a `stats` link through its `packages`. This counts structural paths. Other handlers can use a status field differently. In the 2.51 expansion-inclusive cache, 840 of 911 direct status paths specifically use an `ApplyStatusEffectEffector`. Nested effectors, dynamically generated item events and runtime target selection are outside this count.

### Replay the condition

The evaluator takes complete lists of record names or decimal ID strings. Unspecified lists are unknown. A known failure still excludes the branch when another input is unknown. A positive result identifies a candidate under the supplied scenario. The result carries both input checks and the original premises.

```python
from edgedb.p4_chain import evaluate

item = 'Items.AdvancedKerenziovBoostSystemLegendaryPlus'
buff = 'BaseStatusEffect.KerenzikovPlayerBuff'
for equipped, active in [([item], [buff]), ([], [buff]), ([item], []), ([item], None)]:
    answer = evaluate('stock251', 'ep1', dict(equipment=equipped, statusEffects=active))
    print(answer['state'], answer['reason'])
```

The test sequence returns candidate, excluded, excluded and possible. The first gate models selecting this exact item's `OnEquip` branch. It does not simulate equipping it. The status gate is independently replayed with the shared condition reader against all four caches.

### Query the data

The local SQLite table `itemEvent` preserves each original event and package index. `action` extends that identity to each effector index, class, prerequisite, status and counts. `edge` holds the selected underlying fields and ordinals. `fx` links visual records to their name flats and offsets. `visualHost` maps package IDs to physical providers. `visual` stores each descriptor handle, object, label, import, target and offsets within the decoded package. `visualScan` records descriptor and handle coverage. Use `source.s` for the same cache in the selection equipment database. Recheck generation, snapshot and cache digests before joining other builds.

```sql
SELECT event, kind, COUNT(*) AS paths
FROM action JOIN source USING(s)
WHERE cat='stock251' AND edition='ep1'
  AND prereq IS NOT NULL AND status IS NOT NULL AND nStats>0 AND nVFX>0
GROUP BY event, kind ORDER BY paths DESC
```

The JSON trace includes the source definition position, flat ID, flat directory position, type, value pool, entry, payload start, size and ordinal for each displayed step. Array positions refer to the beginning of the array value. The separate ordinal identifies the selected member.

## What happened to the twelve donor gaps?

The replay (`planning/p4-pilot.json`) reads the [stock field trace](TRACE_DONOR.md), checks an original package field and import for each target, then follows the animation, script and gameplay evidence. The 12 depot IDs occur in 41,380 typed stock fields in 2.5 and 41,390 in 2.51. None has an exact stock provider. The totals include packages embedded in world resources.

### Cover

In 2.51, 1,985 compiled controller slots refer to the missing `cover_action.csv` and none has an explicit override in the same collection entry. Of those controllers, 1,966 separately identify the regular action database and 19 identify the exo database. The first has 114 rows across 22 feature names starting with `Cover`. The second has zero such rows. The 2.5 split is 1,965 and 19. Four exact `CoverAction` script literals occur in state-machine contexts. Two occur inside calls, and the other two precede event queue calls in vehicle transition methods. No literal identifies the missing CSV itself. Neither a reference to the separate database nor a shared label demonstrates a native fallback.

### Facial finishers

The two missing facial animation sets still occupy 21,824 compiled setup entries in 2.51. The five relevant tags in `finisher.es` select two available NPC workspots and nine sync slots. The body and available facial clips match by animation name, duration and frame count in all nine cases. The aerial mantis slot selects `takedown_leap_up`. The two special blunt tags select the regular one-handed blunt workspot. The same slots provide direct effector IDs into TweakDB. Mantis finishers point to `BaseStatusEffect.ForceKill` and blunt finishers point to `BaseStatusEffect.Unconscious`. Both use `TemporalPrereq` with a decoded `duration` of 3.0 and `randRange` of 0.0 in all four caches. The links do not certify facial performance, timing in play or interchangeability of assets.

### Nine missing dodge effects

Every physical `animAnimSet` was checked through its decoded animation objects and effect events. Among 14,036 sets in 2.51, all nine matching requests come from `ma_gang_smg_action_combat.anims`, clips 14 through 22. The backward clip asks for the exact doubled name `kerenzikov_dodge_dodge_back_01`. Missing serialized start frames remain null in JSON. Earlier decoded controls treated these defaults as frame zero.

In each build, 290 template IDs combine the animation set with a `Wea_SubmachineGun` variable and all nine unresolved descriptors in the same package. In each expansion-inclusive cache, 228 `Character.*` records on these templates have 1,543 candidate routes to items whose type explicitly carries that variable name. The base-only counts are 138 records and 796 routes. Two `TEST.*` records contribute three additional routes in each cache. The report keeps them separate by namespace.

For instance, `Character.q108_thug_03` has an equipment route to `Items.Preset_Saratoga_Neon`. Its item type matches the animation variable, and the actor's template includes both the SMG set and a spawner mapping the exact backward label to the missing file. Stored equipment choices depend on additional conditions. This evidence rules out assuming every missing dodge descriptor is unused.

The stock vendor record `Character.Fluff_Vendor_NPC_Base` has zero primary, secondary and default equipment IDs and no indexed equipment routes in any of the four caches. A separate animation comparison finds zero matching dodge requests in the four body and facial sets identified by the finisher scenarios. The replay reports false for that explicit four-set list, true for the SMG set and unknown with no set selection. These controls do not establish which animations a particular actor plays. Streaming, scripted effects, engine fallback and live gameplay remain unverified.

## Rebuild and verify

Run these from the EDGEdb root after building the stock structure, component, equipment, reference and animation sidecars and the Phase 4 condition and script indexes. Generated data stays in EDGEdb.

```powershell
python.exe tools/p4_chain.py
python.exe tools/p4_chain.py --check
python.exe tools/trace_donor.py
python.exe tools/p4_pilot.py
python.exe tools/p4_pilot.py --check
python.exe -m unittest discover -s tests -p "test_p4_*.py"
```

The complete donor check rebuilds its scan from current structural pages. A cached scan is available for development through `--reuse` when the published structure generation is unchanged. The game, mod deployment, saves and global settings are outside this procedure.
