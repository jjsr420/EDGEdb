# EDGEdb · TweakDB gap inventory — consolidated state

**Catalog stock251 · snapshot `207aaafd…` · generation `499bcbf9…` · all four caches (stock 2.5 / 2.51 × base / EP1).**
Classifications (`planning/classifications.json`) · Field pilot (`planning/p4-flat-pilot.json`) · Live routes (`planning/p4-flat-live.json`) · Detached strata (`planning/p4-detached-fields.json`) · Repair layer (`planning/repair-record-names.json`)

This page consolidates every queue in the TweakDB gap inventory into one decision-ready
view. Every number is measured from the pinned studies; runtime behavior remains
unverified throughout. No provider was created or substituted anywhere below.

## 1 · Missing record definitions — CLOSED (24/24 explained, 0 open)

All 24 absent record definitions are explained: **19 `handled` + 5 `class`**. The live
`LootTables.cyberpsychos_reward` chain references the nine `Items.CapacityBooster*_Regina`
tiers (children defined, parents absent); the `TEST.*` group is the internal build/test
harness; `RTDB.SquadFenceBase` and the CPO enemy items are class-field and triage cases.
Both studies are wired into the classifications and re-imported to `edb_classifications`.
The 57 links to these records expose 1,276 related fields; every reference resolves empty
by construction, with no runtime claims.

## 2 · Unnamed records — 90 remain, all proposal-gated

Raw unnamed owner rows per cache: **11 / 15 / 157 / 162** (stock 2.5 base/EP1, 2.51
base/EP1). The repair layer has applied **163 names over 72 records** across editions on
three evidence tiers — compiled script literals, hash-proven family membership with
member-key and cross-edition corroboration, and inferred proposals that passed a strict
corroboration battery (56 of 146 PASS). **90 unnamed definitions remain in stock 2.51
EP1**, each still holding its inferred proposal as a proposal — nothing below the
applied evidence tiers has been forced.

*Decision this queue needs:* whether any further tier can justify the 90, or whether
they stay documented proposals. Every applied name is recoverable; the stock study
tables are never mutated.

## 3 · Loose flat fields — FULLY SIZED (81,608 in stock 2.51 EP1)

2.37% of the cache's 3,436,440 flats; orphan by construction (no owning record, 0
membership or marker hits); 99.983% carry a unique dictionary spelling. The population
splits into three measured classes:

| Class | Count | State |
|---|---:|---|
| **Detached record-prefix strata** | 4,789 | 34 template field-sets cover 2,310 of 2,532 owners (`revealOrder` ×706, `saveStatPools` ×297, `minimumReloadTime`+`weaponSwapOnAttackDelay` ×284, `statusEffectParamsPackageName` ×200, `unlockedBy` ×88, …). 110 of 111 family field names have no shipped-schema support on their owner's kind in either build; all 4,789 keys are frozen across 2.5 ↔ 2.51. |
| **No-record remainder** | 76,805 | Spellings name no record in the same cache (2,622 prefixes, led by `Character` 53,864). No stored route to execution. |
| **Unlabelled** | 14 | Values known exactly: 2 null `TweakDBID`s ("0") + 12 Bools (11 false, 1 true). Stable across caches; the 14th is a 2.51 addition. |

Cross-cutting: **393** loose keys occur as compiled-script tweak literals; **383** of
them are read inside 444 direct TweakDB flat-getter call sites in 215 classes
(439 of 444 type-agreeing; one key, `NewPerks.Intelligence_Left_Milestone_2.
preventInQueueAgain`, is read via `GetForeignKey` against an `array:CName` flat —
recorded, not resolved). Whether any of those sites executes in a game session remains
unverified.

## 4 · Missing resource providers — OPEN (17,189 of 27,530)

All 27,530 resource IDs still lack a direct provider. The open review queue holds
**17,189**: 13,101 with only a risk signal, 4,039 with risk plus other evidence, and
**49 unexplained** (48 unowned TweakDB cache flats and 1 unselected parent material).
Another 10,341 are explained without a risk flag, and 1,026 are retained placement
metadata counted as explained. Recent studies moved the 67 widget atlases, 37 widget
dependencies and 30 appearance resources to `risk`/`priority` with stored field
bindings. The 175 missing expansion resource IDs still have no physical stock provider;
the original twelve donor paths remain open.

## 5 · Where the decisions sit

1. **Resources (17,189)** — the long-war queue; study by study as before. The next
   natural slices are the largest kind families (`anims` 17,520 and `json` 5,460 kinds
   dominate the ID space).
2. **90 unnamed records** — evidence-tier decision: press for new corroboration classes
   or hold as documented proposals.
3. **Loose flats** — sized and explained; nothing further is implied. The 393
   live-by-hash keys are the only subset whose runtime reach is worth a live experiment
   under `R1` if ever needed.
4. **One recorded discrepancy** awaits an owner decision: the `GetForeignKey` vs
   `array:CName` type disagreement on `preventInQueueAgain`.

## Receipts

Records: p4-cpo-items (`planning/p4-cpo-items.json`), p4-triage-findings (`planning/p4-triage-findings.json`),
classifications (`planning/classifications.json`). Flats: p4-fields (`planning/p4-fields.json`),
p4-flat-pilot (`planning/p4-flat-pilot.json`), p4-flat-live (`planning/p4-flat-live.json`),
p4-detached-fields (`planning/p4-detached-fields.json`). Names: p4-spellings (`planning/p4-spellings.json`),
repair-record-names (`planning/repair-record-names.json`). Full test suite and all
readers/checks pass at the pinned baseline.
