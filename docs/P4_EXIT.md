# EDGEdb · Phase 4 offline verification

Open the EDGE reader (`artifacts/Gameplay.html#view=exit`) · Read the exit evidence (`planning/p4-exit.json`) · Explore all gameplay data (`planning/phase4.json`) · [Rebuild the indexes](PHASE4.md)

**Phase 4 passed all four roadmap checks in both versions and both gameplay editions.** The tests cover the installed stock data. A cache can show what a script asks for and what the supplied observations rule out. Engine implementation, active game state, rendering and event delivery remain outside this result.

## Reproduce a decision

Open **Phase 4 → Exit checks**. Keep the buff present and move down the first column of the grid.

1. With the boost system equipped, the prerequisite passes. The path can apply the status effect.
2. With an empty equipment list, the selected OnEquip path is excluded. The record and its stat modifier still exist.
3. With no equipment observation, the decision stays unknown. In contrast, if the buff is known to be absent, the conditional branch can be ruled out regardless of the missing equipment observation.

The grid covers all nine combinations of present, absent and unspecified observations. Each cell exposes the two deciding field positions. **Item trace** follows the package, time-scale modifier, required status, resulting status, nine stamina modifiers, visual candidate and compiled calls. See [the full chain](P4_CHAIN.md). The stored item name really is `Items.AdvancedKerenziovBoostSystemLegendaryPlus`.

Exit verification also evaluates all 16 stored condition examples in each of the four gameplay caches three times, with true, false and unknown inputs. It asserts the stored label, result and reason for each of the 48 evaluations per cache (192 across the four caches) and records the summary under `conditionControls` in the exit evidence (`planning/p4-exit.json`).

## Results by source

The EP1 cache includes base content. The counts below refer to repeated examinations across separate snapshots. No totals represent a deduplicated game.

| Gameplay cache | Records | Stored flat entries | Condition nodes | Added rules | Without a rule | Unknown with no inputs |
|---|---:|---:|---:|---:|---:|---:|
| 2.5 base | 196,423 | 3,005,358 | 17,036 | 82 | 131 | 17,035 |
| 2.5 with expansion | 213,586 | 3,434,633 | 18,154 | 82 | 124 | 18,153 |
| 2.51 base | 196,568 | 3,007,165 | 17,078 | 83 | 131 | 17,077 |
| 2.51 with expansion | 213,731 | 3,436,440 | 18,196 | 83 | 124 | 18,195 |

One copy of `Prereqs.AlwaysTruePrereq` per cache returns true for an empty scenario. All 70,460 other evaluations return unknown. That is the expected result even for supported rules when an observation is missing. The [condition inventory](P4_PREDICATES.md) separates unmodelled IDs, callers and required evidence from the 87 timer selectors per cache that require a policy. Only 18 of the 131 base and 19 of the 124 EP1 residual IDs have an indexed incoming TweakDB reference. Other callers may exist. The timer evidence (`planning/p4-predicates.json`) describes scripted registration separately from the unresolved native selection rule.

## Direct calls and competing implementations

Each build supplies one shared script file. The direct control follows `ApplyStatusEffectEffector.ActionOn` to the one `ProcessAction` function encoded by the operand. At the virtual `GetCount` call, both `ApplyStatusEffectEffector` and `ApplyStatusEffectBasedOnStatEffector` survive every unconditional narrowing step. These target sets were checked against the actual instruction bytes and the indexed signatures.

| Script evidence | 2.5 | 2.51 |
|---|---:|---:|
| Direct call operands checked | 230,133 | 230,185 |
| Virtual call operands checked | 8,978 | 8,979 |
| Candidate declarations sharing a virtual dispatch key, with repeats | 317,634 | 317,758 |
| Retained after the first hierarchy check | 67,952 | 67,953 |
| Retained after the expression check | 62,352 | 62,353 |
| Competing sites after both general checks | 3,394 | 3,394 |
| Of these, narrower in at least one caller case | 1,234 | 1,234 |
| Of these, down to one in at least one case | 1,159 | 1,159 |
| Still open in every tested case | 2,160 | 2,160 |
| Name builders without a recovered candidate | 525 of 613 | 525 of 613 |

The [receiver study](P4_RECEIVERS.md) traces caller parameters, assignments, return values and event recipients. For 2.51, search byte **12618084** with the receiver **StaticPlatformController**. The resulting single implementation is conditional on that class. The general possibilities remain available. The same audit linked 21 complete flat keys to three additional append sites in each script. Nine per cache lack an earlier directory name.

## Review every exclusion

The exclusion report (`planning/p4-exclusions.json`) gives the ledger digest and one example of each step per script. The indexed ledger (`.local/structures/p4-exclusions.sqlite`) records source function, instruction byte, review step, receiver, operand proof, kept IDs, removed IDs and reason. Each review must account for exactly the previous candidate set. The original declaration pool is reconstructed from the stock bundle. The auditor independently checks the direct index, virtual key, class ancestry, expression receiver, both branches of conditional listener names and compatible exact payload handlers. An event-handler match remains a candidate for dispatch.

| Candidate removals by review step | 2.5 | 2.51 |
|---|---:|---:|
| Class hierarchy | 249,682 | 249,805 |
| Scoped expression type | 5,600 | 5,600 |
| Listener registration | 17,535 | 17,529 |
| Listener removal | 9,532 | 9,534 |
| Request handler | 75 | 75 |
| **Total** | **282,424** | **282,543** |

These totals count removed alternatives across 7,777 and 7,780 review steps respectively. A site may have more than one step. Scenario exclusions live with each condition or item gate. The receiver ledger (`.local/structures/p4-receivers.sqlite`) separately checks 22,462 and 22,463 caller frames and 7,187 chains per build. Its contextual exclusions never remove general possibilities from this ledger.

## Missing records, names and providers

- [Record comparisons](P4_RESOLUTION.md) account for all 715 missing links in each base cache and 57 in each expansion cache. Of 458 missing base IDs, 434 have a definition only in EP1. The remaining 24 have stored fields. Fourteen records have the same compared values as the missing Tech level. Copying one would impose an unsupported choice.
- Spelling candidates (`planning/p4-spellings.json`) cover every unnamed definition. In 2.51 with the expansion, five have an exact script literal, eleven have a matching entry in a different dictionary section and 146 have an inferred spelling. Matching all 1,810 member keys checks consistency. An ID collision can survive all these checks. The original record directory stays unchanged.
- [Physical evidence](P4_PROVIDERS.md) covers 1,412 exception IDs per version. Ten world mesh names occur in the same physical owner in 21 of 39 checked slot and owner pairs. Three missing material parents have peers with matching resource bindings and parameter names. The new expansion path suggestions explain 39 uses of 12 additional IDs. **None of the 1,412 IDs gained a direct provider.** The 12 pilot references remain release blockers. No automatic substitute was inferred.

The reader keeps the original Phase 3 follow-up (`artifacts/Gameplay.html#view=review`) available. These results do not change the pilot's release status.

## Read-only operations

Use **Open EDGEcore.cmd** for full database lookups. Saved evidence, the grid, the filters and JSON exports work without the service. The API and CLI use the same groups. IDs for resources, gameplay records and flats are decimal strings, with `depot:` on archive keys. Instruction bytes and script IDs belong to their selected build.

| Group | Query |
|---|---|
| `exit` | Four checks, all nine trials, empty-input results, 48 labelled condition-control evaluations and limits for the selected cache |
| `resolutions` / `resolution` | Search absent records with `--q` or use `--key` with a name or ID for field and class comparisons |
| `collisions` / `collision` | Search either spelling or supply a disputed flat key |
| `spellings` | Search proposed names and evidence, including inline children |
| `unmodelled` | Search condition records, missing inputs, reasons and callers |
| `receivers` | Search calls with optional `--kind open`, `new`, `context`, `local`, `native` or `constructed` |
| `receiver` / `receiverSite` | Function ID or instruction byte. A site also accepts an exact receiver class via `--kind` |
| `exclusions` / `exclusion` | Search by method, receiver, function or byte. A byte lookup returns every matching review step |
| `providers` / `provider` | Search absent gameplay assets or inspect a particular requested ID |
| `physical` | Read physical owner and embedded evidence for any ID in the wider exception set |

```powershell
python.exe -m edgedb gameplay stock251 exit --edition ep1
python.exe -m edgedb gameplay stock251 resolution --key RTDB.NewPerkLevelData
python.exe -m edgedb gameplay stock251 spellings --q BoarCarver
python.exe -m edgedb gameplay stock251 unmodelled --q "empty seat"
python.exe -m edgedb gameplay stock251 receiverSite --key 12618084 --kind StaticPlatformController
python.exe -m edgedb gameplay stock251 exclusions --q HUDManager --limit 5
python.exe -m edgedb gameplay stock251 physical --key depot:421203924168632886
```

## Verification plan controls

**T07** checks two real overloads of `inkWidget.SetMargin` in each stock build. The four-float method calls the single-margin method at byte 10,072,371 in 2.5 or 10,073,678 in 2.51. The target is native and has no script body. A separate HUD registration retains the flagged HUDManager callback and records the reason for excluding the identically named NetworkSystem callback.

**T08** exercises the actual condition visitor against an isolated graph for `A AND (B OR NOT C)`. A hand-labelled table covers all 27 combinations of true, false and missing quest facts. See [the tests](../tests/test_p4_verification.py).

## Verify the decision

Run [the ordered build](PHASE4.md) for fresh indexes. `tools/p4_exit.py --check` replays the controls with the pinned read API, asserts every labelled condition-control result and reason, compares the full condition census and rejects input changes. `tools/phase4.py --check` verifies the same receipt against all 32 underlying study hashes and compares both combined outputs. `tools/check-gameplay.cjs` checks all 47 operations in each scope, downloaded JSON, offline navigation and responsive layouts. The independent checks for the resolution, spelling, receiver, provider, predicate and exclusion studies rebuild their respective evidence or audit the source indexes.

The release boundary is static. Investigating live binding, native internals, timing, visibility or runtime fallback would require separate evidence. Neither Phase 5 nor an in-game test is part of this completion.
