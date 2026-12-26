# EDGEdb · Which method can run?

Measured totals and seven examples (`planning/p4-receivers.json`) · Local ledger (`.local/structures/p4-receivers.sqlite`) · [Earlier call paths](P4_EXECUTION.md)

## A platform selects a controller

Open `Device.GetDevicePS`, symbol **77275** in 2.51. Its `GetPS` call at byte **12618084** started with 147 possible declarations. The declared receiver type accounts for 12 exclusions. The remaining **135** declarations include the one on `StaticPlatformController`. A path through `StaticPlatform.GetController` supplies that specific return type. Only `StaticPlatformController.GetPS` fits the path.

That conclusion is conditional. A different device can supply a different controller. A search by exact receiver class tests a hypothesis against the stored hierarchy. It does not prove that a particular device was present, that a branch ran or that the controller existed.

## What changed

The reader checks each stock script cache independently. The same script cache serves its base and expansion-inclusive TweakDB data.

| Measurement | 2.5 | 2.51 |
|---|---:|---:|
| Competing virtual calls reviewed | 3,394 | 3,394 |
| Original script-index alternatives across them | 60,579 | 60,579 |
| Excluded by the earlier receiver-type check | 3,811 | 3,811 |
| Remaining after that check | 56,768 | 56,768 |
| Excluded by first-use assignments at 76 sites | 124 | 124 |
| Earlier caller contexts replayed | 22,462 | 22,463 |
| Longer receiver paths replayed | 7,187 | 7,187 |
| Conflicting cases or uncovered declarations | 0 | 0 |
| Sites with a narrower case before this pass | 1,180 | 1,180 |
| Additional sites with a narrower case | 54 | 54 |
| Sites with any narrower case | 1,234 | 1,234 |
| Sites with a single declaration in at least one case | 1,159 | 1,159 |
| Sites without a supported reduction | 2,160 | 2,160 |
| Sites with contrasting constant Boolean bodies | 463 | 463 |
| Calls with a native alternative among the 3,394 | 30 | 30 |

The 54 new reductions include **32** parameter paths, **9** stack assignments, **12** nested returns and **1** conditional event recipient. Fifty reach a single declaration. Cases overlap at a site, so their excluded sets must never be added together. The 21,353 stored narrower paths include the prior compatible paths. Rows without an improvement still retain their original declarations and blocker.

### How evidence is tested

- **Receiver hierarchy.** For each class allowed by the expression type, walk its ancestors to the nearest level declaring the dispatch key. Retain every tie. Recheck the typed results against both the original script-index candidates and the complete named family. Incomplete coverage falls back to the wider list. A class name in this index does not establish that the class can be instantiated.
- **Arguments and assignments.** Walk at most four incoming calls, binding argument slots within the same invocation. Reject output parameters, unresolved earlier uses, unknown argument modes and control paths that can bypass an assignment. A verified intervening read can preserve the binding. The longest successful argument path uses three calls.
- **Returns.** Re-evaluate a nested virtual call on a supported same-object path. Keep the union of compatible result types. If a return cannot be interpreted, retain the declared hierarchy. A null result cannot identify an additional concrete implementation.
- **Events.** A typed queue recipient can support a conditional route for a matching payload. Engine forwarding to a component or another recipient remains possible. A possible delivery cannot remove other targets from the general set.
- **Boolean outcomes.** Only a complete literal return body ending at its terminator supports a constant. Unknown methods, including native ones, remain eligible under either outcome. Outcome partitions explain how receivers differ. They contribute no reductions by themselves.

### What remains open

| Receiver source | Open sites per build | Missing evidence |
|---|---:|---|
| Implicit self | 997 | Actual subclass or a narrower entry path |
| Stack local | 329 | A provable value at the call, including intervening writes |
| Parameter | 183 | A narrower argument reaching the use |
| Call result | 183 | A more specific returned class |
| Field | 162 | The field value on that instance |
| Scoped field | 117 | Which object and field value were read |
| Scoped call result | 83 | Result from the selected object |
| Array element | 70 | The selected index and object |
| Cast | 36 | The surviving subclass after the cast |

No earlier study was edited. A replay checks consistency with the compiled evidence. It cannot establish that a particular path is reachable in play.

## Native calls and constructed IDs

The base-game and EP1 caches each contain **21** matching flat keys from three additional `TDBID.Append` operations. For each key the same calling instruction supplies a literal TweakDBID and the operand used to construct its suffix. The builder checks the flat-directory key, pool index, value offset and typed bytes. Nine keys in each cache had no directory spelling. The spellings remain proposals. All 21 are listed under `catalogs[cat].appended` with separate edition evidence.

For example, the `Attacks.MineMissileChimera` operand joins three suffixes. All four caches store 10.0 for the candidate `explosionRadius`, 60.0 for `detonationTimer` and 5.0 for `explosionRange`. No unit or effective gameplay value is inferred. Across 613 name operations, 38 already had literal or enum evidence and 47 gained candidates in the preceding pass. The three new joins leave 525 without supported complete inputs. A site with a candidate can still have other unknown callers.

| Boundary | 2.5 | 2.51 |
|---|---:|---:|
| Native declarations | 15,011 | 15,010 |
| Native declarations with incoming script calls | 6,532 | 6,531 |
| Call sites with a native candidate | 165,661 | 165,684 |

A declaration without an incoming compiled call can still have an engine caller. For `Entity.QueueEvent`, the signature and direct calls are visible. The native body, delivery policy and event order remain unknown.

## Find and verify evidence

| Example | 2.5 symbol | 2.51 symbol |
|---|---:|---:|
| Platform controller | 77274 | 77275 |
| Skill check label | 46244 | 46245 |
| Attitude argument | 25570 | 25571 |
| Resurrection event | 101253 | 101263 |
| Player check | 24395 | 24396 |
| AI setting and missile keys | 50239 | 50240 |
| Native queue | 11912 | 11913 |

```python
from edgedb.p4_receivers import search, detail, site

calls = search("stock251", "GetPS", "new", limit=25)
method = detail("stock251", 77275, limit=10)
path = site("stock251", 12618084, receiver="StaticPlatformController")
print(path["selection"]["ids"])
print(path["cases"][0]["excluded"])
```

Search states are `all`, `open`, `new`, `context`, `local`, `native` and `constructed`. The first five cover virtual sites. The last two select separate inventories. Query by owner, method, dispatch key, receiver, source ID or byte offset. The function detail independently pages `sites`, `cases`, `constructed` and `native`. The site reader keeps all original declarations and pages the paths by `limit` (1–100) and `offset` (starting at zero). For exact per-case membership, `proof.classGroup` joins the local `cohort` table by catalog and ID.

Run `python.exe tools/p4_receivers.py` after the earlier execution and record indexes. Run `python.exe tools/p4_receivers.py --check` for the complete stock audit and `python.exe -m unittest discover -s tests -p test_p4_receivers.py` for synthetic checks. All outputs stay inside EDGEdb.
