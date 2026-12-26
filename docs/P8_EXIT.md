# Phase 8.4 — Scoped Live Observation Rollup

- Status: **`passed-scoped-live`** (`5/5` checks, `allChecksPassed: true`)
- Live session: `p8-live-7f332395ec94`
- Build: `3.0.5832351` (`2.51`), catalog `stock251`
- Snapshot: `207aaafddfd6...`, generation `499bcbf92092...`
- `runtimeClaimsMade`: `true` (strictly scoped to `p8-tdb-squad-fence-base`)
- `staticArtifactsUpgraded`: `false`

## Label Summary

| Label | Count | Denominator |
| --- | ---: | ---: |
| `observed` | `1` | `15` |
| `contradicted` | `0` | `15` |
| `unobserved` | `14` | `15` |
| `dropped` | `0` | `15` |
| `unmapped` | `0` | `15` |

## Live RAM Verification (Self-Check + Subject)

| Record | Expected Found | Live Found | Live Inner Float | Live Outer Float | Disk Float | Match |
| --- | :---: | :---: | ---: | ---: | ---: | :---: |
| `Squads.OffensiveFence` | `True` | `True` | `3.0` | `3.0` | `3.0` | `yes` |
| `Squads.DefensiveFence` | `True` | `True` | `1.0` | `1.0` | `1.0` | `yes` |
| `RTDB.SquadFenceBase` | `False` | `False` | `0.0` | `0.0` | `0.0` | `yes` |

## Exit Checks

| Check | Passed | Detail |
| --- | :---: | --- |
| `boundaryApprovedAndPinsMatch` | `yes` | P8.2 boundary approved; build, catalog, snapshot, generation, and exeSha256 match observation. |
| `liveRecordAndFloatSelfCheckPassed` | `yes` | All 3 declared records verified live in RAM (OffensiveFence=FOUND/3.0, DefensiveFence=FOUND/1.0, SquadFenceBase=ABSENT/0.0). |
| `isolationAndRecoveryVerified` | `yes` | 0 unrecorded plugins, save directory metadata unchanged, game process terminated cleanly. |
| `exhaustiveLabelsAcrossAllPredictions` | `yes` | 15 of 15 predictions assigned an exhaustive P8 label. |
| `runtimeClaimsStrictlyScoped` | `yes` | Only live-observed prediction(s) carry runtimeClaimMade=true; remaining predictions stay unobserved and static artifacts stay untouched. |

## All 15 Predictions

| # | Prediction ID | Kind | Label | Runtime Claim | Session |
| ---: | --- | --- | :---: | :---: | --- |
| 1 | `p8-tdb-squad-fence-base` | `tweakdb-lookup` | `observed` | `true` | `p8-live-7f332395ec94` |
| 2 | `p8-ui-inkatlas-sample` | `widget-texture-atlas` | `unobserved` | `false` | `—` |
| 3 | `p8-anim-cross-actor-nix` | `cross-actor-fallback` | `unobserved` | `false` | `—` |
| 4 | `p5-pilot-628304274119368619` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 5 | `p5-pilot-9562379042030747676` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 6 | `p5-pilot-15310493020661802135` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 7 | `p5-pilot-14396869189944460022` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 8 | `p5-pilot-5234299970057349709` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 9 | `p5-pilot-14461149692078288152` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 10 | `p5-pilot-9400676803404850887` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 11 | `p5-pilot-7272481915826682610` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 12 | `p5-pilot-12404702954926503449` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 13 | `p5-pilot-4167259079356792922` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 14 | `p5-pilot-5303724957586449508` | `native-missing-branch` | `unobserved` | `false` | `—` |
| 15 | `p5-pilot-13950490190573542999` | `native-missing-branch` | `unobserved` | `false` | `—` |

## Honest Scope Note

- `p8-tdb-squad-fence-base` is verified live for **both** `recordsByID` presence/absence and live IEEE-754 float values read at `*(uint64_t*)(tdb_ptr + 0x00) + valueOffset + 0x08` (read-only `PROCESS_VM_READ`, zero injection, zero game-file edits).
- The C++ typed getter was mirrored in memory rather than invoked via breakpoint/hook.
- The remaining 14 predictions (`2` high-impact hypotheses + `12` `p5-pilot-*` `native-missing-branch`) remain explicitly `unobserved`.
- Existing static P0–P7 artifacts keep `runtimeClaimsMade = false`.
