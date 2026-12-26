# EDGEdb · How scripts choose the next function

Controls and measured totals (`planning/p4-dispatch.json`) · Local dispatch index (`.local/structures/p4-dispatch.sqlite`) · [Original symbol index](P4_SCRIPTS.md)

## Read a trace

A direct instruction supplies a function index. A virtual instruction supplies a dispatch key that several classes may implement. EDGEdb reads the expression supplying the receiver and compares its type to the class hierarchy. Each call retains its original candidate count, candidate IDs removed at this step and the evidence behind its current alternatives. The earlier script graph (`planning/p4-scripts.json`) stays available for comparison.

| Trace | 2.5 symbol | 2.51 symbol | What the files establish |
|---|---:|---:|---|
| Engineering skill check | 60988 | 60989 | The result of `GetEngineeringSlot` supplies the receiver for `Evaluate`. Of 13 earlier candidates, the inherited `SkillCheckBase` implementation is compatible with `EngineeringSkillCheck`. |
| Effect count | 127658 | 127688 | Both `GetCount` implementations remain possible because the instance can be an effector subclass. |
| HUD target | 21696 | 21697 | The registration passes the HUD manager as its listener. The identically named NetworkSystem callback belongs to a different branch. |
| Forced animation visibility | 36156 | 36157 | A `ToggleVisibilityInAnimSystemRequest` goes to a receiver typed as the forced-visibility manager. One script method accepts that payload. From that method, direct calls reach the native visibility switch. The queue boundary leaves delivery open. |
| Build tooltip | 161785 | 161710 | The literal prefix `ProgressionBuilds.` joins a formatted `gamedataBuildType` value. Of 65 stored enum members, 56 produce an exact base record name and 58 match the expansion-inclusive cache. `KurtMQ301Delivery` and `KurtMQ301Initiation` account for the two extra records. |
| Inventory quantity picker | 170492 | 168626 | When the `local` argument is true the listener name is `OnLocalQuantityPickerPopupClosed`. When false it is `OnQuantityPickerPopupClosed`. Both resolve to distinct flagged callbacks on the same inventory controller. |

## Coverage

| Static evidence | 2.5 | 2.51 |
|---|---:|---:|
| Calls inspected | 239,111 | 239,164 |
| Virtual calls | 8,978 | 8,979 |
| Earlier ambiguous sites | 3,548 | 3,548 |
| Newly reduced to one declaration | 154 | 154 |
| Reduced but still ambiguous | 139 | 139 |
| Ambiguous after this pass | 3,394 | 3,394 |
| Virtual alternatives before | 67,952 | 67,953 |
| Virtual alternatives after | 62,352 | 62,353 |
| Callback declarations reviewed | 7,376 | 7,377 |
| Registration sites with callback candidates | 2,481 of 3,318 | 2,483 of 3,320 |
| Distinct callback declarations reached by registration | 2,353 | 2,354 |
| Unregistration sites with matching callbacks | 973 of 2,320 | 977 of 2,324 |
| Event and request sites with exact payload matches | 1,771 of 2,419 | 1,772 of 2,420 |
| Conditional arguments kept with both branches | 10 | 10 |
| Enum prefix/member combinations checked | 4,345 | 4,347 |
| Combinations with exact name and ID in either cache | 2,522 | 2,522 |
| Distinct matching record IDs | 2,502 | 2,502 |

Each row describes one stock build. Categories overlap. The source is the build's original compiled script cache. Only the record checks separate the base and expansion-inclusive editions. No runtime session was used.

### Evidence and limits

**Receivers.** The reader checks instruction offsets, nested context exits and the boundaries of actual call arguments. It follows scoped fields, scoped calls, typed array access and all return types from a preceding virtual call. The union of compatible declarations across receiver types is retained. If any branch lacks a usable type or hierarchy match, the original possibilities survive. A receiver can still have several concrete subclasses.

**Listeners.** A flagged callback must match an actual name argument and a listener class compatible with the typed object parameter. Conditional branches preserve their individual target IDs in `proof.byBranch`. A registration API may instead use a token, event name or indirect listener. Those sites retain their arguments without an invented callback. A matching unregistration site does not establish ordering or prove that a listener is currently active.

**Events.** An exact payload type can suggest one or more callbacks or single-parameter On-methods. A typed request receiver can narrow that set. Event delivery, base-type handlers, script wrappers and native routing may introduce additional possibilities. Payload matches are search leads, distinct from the direct function index carried by a call instruction.

**Constructed names.** Each build has 613 reviewed sites, including 303 `TDBID.Create` and 41 `TDBID.Append` sites. Five have a plain literal input. Among the other 608, 33 sites encode one of 16 literal-prefix and typed-enum patterns. The reader requires the actual string-add instruction, enum-to-string conversion, matching enum type operand and input expression type. The build's stored enum members supply the candidate suffixes. Each name must match both its decimal key and stored spelling to count as a record match. Member availability and actual execution are separate questions. Other computed names retain fragments and argument provenance.

## Query and verify

The Python API takes one compiled symbol ID from the selected build. It returns outgoing sites, incoming alternatives and candidate record names. Every list is independently paged using the same limit and offset. Each returned site includes every retained target. Inspect `totals` before fetching later pages.

```python
from edgedb.p4_dispatch import detail

skill = detail("stock251", 60989)
print(skill["sites"][0]["candidates"])
tooltip = detail("stock251", 161710, limit=50, offset=50)
print(tooltip["names"])
```

Rebuild with `python.exe tools/p4_dispatch.py` after the compiled-script and TweakDB indexes. Run `python.exe tools/p4_dispatch.py --check` to verify both source hashes, the four cache identities, the original virtual sets, all per-site candidate counts and the six controls in each build. The checks require every earlier virtual candidate to be retained or explicitly accounted for as an exclusion. The build uses a private stage and leaves the original script graph intact.
