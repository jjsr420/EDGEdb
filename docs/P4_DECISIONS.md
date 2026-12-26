# EDGEdb · Action and combat decisions

The fourth condition study starts with every record left open by the [spatial study](P4_CONDITIONS.md). Select a catalog and edition before reading a result. The four caches overlap and their row counts cannot be added to obtain a unique game total.

| Cache | Previously open | Scenario rules | Of which require a timer policy | Still open |
|---|---:|---:|---:|---:|
| 2.5 base | 845 | 632 | 87 | 213 |
| 2.5 EP1 | 823 | 617 | 87 | 206 |
| 2.51 base | 846 | 632 | 87 | 214 |
| 2.51 EP1 | 824 | 617 | 87 | 207 |

Every reviewed record returns **unknown** with an empty scenario. The machine report (`planning/p4-decisions.json`) contains 17 examples per cache, each with a passing scenario, a failing alternative and an empty control. Its `remainingIds` groups the exact outstanding TweakDB IDs by reason. The `byHandler` counts partition the same records by handler. The catalog's `symbols` include function IDs, byte offsets and native flags for inspecting the local compiled scripts.

## Read a decision

```python
from edgedb.p4_conditions import evaluate, search

scope = ("stock251", "ep1")
target = {"connectedToBackdoor": False, "isBackdoor": True, "hasSlaveDevices": True}
result = evaluate(*scope, "Prereqs.HasNetworkActive", target)
print(result["result"], result["reason"], result["children"][0]["name"])
print(search(*scope, "boundary")["total"])
```

The network requirement passes for a direct backdoor connection or a device that is itself a backdoor with slave devices. The example passes by the second route. Set `hasSlaveDevices` to false and the group fails. Omit it and the result is unknown. The target's failure text is identified by `LocKey#27971`. Other quickhack checks can still reject the action.

The 2.51 EP1 additions cover 212 selection checks, 108 action checks, 89 hit checks, 159 history checks and 49 other checks. Classification describes which scenario rule is available. It gives no evidence that a particular event happened.

### Selection and equipment

- Supply the active subject in `actors.Owner` and other participants such as `actors.CombatTarget` according to the target record. Slot checks read `equipment` by full attachment slot name. An explicit null is an empty slot. Missing entries are unknown.
- For `Condition.HasRangedWeapon_inline0`, try `{"actors":{"Owner":{"equipment":{"AttachmentSlots.WeaponRight":"Items.Preset_Nue_Default"}}}}`. The item must have the weapon category and ranged tag. A stock knife fails. The returned `item.fields` show the selected edition's tag and category records. Dynamic item changes remain outside this test.
- Supply `inventory` as a complete ordered list of stock item names. An inventory search can match any entry. The supported inventory group checks inspect the first item in `equipmentGroups.PrimaryEquipment` or `SecondaryEquipment`. For an equipped group check supply ordered objects containing `slot` and `item` together with observed `equipment`. Lists are bounded to 256 entries. Report effective `triggerModes`, `requestedTriggerModes` or `emptySpawning` by slot when required.
- A squad filter evaluates one candidate's gates in that candidate's context. Supply `squad.selfId`, `squad.candidate` and `squad.members` as needed. A positive result cannot predict a final ticket assignment. The single-child AI action wrappers expose the child only. Native action selection, target resolution and list mutations remain unobserved.
- Move commands require a command list and enough evidence to rule in or rule out combat suppression. Velocity vectors represent the time periods stored on the record. Positions are world coordinates. Zero directional vectors give unknown. The line of sight query retains offset endpoints and requires an explicit visibility observation.

### Action gates and hits

- `ObjectActionPrereq` combines all linked failure prerequisites. The result describes the prerequisite group. Its failure explanation is retained even when the group passes. Compare compiled `RPGManager.CheckPrereqs` and `ScriptedPuppet.TranslateChoicesIntoQuickSlotCommands`.
- `reachability` is keyed by condition name. The destination includes any selected proxy. The whistle example checks the horizontal gap and signed destination height above the closest reachable point. An explicit null closest point means a failed navigation query. A restricted movement test requires the observed result for the record's probe point.
- Seat checks take an observed seat entry such as `{"seats":{"seat_back_left":{"doorState":"Locked"}}}`. A quest lock is a separate state. Passenger checks use slot occupancy, active passenger status and attitude according to the stored branch.
- Hit checks use `hit.Target.pools`, `hit.Instigator.pools` and corresponding `stats` with values as returned by those APIs. `Perks.TargetHasFullHealth_inline0` accepts Health of 90. Hit callback rules also inspect the stage, pipeline, miss status and pressure wave exclusion. A hit condition alone cannot establish the callback fired.
- Report the post-shot `remainingAmmo` and `capacity` under `hit`. For a kill callback, supply `sameAsLastTarget` and `killedOrDefeated` including the engine's about-to-die or defeated state. A duplicate is rejected before inversion. Once-per-shot checks also require `hit.firstEligible` keyed by the decimal condition ID.

### Time and history

```json
{"cooldowns":{"Reload":{"policy":"active","now":5.49,"expires":5.5}}}
```

The named Reload timer has a stored 0.5 second duration. The example tests an observed expiry. With the supplied active policy it passes before expiry and fails at expiry. Ready reverses that comparison. The stored inversion, if present, is applied last. **The native cooldown selector has no script body.** All 87 checks per edition require the caller's policy. The returned `reference` includes the source record, field positions, duration and activation links. The evaluator never infers activation or an expiry from a definition alone.

- For a randomized timer, supply `timer.sampledDuration` inside the recorded interval and `timer.lapsedTime` at the callback. For chance checks provide the actual integer `roll` from 0 to 99. The evaluator draws no random numbers.
- `poolEventsSinceReset.Health` is a chronological array of `[seconds, oldPercent, newPercent]` since the last successful reset. End the sequence on the current qualifying callback. Only changes in the requested direction count. A 20 point loss and a 15 point loss pass the 35 point check 2.99 seconds apart. At exactly three seconds the first loss expires. Earlier triggers must already have been removed from the supplied history.
- A reload scenario supplies `reload.weapon`, `before`, `after` and `inventoryChanged` at reload exit. A weapon switch clears the remembered empty magazine. For a state exit, `previousStates` and `states` are keyed by the state machine name. A state must have been active and then left.

## Rebuild and verification

Run from EDGEdb with the previous condition, equipment, script and spatial indexes available.

```powershell
python.exe tools/p4_decisions.py
python.exe tools/p4_decisions.py --check
python.exe -m unittest tests.test_p4_conditions_decisions -q
```

The builder writes a separate `.local/structures/p4-decisions.sqlite` and validates every prior unresolved ID against the spatial report. The public reader checks generation, snapshot, TweakDB SHA and script SHA before attaching it. Use `search(..., decisions=False)` for the prior study's historical counts. The new report can be regenerated from the existing index with `--report`.

Remaining cases include templates with no usable parameters, hit streak resets, competing stimulus types, UI predicates, compound stat modifiers and native selection policies. A missing operand, unsupported handler or absent observation remains unknown unless another operand already decides the group. No game session, save state or deployed mod is involved.
