# EDGEdb | Compiled condition follow-up

The repair pass reopens every condition left in the [predicate ledger](P4_PREDICATES.md) and every cooldown check carrying a policy caveat. It uses only pinned stock inputs and existing indexes. It records script owner, method ID, offset, enum values, field provenance and callers for each case.

| Cache | Earlier gaps | Script or callback checks | Additional checks needing a supplied conversion | Still open | Open with direct callers |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2.5 base | 131 | 60 | 49 | 22 | 7 |
| 2.5 EP1 | 124 | 53 | 49 | 22 | 7 |
| 2.51 base | 131 | 60 | 49 | 22 | 7 |
| 2.51 EP1 | 124 | 53 | 49 | 22 | 7 |

A script check can model a single event, guard or explicit receiver. No count measures engine execution. A result from a supplied conversion is conditional on that input. The 87 cooldown checks per edition sit outside these totals.

## What changes a decision

* The two whistle records refer to distinct stimulus codes. The compiled loop exits on its first mismatch. The stored inversion separates the two outcomes. This assumes the native accessor returns the corresponding named enum value.
* The generic hit test in Prereqs.HitAttackTypePrereq reads a synchronous PreProcess event. Its attackType field has no matching use in the generic evaluation method. The supplied event also needs the pressure wave exclusion. Other callback rules operate only after delivery.
* Empty state, item and tag text needs explicit conversion evidence unless the enum itself declares an empty member. For example the disposal test compares against a caller-supplied code. A code of zero is a test input. Neither zero nor a negative sentinel is inferred.
* A vehicle check with the stored None slot reads only the observation under that exact slot. A front seat has no bearing on the result. Seven base-only status checks have no selectors, so the script checks resolution of the owner without substituting an EP1 status.
* The three custom UI callbacks are scoped to ReadUICondition on RipperDocGameController. The inherited implementation returns false. Other receiver types and actual visibility remain unknown.
* Successful registration of ItemHandling.ReloadCooldown at 5 seconds yields an active nominal window at 5.49 and expires at 5.5. The caller supplies the exact definition because two definitions share the Reload name. The native selector still needs separate evidence. A rejected registration, cancellation, time dilation or replacement cannot be inferred from a duration.

## Read and replay

Run in the EDGEdb directory after building the original predicate study.

~~~powershell
python.exe tools/repair_conditions.py
python.exe tools/repair_conditions.py --check
python.exe tools/p4_predicates.py --check
python.exe -m unittest discover -s tests -p test_repair_conditions.py
~~~

The check rebuilds a temporary SQLite index and compares every row with the published database, validates cache hashes, replays 858 empty scenarios, 162 positive, negative and missing-input controls plus 36 branch and timer examples across the four caches. The normal condition search and evaluator use the repair table when present. The historical predicate pass uses repairs=False.

~~~python
from edgedb.p4_conditions_repair import search_repair
from edgedb.p4_conditions import evaluate

linked = search_repair('stock251','ep1',kind='linked')
observed = search_repair('stock251','ep1',q='BodyDisposal',kind='observed')
example = evaluate('stock251','ep1','Takedown.GeneralStateChecks_inline3',{
    'states': {'BodyDisposalPSM':'Dispose'},
    'enumConversions': {'gamePSMDetailedBodyDisposal':{'':0}}
})
window = evaluate('stock251','ep1','Condition.ReloadCooldown',{
    'registeredTimers': {'Reload': {
        'definition':'ItemHandling.ReloadCooldown', 'startedAt':5, 'now':5.49}}
})
~~~

Search scopes are all, modelled, observed, open, linked and timer. Observed is a subset of modelled. The JSON report defaults to EP1 at catalog level and stores per-edition controls, additional guard examples and the remaining ledger. SQLite rows include the evidence and required inputs for all earlier gaps and timer checks.

## Seven linked records still open in each edition

| Cases | Evidence needed |
| --- | --- |
| Two assigned-vehicle checks | Missing-target and non-wheeled guards work. Wheeled path history and inversion enter native HasNavPathToTarget. |
| One breach check | Duplicate hits, non-player instigators and missing finders can fail early. The live breach damage calculation remains native. |
| Two visualizer checks | Recover the native dialog visibility layer, focus rules and ownership. |
| AutoLocomotion | A state class is named as the handler. Recover its binding and sensor registration. |
| Aggression | The recorded NPCIsAggressive differs from the script class NPCIsAggressivePrereq. An explicit hypothetical binding can test the script branch only. |

The other 15 records have no direct TweakDB caller in that cache. This does not rule out constructed IDs or script lookups. Each row in the residual ledger lists the missing observation or implementation evidence.
