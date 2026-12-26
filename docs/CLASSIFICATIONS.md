# EDGEdb · Reading the stock 2.51 gaps

Open the EDGE reader (`artifacts/Classifications.html`) · Review queue (`artifacts/Classifications.html#review=open`) · Index (`planning/classifications.json`) · [Handoff](../HANDOFF.md)

**27,530 resource IDs still lack a direct provider.** Of these, 17,189 warrant further review under the current rules. The other 10,341 have evidence of handling, an alternative, a compiled counterpart or retained placement metadata without a risk signal in this analysis. No row establishes a live defect or guarantees safe playback.

The [fresh comparison](FRESH_INSTALL.md) matched all 60 selected stock files. Its 26,185 absent external IDs and 1,412 physical exceptions overlap by 67 IDs. That adds 1,345 physical-only cases. EDGEdb keeps the 24 gameplay record gaps separate. A missing directory entry, a missing archive provider and a missing name for an existing file are three different questions.

Explore all six checks (`artifacts/Evidence.html`) · [Guide to the evidence and replay](EVIDENCE.md) · All rows (`planning/evidence.jsonl`)

## What counts as an explanation

The goal is to explain why a reference appears and what the game does with it. A missing ID can stay missing. For each distinct use, record the following in the readable report and the supporting data.

1. **Origin.** Identify the source file or record, field and exact location. Distinguish an attempted lookup from a stored name, historical path or placement origin.
2. **Conditions.** Identify which actor, edition, language, setting or branch selects the key. If it is only metadata, show the evidence for that interpretation.
3. **Outcome.** Describe what the consumer does when the target is absent. It may select another key, return empty, skip an operation or lose content. A similar asset alone cannot establish a fallback.
4. **Limits.** Cite the supporting branch or data and separate demonstrated behavior from inference. If only some uses have an explanation, name the uses that remain open. Leave author intent unknown unless evidence establishes it. Placement origins fit retained metadata: 707 of the 1,026 numbers occur in typed `sourcePrefabHash` fields (626 on the owning node and 81 on another node), the other 319 occur only in cooked placement records, and no archive import requests the key. Runtime lookup by native or dynamic code remains unverified.

For example, a loader can skip an empty subtitle resource. That explains why loading continues. Whether a given line still appears requires separate evidence about the selected language and text. A confirmed loss of content can itself be a complete explanation of a failure.

**Keep three questions separate.** Does the exact ID exist? How much of its behavior can we explain? What could go wrong? The current review states combine evidence and risk. The open total cannot be used as a count of IDs with no explanation, and the explained state alone cannot establish complete coverage of every use. Retain risk flags and original IDs even when their behavior is understood.

## How to triage

| One review state per key | Resources | TweakDB IDs | Interpretation |
|---|---:|---:|---|
| `priority` | 13,101 | 14 | Concrete exposure with no demonstrated handling, compiled counterpart or conditional alternative |
| `mixed` | 4,039 | 0 | Risk remains alongside some other evidence. Check each use separately |
| `unexplained` | 49 | 5 | No stronger classification yet |
| `explained` | 10,341 | 5 | The available evidence supplies an explanation or retained metadata, with no current risk marker |
| **Open** | **17,189** | **19** | The first three rows combined |

**Flags overlap.** `missing` means no exact resource provider. `risk` marks a concrete exposure on 17,140 resources. The 67 missing `.inkatlas` IDs moved from `unexplained` to `priority` after [direct widget `textureAtlas` references](TRACE_INKATLAS.md) were found; they remain open. The 37 missing non-atlas widget dependencies moved in the same way after [direct typed field references](TRACE_WIDGETDEPS.md) were found. The [remaining gaps trace](TRACE_REMAINING.md) covers all 165 resources and 5 records left unexplained after those studies: 116 referenced resources move to `risk` / `priority`, while 48 unowned TweakDB cache flats, 1 unselected-only parent material and 5 orphan records keep the `unexplained` label. The [appearance field trace](TRACE_APPEARANCES.md) decodes all 30 missing `.app` owners: 556 import slots across 534 owner templates and 915 field bindings. Six IDs have a stored caller path to an owner and 24 occur only in unreachable owners; for those 24, stored direct-field exposure is the only evidence and owner loading is unproven. All 30 move to `risk` / `priority`. `conditional` marks an alternative under some conditions on 7,592. `handled` marks a modeled failure branch or handling on 5,825. `compiled` marks a supplied compiled counterpart on three. The five `class` cases have evidence of class-specific field access independent of the record directory. `metadata` marks 1,026 placement-origin IDs whose stored value is placement source metadata, not an archive import. `unexplained` is reserved for rows with no more specific evidence. The index chooses one display label in the order class, risk, compiled, conditional, handled, metadata, unexplained, missing. Do not sum overlapping flags.

RTDB.SquadFenceBase (`artifacts/Classifications.html#group=records&q=tdb%3A82487012538`) has two stored Float values of 0.0 and twelve references. Its absent directory row matters for typed getters. Direct field access has a different route. None of the proposed squad substitutions matches both values. See [record lookup](RE_RECORD_LOOKUP.md). The twelve [pilot resources](FRESH_INSTALL.md) remain release blockers even with handling evidence.

## Evidence behind each row

* [Import replay](../tools/classify_imports.py) joins 41,701 slots to 66,884 fields across 57 classes. Each ID has one checked chain, with 59,683 total hops. Positive hops identify catalog edges. Negative package identifiers require source and target to disambiguate the edge. Raw evidence (`planning/classify-imports.json`) includes the column order, archive map, roles and controls.
* [Animation](CLASSIFY_ANIMS.md) covers 17,520 IDs. An English actor mapping can cover a binding while another actor selects the absent key by index.
* [JSON](CLASSIFY_JSON.md) covers 5,460 IDs. Skipping a null subtitle or voice resource can still leave content unavailable.
* [Other imports](CLASSIFY_RESOURCES.md) cover 3,205 IDs, including textures, worlds, proxies and conditional atlas selection.
* [Widget atlas trace](TRACE_INKATLAS.md) covers all 67 missing `.inkatlas` IDs. Stock widget library items request every one through `textureAtlas` fields: 667 authored references and 512 compiled references for 61 IDs; 6 IDs occur only in authored items without a compiled buffer. The 67 IDs are `risk` / `priority` and remain open.
* [Widget dependency trace](TRACE_WIDGETDEPS.md) covers all 37 remaining missing non-atlas widget dependencies. Stock widget library items request 36 IDs through typed fields with 157 authored and 157 compiled references; one animation library occurs only in a root `animationLibraryResRef` field. The 37 IDs are `risk` / `priority` and remain open.
* [Remaining gaps trace](TRACE_REMAINING.md) covers the final 165 resources and 5 records: 116 referenced resources have stored typed field bindings and move to `risk` / `priority`; 48 unowned cache flats, 1 unselected-only parent and 5 orphan records stay `unexplained`.
* [Appearance field trace](TRACE_APPEARANCES.md) covers all 30 missing `.app` IDs: 556 import slots, 534 owner templates (532 entity templates and 2 presets), 915 field bindings and 91,927 appearance entries, of which 889 target a missing `.app` and all other entries use supplied providers.
* [Physical references](CLASSIFY_PHYSICAL.md) cover 1,400 IDs outside the original twelve. They overlap the external set. The pilot traces cover [cover behavior](RE_COVER.md), [facial setup](RE_FACIAL.md) and [dodge effects](RE_DODGES.md).

## Queries and reproduction

From the project directory with the existing local catalogs, run these read-only examples.

```powershell
python.exe -B -m edgedb classifications stock251 --review priority --limit 5 --text
python.exe -B -m edgedb classifications stock251 --flag risk --kind anims --limit 2
python.exe -B -m edgedb classifications stock251 --group records --key RTDB.SquadFenceBase --text
python.exe -B tools/classifications.py --check
```

The reader supports search, review states, flags, detail evidence, saved text and JSON. With the local server running, open `/classifications` or request `/api/classifications?catalog=stock251&review=open&limit=20`. Use `group=records` for TweakDB. Set `key` to the exact typed key for a detailed answer. The API returns `matches`, `total` and `nextOffset`. Keep numeric IDs as strings, including in JavaScript.

Schema `edgedb.classifications.1` binds `catalog`, `snapshot`, structure `generation` and eighteen SHA-256-pinned `sources` to `resources` and `records`. Each row carries its typed `key`, `group`, `kind`, `path`, `pathBasis`, `primary`, `flags`, `review`, `reason`, `studies`, `slots` and `fields`. Summary owners are examples. Use detail for evidence and the whole import trace. Record counts describe one cache where indicated. The overlay is limited to the matching stock251 snapshot. Queries against stock25 must retain their own results.

For a deeper replay use `--check` on `tools/classify_imports.py` first, then `tools/classify_anims.py`, `tools/classify_json.py`, `tools/classify_physical.py` and `tools/classify_resources.py`, then `tools/lipsync_twins.py`, `tools/trace_inkatlas.py`, `tools/trace_widgetdeps.py`, `tools/trace_appearances.py`, `tools/trace_remaining.py` and `tools/classifications.py`. This requires existing indexes, pinned evidence and, for some tools, the exact fresh inputs. Check the [team procedure](../HANDOFF.md) before shared writes. The publisher without `--check` replaces the shared index and reader. `--index-only` alone also writes. Regenerate dependent views separately and repeat the browser checks. Preserve historical phase receipts and never treat a change of input build as a repair.
