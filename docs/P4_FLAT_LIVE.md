# EDGEdb · Live routes to the unassigned flat fields

[Pilot](P4_FLATS.md) · Study report (`planning/p4-flat-live.json`) · Script index (`.local/structures/p4-scripts.sqlite`)

The [flat-field pilot](P4_FLATS.md) left one question open: whether any of the 81,608
unassigned flats can be reached at run time. This study traces the 393 candidate keys
— the loose flats whose hashes also occur as tweak literals in the compiled scripts —
to their exact call sites. Stored code evidence only; no runtime observation.

## Verdict

**383 of the 393 candidate keys are read inside direct TweakDB flat-getter call
sites.** The compiled bytecode calls `GetFloat`, `GetBool`, `GetInt`, `GetCName`,
`GetForeignKey` (and array/default variants) passing the flat's hash literal directly.
No record wiring is involved: this is live-by-hash access at the stored-code level.

| Measure | Count |
|---|---:|
| Candidate keys (loose flats with script literals) | 393 |
| Literal occurrences across both scripts | 466 |
| Occurrences inside a recorded call site | 446 |
| — inside a TweakDB flat getter (a read) | 444 |
| — inside a TweakDBID comparison | 2 |
| Occurrences with no recorded enclosing site | 20 |
| Keys covered by at least one getter read | 383 |
| Keys with no enclosing site at all | 10 |
| Distinct enclosing script classes (getter reads) | 215 |

Getter occurrence mix: `GetFloat` 333, `GetInt` 27, `GetBool` 24, `GetCName` 18,
`GetFloatArray` 15, `GetForeignKeyArray` 7, `GetForeignKey` 5, `GetVector2` 4,
`GetFloatDefault` 4, `GetCNameArray` 3, `GetStringArray` 2, `GetString` 1,
`GetIntArray` 1.

## Who reads them

The getter sites sit in 215 distinct script classes, led by
`RPGManager.GetCyberwareUpgradeCost` (16), `WeaponPositionComponent.
UpdateWeaponPositionDataFromTweakDB` (12), `BreachFinderComponent.Init` (11),
`TimeDilationFocusModeEvents.OnEnter` (10) and `PlayerPuppet.GetDamageThresholdParams`
(9). The names read like gameplay systems querying tuning constants by computed hash —
exactly the pattern that makes loose flats reachable without records.

## Getter-type agreement

439 of the 444 getter occurrences agree with the flat's stored pool type. Five
disagree, all the same key: `NewPerks.Intelligence_Left_Milestone_2.
preventInQueueAgain` is read via `GetForeignKey` while its loose flat is stored in
the `array:CName` pool. The discrepancy is recorded, not resolved; the runtime
outcome (what `GetForeignKey` returns for that flat) remains unverified.

## No recorded site

Ten keys have literal occurrences but no enclosing call site in the index: five
`Constants.CraftingSystem.*IngredientXP` and five
`IdleActions.MoveOnSplineWithCompanionParams.*Distance` flats. Their gameplay role is
obvious from the names; the call index simply has no enclosing site for those
literals. They stay a separate residual, not reads.

## Builds agree

`stock25` and `stock251` carry identical counts for all 393 keys: 466 literal rows,
the same getter distribution, the same agreement and mismatch sets.

## Queue consequence

These 393 keys (304 no-record, 89 record-prefix) are the only loose flats with a
stored route to execution. The remaining 81,215 have none in stored data. Sizing the
next step against this: explaining the 4,789 record-prefix rows, resolving the 14
unlabelled values, or closing the unreferenced remainder as documented dead weight
can now be weighed against a measured live subset. Whether any of the 444 getter
sites actually executes in a game session remains unverified.

## Method and verification

`tools/p4_flat_live.py` joins the field audit (`.local/structures/p4-fields.sqlite`)
(loose keys with `scriptUse` hits) against the compiled-script call index in
p4-scripts.sqlite (`.local/structures/p4-scripts.sqlite`): each literal's enclosing
site is classified (getter read, comparison, or no site), each getter is checked
against the flat's pool type, and enclosing classes come from the symbol table. The
report pins the script generation and per-build script shas.
[tests/test_p4_flat_live.py](../tests/test_p4_flat_live.py) pins every number above.
