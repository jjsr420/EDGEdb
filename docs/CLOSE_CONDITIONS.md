# EDGEdb | Conditional branches and cooldowns

Machine-readable results (`planning/close-conditions.json`) · [Earlier repair ledger](REPAIR_CONDITIONS.md)

This review follows all 22 earlier gaps and all 87 single-name cooldown checks in each of four stock caches. The current evaluator can answer 11 more records when given the specific observations below. Eleven remain open. Every reviewed record still returns unknown on empty input.

| Evidence per cache | Count | Scope |
| --- | ---: | --- |
| Matching native calls | 3 | A received result must match the method, receiver, arguments and snapshot scenario. |
| Conditional script checks | 8 | Two require a supplied class binding, five need getter or modifier results, one describes a supplied UI callback. |
| Remaining linked gaps | 3 | Two dialog visibility checks and a device sensor state class. |
| Remaining gaps without direct callers | 8 | Missing handlers, missing operands or a different recorded class. |

## Supply the actual inputs to a branch

The vehicle script resolves both objects and handles a non-wheeled vehicle separately. For a wheeled vehicle it forwards target ID, duration and inversion. It returns the observed native answer directly. The inverted case uses the stored 32-bit float corresponding to 2.8 seconds. No second negation is applied.

~~~python
from edgedb.p4_conditions import evaluate
from edgedb.p4_conditions_close import search_close

scenario = {
    'actors': {
        'AssignedVehicle': {'id':'42', 'present':True, 'wheeled':True},
        'CombatTarget': {'id':'99', 'present':True}
    },
    'nativeCalls': [{
        'method':'VehicleObject.HasNavPathToTarget', 'receiver':'42',
        'arguments': {'targetID':'99', 'duration':2.8, 'invert':True},
        'result':True
    }]
}
result = evaluate('stock251','ep1','Condition.AssignedVehicleCannotReachTarget',scenario)
open_links = search_close('stock251','ep1',kind='linked')
~~~

The values are illustrative inputs for a single snapshot. Conflicting results and mismatched receivers or arguments leave the query unknown. The breach case uses the breach finder's owning player ID and the computed Health damage. A failed target, repeated hit, non-player instigator or missing finder stops before the query. A successful match records that the script would remember this target.

The two NPC aggression checks still require an explicit binding from NPCIsAggressive to NPCIsAggressivePrereq. Given that binding the script checks the puppet cast, fist fight status, reaction component, selected preset, reaction system registration, then active hostile attitude. Ganger_Passive actually stores isAggressive=true. Civilian_Passive stores false. The evaluator looks up the active preset by full name in the selected edition.

A raw zero foreign key cannot choose a trigger mode, arm slot filter, status check or hack category. The scenarios supply the relevant accessor result explicitly. The stat-pool handler uses the owner unless the selected object is Weapon. Its caller supplies both None conversions and the native empty-modifier result. The Visible callback example applies only to an explicit ReadUICondition invocation. Automatic non-custom UI dispatch remains unproved.

## Cooldown measurements

The 87 checks reference 65 names. AIActionHelper.IsCooldownActive checks the script context and GameObject.IsCooldownActive uses ICooldownSystem.GetCIDByOwnerAndName followed by DoesCooldownExist. The activity result is independent of registration. Neither script bundle contains a direct or matching virtual call to the native AIScriptUtils.CheckCooldownConditions declaration. Its selection polarity remains unknown for all 87.

~~~python
scenario = {'cooldownSystem': {
    'owner':'270', 'hasScriptContext':True, 'present':True,
    'byName':{'ShootingSpotSelection':51}, 'exists':{'51':True}
}, 'shootingSpot':{'coverZ':101.4,'targetZ':100}}
check = evaluate('stock251','ep1','Condition.ShootingSpotSelectionCooldown',scenario)
~~~

Here timerActivity reports true, the separate shootingSpot branch reports false, and the selector itself remains unknown. An explicit cooldowns[name].policy of active or ready allows a conditional result with the stored inversion. An expiration reading that conflicts with the ID observation leaves the verdict unknown.

| Duration evidence | Base | EP1 |
| --- | ---: | ---: |
| Positive same-name TweakDB definition | 81 | 83 |
| With a positive definition or an identified script registration | 84 | 86 |
| Direct TweakDB references to the 87 checks | 227 | 228 |

* GuardBreak and DodgeCooldown receive the same duration from HitReactionComponent.StartGuardBreakCooldown. The base is 5 seconds. The tier 1, 2, 3 branches run in order. Tier 2 adds zero and tier 3 subtracts one second. Boss or MaxTac subtracts another second once. The four AIGeneralSettings flats and script offsets are in each edition's settings.
* SetDesiredCover can start ShootingSpotSelection for 600 seconds. EvaluateShootingSpot rejects an active timer when cover Z minus target Z is strictly below 1.5 metres. Equality passes.
* MeleeHitAnimEventExecutor.Process can set ParryStateCooldown for 2 seconds.
* WaitForItemSpawnCooldown lacks a positive definition or verified literal registration. Both Cerberus checks additionally lack a positive duration in the base cache. No expansion duration is imported into base.

The scriptTimers scenarios require an accepted registration, exact source method and observation times. Their nominal windows assume no subsequent cancellation, replacement or time change. They do not determine selector results.

## Remaining callers

Both dialog visualizer parents fail at tier 3 because their separate tier limits are strict. With their other requirements met at tier 2 the unknown visibility child still matters. The AutoLocomotion effector's exact actionID and probability flats resolve to DeviceAction.ToggleStateClassHack and 1.0. An explicitly invoked ActionOn still checks whether it already triggered and whether the action cost can be paid. The separate downstream.processRequest never changes the unknown sensor verdict.

The JSON retains every remaining ID, unresolved inputs, direct parents and caller controls. The SQLite index includes all reviewed rows and their evidence. The available scopes are all, linked, open, modelled, native, observed and timer. Use closure=False in the Python condition search or evaluator to replay the prior checkpoint.

~~~powershell
python.exe tools/close_conditions.py
python.exe tools/close_conditions.py --check
python.exe tools/repair_conditions.py --check
python.exe -m unittest discover -s tests -p test_close_conditions.py
~~~
