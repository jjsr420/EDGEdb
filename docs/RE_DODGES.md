# EDGEdb | What requests the nine Kerenzikov dodge effects?

**Stock PC 2.51, offline.** The nine missing keys are reachable from nine distinct animation events in `ma_gang_smg_action_combat.anims`. Each event has a unique matching descriptor on every indexed `fx_kerenzikov` spawner. If the request reaches the loader and the lookup fails along the traced branch, the effect request returns an empty handle. We cannot tell from these files whether an actor played a given clip, received an event, or displayed any effect.

Machine evidence (`planning/re-dodges.json`) | [Replay](../tools/re_dodges.py) | [Donor and particle evidence](TRACE_DONOR.md) | [Animation and package inventory](P4_CHAIN.md)

## Which event requests which file?

The source is `base\animations\npc\gameplay\man_average\gang\smg\ma_gang_smg_action_combat.anims`. These are animation array indices. All nine events are `events[0]` on their respective entries. The four finisher sets in the earlier pilot have zero direct requests for these names. Other selected sets or indirect events require their own checks.

The first two name columns omit the shared prefix `kerenzikov_dodge_`. The file column omits `base\fx\characters\npc\kerenzikov\ch_kerenzikov_dodge_` and `.effect`. The doubled `dodge` in the first event is present in both the animation and descriptor.

| Slot | Clip suffix | effectName suffix | effectDescs index | Missing file suffix |
|---:|---|---|---:|---|
| 14 | back_01 | dodge_back_01 | 8 | back_01 |
| 15 | idle_01 | 01 | 2 | 01 |
| 16 | idle_02 | 02 | 0 | 02 |
| 17 | idle_03 | 03 | 1 | 03 |
| 18 | idle_04 | 04 | 4 | 04 |
| 19 | idle_05 | 05 | 5 | 05 |
| 20 | idle_06 | 06 | 3 | 06 |
| 21 | left_01 | left_01 | 6 | left_01 |
| 22 | right_01 | right_01 | 7 | right_01 |

The stock catalog has **1,949 physical spawners across 1,938 distinct template keys**. Each has all nine labels exactly once at the same indices, with the same descriptor ID per label across copies. That accounts for 17,541 descriptor fields. No provider exists for any of the nine keys. A field count says nothing about play frequency.

## What the executable does with the names

These locations are relative virtual addresses in the pinned GOG executable. The replay checks 104 instruction sites plus table pointers, destinations, object fields and catalog joins. The addresses below identify the observations behind the interpretation.

1. **Delivery.** The animation visitor at `0x183dcc0` dispatches `animAnimEvent_Effect` through `0x994d00` into `0x1836cb0`. The latter requires a nonzero `effectName` at offset `+0x40`. It constructs an `entSpawnEffectEvent` with that name at `+0x68` and a zero `idForRandomizedEffect` at `+0x70`. Before submission at `0x1836d94` the code skips a null recipient and recipients whose byte at `+0x156` is 6 or 7. The meanings of these states remain unknown.
2. **Selection.** The registered `entEffectSpawnerComponent` handler at `0x1728f30` calls `0x1728d50`. It compares the complete name value with `entEffectDesc.effectName`. A nonzero ID would further restrict candidate descriptors. Zero candidates return null, a single candidate takes the direct branch, and multiple candidates enter a weighted branch. The nine observed labels each have a single candidate per spawner. The selector has no reason to choose randomly among them.
3. **Request.** A null descriptor or zero resource key exits to `0x1729a88`. All nine descriptor keys are nonzero. The handler treats `compiledEffectInfo` at `+0x48` separately from the resource key at `+0x40`. The key flows through `0x1729471`, `0x1775d00` and `0x1775660` to a full-key lookup at `0x18e8b20` on the traced path. A shared placement event ID cannot establish that two resources are interchangeable.
4. **Lookup.** A cache miss can enter `0x356500` and `0x356380`. At `0x356413` the general loader can consult a translation table before asking a source for a resource. The [stock swap table](RE_REDIRECTS.md) contains none of these keys. Its active state was not observed. No suffix removal, substitution of the generic event name or retry with the unnumbered file appears in the inspected spawner branch.
5. **Failure.** An empty source lookup at `0x3564e9` can propagate status 1 into token offset `+0x5c` via `0x354428`. The effect request tests for a null token at `0x1775765` and nonzero status at `0x177576e`. Both lead to the two zero words written at `0x1775a1d`. Pending requests have a separate path. These observations do not establish an actual runtime failure, a crash, a missing dodge animation or a visible outcome.

## Two tempting substitutes

**The generic ability.** Every animation here also has `eventName = kerenzikov`. That string by itself occurs as a descriptor label on two indexed `fx_npc_base` entries pointing to `npc_ability_kerenzikov.effect`. This callback copies the distinct `effectName` instead. The generic mappings provide no evidence of a fallback for these nine events.

**The unnumbered right dodge.** `ch_kerenzikov_dodge_right.effect` has one provider, zero incoming catalog edges and zero indexed package imports. Its 1.1-second particle track shares the placement RUID `2218675861028204544`. It embeds `ch_kerenzikov_dodge_right.particle`, a PC particle system with one emitter, a one-particle limit, one loop and a billboard drawer. The emitter's velocity initializer is disabled. Its local material references the Kerenzikov shader and an inverted radial gradient. The RUID belongs to the track and differs from the descriptor IDs. The numbered request still submits its own distinct resource key. The available file is a useful comparison asset. Automatically redirecting any of these requests to it would be speculative.

## Replay

Run from EDGEdb with the matching stock catalog, structure indexes, pilot and donor reports and the fresh GOG executable available locally. The first command verifies the recorded result without updating it. The second regenerates the JSON.

```powershell
python.exe -B tools/re_dodges.py --check
python.exe -B tools/re_dodges.py
```
