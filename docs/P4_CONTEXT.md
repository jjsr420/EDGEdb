# EDGEdb · Caller and event context

Read the five examples (`planning/p4-context.json`) · [Review the earlier dispatch results](P4_DISPATCH.md) · Local context database (`.local/structures/p4-context.sqlite`)

## Why the caller matters

A security turret and a surveillance camera both call `Device.PushPersistentData`. Inside that shared method, the same request for `GetDevicePS` had **124 possible declarations**. The turret path retains its own implementation. The camera path retains a different one. Both possibilities belong in a general search. The caller-specific paths explain when each is compatible.

The reader checks all **3,394** previously ambiguous virtual sites independently in each build. **900 sites** have a smaller candidate set in at least one recovered case. **788 of those** have a single compatible declaration in one or more cases. Of the 900, 76 narrow through a local assignment and 824 narrow through caller or listener evidence. For the other 2,494, this pass identified no defensible reduction. The earlier graph stays available in full.

## Five paths to inspect

| Case | 2.5 symbol | 2.51 symbol | Evidence |
|---|---:|---:|---|
| Turret and camera | 44118 | 44119 | Two incoming methods call the same body on different receivers. The candidate list depends on which call is being traced. |
| Vehicle brake override | 41052 | 41053 | A local variable holds an action typed as `VehicleOverrideForceBrakes`. Its first `SetObjectActionID` call retains one of two earlier declarations. |
| Toggle power | 42002 | 42003 | The caller passes a `GenericDeviceControllerPS` to a parameter declared on a broader class. Six `GetDeviceStatusAction` candidates reduce to one along that path. |
| Scanner visibility | 21767 | 21768 | `scannerGameController.ShowScanner` writes the Boolean `show` to `UI_ScannerDef.UIVisible`. The HUD subscribes to that exact field using `OnScannerUIVisibleChanged`. Its removal passes the same handle field. |
| Loot quality | 41275 | 41276 | The queued payload matches four handler declarations. One belongs to the receiver's hierarchy. The other three remain available because native routing can involve components or other recipients. |

The scanner example tracks the interface's scanner state. The separate [forced animation visibility example](P4_DISPATCH.md) traces a different mechanism. Neither establishes that a mesh was drawn.

## Measurements

| Unit | 2.5 | 2.51 |
|---|---:|---:|
| Compiled method bodies inspected | 38,108 | 38,109 |
| Invocation sites | 239,111 | 239,164 |
| Multi-target virtual calls reviewed | 3,394 | 3,394 |
| Original alternatives across those calls | 56,768 | 56,768 |
| Sites with at least one supported incoming context | 1,674 | 1,674 |
| Incoming contexts evaluated | 22,462 | 22,463 |
| Contexts with fewer alternatives | 13,909 | 13,909 |
| Contexts with one declaration | 10,497 | 10,497 |
| Listener-dependent contexts included above | 107 | 108 |
| Typed blackboard fields with a listener | 401 | 401 |
| Fields also seen in a write or signal | 228 | 228 |
| Registrations sharing a field with a writer or signal | 450 | 450 |
| Possible writer-to-registration paths | 1,169 | 1,169 |
| Registrations with matching removal handles and fields | 633 | 633 |
| Potential register-to-remove pairs | 653 | 653 |
| Queue sites with a compatible handler by receiver and payload | 779 | 779 |
| Queue sites where the receiver distinguishes a subset | 94 | 94 |

One incoming context pairs an outer call or registration with one virtual site inside its target. The same site may occur in hundreds of contexts. A single compatible implementation describes that path only. It does not establish runtime behavior, execution frequency, the object actually instantiated or a general winner.

### What can narrow a path

* **Local assignment.** Follow the first use of a directly assigned stack local. Reject intervening uses, jumps into the assignment interval, switch uncertainty and expressions without a recoverable type. The local must be the exact symbol in both instructions. Both caches contain 72 such reductions for `SetObjectActionID` and four for `GetCurrentDisplayString`.
* **Receiver.** Intersect the type supplied by the caller with the method's declaring hierarchy. Enumerate the compatible classes and retain their nearest implementation of the inner dispatch key. A virtual entry can exclude classes that would instead override the entry method. A direct call can intentionally invoke a parent implementation, so the direct case keeps those subclasses.
* **Nested result.** When this same object supplies the receiver of a nested virtual call, evaluate all compatible return types and keep the union of their downstream implementations. A missing type leaves the previous alternatives open.
* **Parameter.** Follow the compiled argument order to the first use of a non-output parameter. Skip ambiguous control flow and earlier uses that might mutate the value. Argument evidence can narrow one caller while other callers keep their wider declared types.
* **Callback.** Use the typed listener argument of a registration already linked to a flagged callback. Any invocation inside this path is conditional on actual callback delivery.

### When an event is only a lead

A blackboard carries state between systems. The join checks the **exact compiled field ID** used in the first argument of a compatible blackboard API. A writer or explicit signal using that field can be a possible source. A corresponding unregister site must supply both the same key and the same stored callback handle field. Reused names alone are insufficient. An object instance, registration lifetime, changed value or notification timing cannot be determined from these data.

The review inspects 2,522 blackboard calls per build. It recovered a specific field ID for 2,495 of them. These include 835 registration sites, 717 unregistrations, 867 writes and 76 signals. The unresolved key operands retain their calls. Native writers can exist even where the scripts supply no match. A queued event receives a separate receiver-compatibility annotation only where the queue form supports it. Handler candidates from the original payload search remain intact.

## Read, export and verify

Use a compiled symbol ID from the correct build. The caller view also works in reverse when opened at an incoming method. For each blackboard link `source` identifies its method and `at` gives the byte in the original cache.

```python
from edgedb.p4_context import detail

result = detail("stock251", 44119, limit=100)
for path in result["contexts"]:
    if path["receiver"] in ("SecurityTurret", "SurveillanceCamera"):
        print(path["receiver"], path["at"], [s["owner"] for s in path["targets"]])

scanner = detail("stock251", 21768)
for event in scanner["events"]:
    if event["argument"] == "OnScannerUIVisibleChanged":
        print(event["field"], event["links"])
```

The three lists `sites`, `contexts` and `events` share the requested page bounds. They each have a separate count under `totals`. Use a limit of 1–100 and an offset starting at zero. Each returned path contains every retained candidate for that case. The original [dispatch reader](P4_DISPATCH.md) supplies the earlier full list.

Run `python.exe tools/p4_context.py` after the script and dispatch passes. Use `python.exe tools/p4_context.py --check` to verify script hashes, generation, both earlier call populations, candidate containment, direct caller operands, local symbol identities, field and handle agreement and the five examples. The builder writes a new side database. It never starts the game or modifies the input indexes.
