# EDGEdb · Following a compiled script

Report and examples (`planning/p4-execution.json`) · Local index (`.local/structures/p4-execution.sqlite`) · [Previous context pass](P4_CONTEXT.md)

## Which implementation fits a bunker door?

Start at `BunkerDoor.ResolveGameplayState`. Follow its calls through the door and device implementations of `ResolveGameplayState` and `RestoreDeviceState`, then `InteractiveDevice.CutPower`, `Device.CutPower` and `Device.RevealNetworkGrid`. By the time the path reaches `Device.RevealNetworkGrid_Event`, the immediate caller alone allows 124 implementations of `GetDevicePS`. Keeping the same receiver through those eight calls leaves one, `BunkerDoor.GetDevicePS`. The branch can still depend on conditions outside the call graph.

| Evidence | 2.5 | 2.51 |
|---|---:|---:|
| Function declarations | 53,875 | 53,875 |
| Compiled bodies | 38,108 | 38,109 |
| Calls | 239,111 | 239,164 |
| Call sites with a native candidate | 165,661 | 165,684 |
| Compiled bodies with a path to native code | 32,034 | 32,034 |
| Compiled bodies with a direct-only path to native code | 31,210 | 31,210 |
| Multi-target virtual sites reviewed | 3,394 | 3,394 |
| Sites narrowed in the previous study | 900 | 900 |
| Additional sites narrowed in at least one case | 280 | 280 |
| Sites with at least one single-target case, previously 788 | 1,109 | 1,109 |
| Additional registration and removal pairs | 862 | 869 |
| Pairs with the same explicit selector | 833 | 840 |

The receiver pass examines the 2,052 self calls within the 3,394 sites. It propagates sets of compatible receiver classes through same-object calls until no new method and class-set pair appears. A virtual edge requires the nearest compatible implementation. A direct call may explicitly choose an inherited body. The index keeps one witness per distinct state. Every reported reduction must be a strict subset of the same immediate caller's previous alternatives. Of 7,187 witnesses, 6,294 contain one target. The longest uses 15 incoming steps. Results are conditional, and the earlier alternatives remain available.

Shortest graph paths use every direct call and the earlier virtual candidates after local reductions. They show connectivity, including virtual alternatives that might be mutually exclusive at runtime. The direct-only path excludes virtual calls. A native declaration ends inspection. For example, the grenade feature callback reaches `Entity.QueueEvent` in three direct calls. Actual delivery, instance identity, control-flow conditions and execution frequency are unknown.

## Names and listener lifetime

Of 613 name operations per build, 38 already had literal or enum evidence. Another 24 sites have 218 caller or local operand paths. Follow the first safe use of a local or parameter, bind parameters together at the same invocation and stop after six callers or on a repeated call. The longest successful path used three. Of the 218 paths, 100 supply a leading-dot suffix. A suffix alone cannot establish the final ID of a mutable append.

Typed enum operands add 23 sites with 1,058 combinations. All 1,276 new occurrences together give 105 record spelling and ID matches, 42 flat-key matches and 28 CName matches. A matching key alone cannot prove a proposed spelling. Enum combinations can include unreachable members. For example, only three of 484 vendor combinations match stock records in both editions.

Listener matching requires the same API family and declaring class, self listener, same subject field ID or self, and an explicit matching selector where available. Callback targets must overlap. Input listeners instead use compatible action signatures as leads. Twenty-nine pairs per build lack a selector on removal. They remain marked separately. The 653 earlier blackboard pairs stay in the context index.

## Read and verify

| Example | 2.5 ID | 2.51 ID |
|---|---:|---:|
| Bunker door entry | 185477 | 185722 |
| Equipment slot input | 50372 | 50373 |
| Preview axis registration | 23196 | 23197 |
| Grenade callback | 49969 | 49970 |

Use `edgedb.p4_execution.detail("stock251", 185722, limit=50, offset=0)`. The independently paged lists are `chains`, `calls`, `callers`, `lifetimes`, `operations` and `names`. Compare `totals` for the next page. One call with multiple targets contributes multiple edge rows. Under `paths`, null means no path and an empty list means the symbol is already a matching endpoint.

Build with `python.exe tools/p4_execution.py` after the earlier context and record indexes. Run `python.exe tools/p4_execution.py --check` to compare source pins, graph operands and distances, context containment, candidate matches, event pairing and the five controls. Synthetic tests use `python.exe -m unittest discover -s tests -p test_p4_execution.py`.
