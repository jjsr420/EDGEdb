# EDGEdb · Gameplay records, scripts and conditions

Gameplay and scripts (`artifacts/Gameplay.html`) · Combined JSON (`planning/phase4.json`) · Phase 3 review (`artifacts/Gameplay.html#view=review`) · [Roadmap](../ROADMAP.html)

## Offline verification

[Phase 4 passed](P4_EXIT.md) for both stock builds in each gameplay cache. Inspect the exit report (`planning/p4-exit.json`), [record evidence](P4_RESOLUTION.md), [conditional callers](P4_RECEIVERS.md), [new condition models](P4_PREDICATES.md) and [physical exceptions](P4_PROVIDERS.md). The exit report includes 48 explicitly asserted condition controls per cache: 16 stored examples each run with true, false and unknown inputs. The combined reader validates the hashes of 32 source reports plus the exit report. The complete study inventory travels with its JSON exports.

## Earlier studies

Open the fifteen investigations (`artifacts/Gameplay.html#view=investigate`) and [technical guide](P4_INVESTIGATIONS.md). [Player states and field roles](P4_OWNERSHIP.md), [caller context](P4_CONTEXT.md), [the updated condition rules](P4_CONDITIONS.md), [missing resource consumers](P4_CONSUMERS.md) and [the perk purchase comparison](P4_PERK.md) extend the earlier gameplay and script evidence.

The version pass added [build comparison and state execution](P4_VERSIONS.md), [AI decisions](P4_DECISIONS.md), [script paths](P4_EXECUTION.md), [script differences](P4_SCRIPT_DIFF.md) and [fallback checks](P4_FALLBACKS.md). The combined JSON (`planning/phase4.json`) preserves source hashes for the original 26 studies. It embeds the gameplay-linked subset of the full archive differences (`planning/p4-depots.json`).

## Follow a real item

Open **Item trace**. The Kerenzikov boost system has two separate consequences. The equipment package adds 0.17 to its time-scale stat. A second path requires the Kerenzikov player buff. When it is present the effector can apply a status with nine stamina cost modifiers and a visual label. **Buff absent** excludes that second path. **Buff unknown** keeps it possible. **Unequipped** excludes this equip path. These controls describe the selected path under the supplied inputs. The visual candidate still needs a host.

Expand the trace to follow the 22 stored fields and the ten compiled calls. The stock spelling `Items.AdvancedKerenziovBoostSystemLegendaryPlus` is intentional. In **Script calls**, compare the unique compiled reference to `ProcessAction` with the two plausible implementations of `GetCount`. The latter survives because a derived type overrides the method and the concrete receiver is unknown.

Start **Open EDGEcore.cmd** and select **Gameplay & scripts** for the read-only local browser. Open a record to see fields in flat-directory byte order, its uses, item event packages, query membership and script literal search. A condition link opens the scenario editor. Archive references preserve every provider and jump to the main resource explorer. Some material and appearance records have no gameplay consumers. No game process is involved.

## Whole-game scope

The indexes cover both stock installations, with a base cache and an expansion-inclusive cache per installation. The two caches share records. Select a cache before drawing a conclusion. The gameplay index checks effective values in the actual cache files against the earlier equipment index, including record IDs, class hashes, flat keys, byte positions, pool numbers and array order. The two gameplay caches within a build share its stock `final.redscripts`.

| Build and cache | Records | Flat entries | Nonzero record links | Resource links | Condition records |
|---|---:|---:|---:|---:|---:|
| 2.5 base | 196,423 | 3,005,358 | 1,697,103 | 25,510 | 17,036 |
| 2.5 with Phantom Liberty | 213,586 | 3,434,633 | 2,019,258 | 28,931 | 18,154 |
| 2.51 base | 196,568 | 3,007,165 | 1,698,304 | 25,517 | 17,078 |
| 2.51 with Phantom Liberty | 213,731 | 3,436,440 | 2,020,459 | 28,938 | 18,196 |

| Stock script file | Functions | Instructions | Direct calls | Virtual calls | Multiple targets |
|---|---:|---:|---:|---:|---:|
| 2.5 | 53,875 | 1,447,191 | 230,133 | 8,978 | 3,548 |
| 2.51 | 53,875 | 1,447,598 | 230,185 | 8,979 | 3,548 |

In the 2.51 expansion cache, 57 nonzero record links have no matching definition and 289 typed resource references have no provider in the full stock inventory. Repeated references count separately. A typed TweakDB ID can name a different key space, including queries, so a missing record match alone cannot establish a broken asset. Resource matching always checks the entire 57-archive catalog, even when the selected TweakDB file is base only. The material follow-up has an explicit archive-set control.

## How to weigh the evidence

- **Schema fields** have the record's RED4 property name and a full matching TweakDB ID in the flat directory. Gameplay values are stored in deduplicated pools. An equal value cannot establish inheritance. The cache does not recover the original author's source file, assignment order or parent chain.
- **Candidate fields** use suffixes from the stock script string table and schema. The initial discovery step samples the first, middle and last ID of each class to find possible vocabulary. Every owner is then tested with that class vocabulary and the explicit dotted names in its script file. A proposed suffix must reproduce the full length and ID for at least two distinct owners in the same class and value pool in that cache. Competing matches are withheld. These names are provisional. The indexes keep the original value and every byte location.
- **Unassigned fields** retain their IDs and values. In 2.51 EP1 the initial scan left 81,608 after 3,178,284 schema fields and 176,548 candidates. The secondary scan (`planning/p4-sparse.json`) checks 3,620 names against the full set of eligible owners for sparse uses. Its proposed names are presented separately, with a comparison to types observed on other classes. A matching type can still be coincidental. These proposals never add edges or remove fields from the unassigned count.
- **Calls** have instruction offsets, signature IDs and native boundaries. A receiver-compatible virtual candidate is an alternative. Event naming patterns and names constructed at runtime are clues. The archive and TweakDB literal searches only follow direct constants.
- **Conditions** use explicit inputs. The 2.51 expansion graph has 20,897 links and 207 nodes without a supported evaluation rule after the decision pass. The preceding spatial stage had 824. For 87 cooldown checks the caller must specify whether the active or ready timer should pass. An unknown result is retained unless another operand determines the group. A complete empty list and an omitted input give different evidence. The evaluator can follow comparisons, equipment, tags, facts, difficulty, elapsed delays and boolean groups within its documented scope. Scripted code beyond those rules remains open.

## Phase 3 follow-up

Material evidence (`planning/p4-materials.json`) · [Loot and vehicles](P4_LOOT.md) · [Animation and rigs](P4_SCRIPTS.md) · [Pilot](P4_CHAIN.md)

1. The base content archives supply one copy for all 44 disputed material IDs and 8,116 base uses in each build. With both archive families enabled, 44 remain ambiguous. An explicit hypothetical preference for the expansion leaves two unresolved even then. The 477 absent parent uses involve 135 IDs per build. 193 uses name level-design kit materials. 449 have exact mesh appearance links. None has a matching physical provider, embedded name, typed gameplay reference or script resource literal in these indexes.
2. The seven missing Caliburn slots are unused by the examined stock weapon declarations. Both requested A slots exist. Eight of fourteen missing loot IDs have candidate spellings. All twenty uses still lack definitions.
3. Three Oda sprint actions carry the exact override name. Compiled calls set and clear weights. The running engine chooses the jump. Six instances of the coat mesh have a rig supplying all four missing joints. Ten crowd templates have no proven equivalent binding. Three mesh payloads account for all 435 unaligned material slots. Mismatched chunk counts make ordinal pairing unsafe.
4. The game vendor template and appearance have 643 stored reference locations in each build. Fourteen locations refer to 12 absent paths. The [vendor asset trace](TRACE_DONOR.md) examines the cover table, two facial animation sets and nine dodge effects. Matching event IDs cannot establish runtime substitution.

## Machine access

The CLI and loopback service use the same implementation. Run from EDGEdb. The default edition is `ep1`. Use `--edition base` for the base file. The general record browser returns decimal identifier strings and cache, script, generation and snapshot fingerprints. Script symbol indices and byte positions are integers local to the selected build.

```powershell
python.exe -m edgedb gameplay stock251 records --q Kerenziov --limit 10
python.exe -m edgedb gameplay stock251 record --key 202360152146
python.exe -m edgedb gameplay stock251 flat --key 239511348953
python.exe -m edgedb gameplay stock251 loose --edition base
python.exe -m edgedb gameplay stock251 resource --key depot:14783903123043989255
python.exe -m edgedb gameplay stock251 queries --q gunsmith
python.exe -m edgedb gameplay stock251 symbols --q ApplyStatusEffectEffector
python.exe -m edgedb gameplay stock251 symbol --key 127688
python.exe -m edgedb gameplay stock251 conditions --q Jackie
python.exe -m edgedb gameplay stock251 condition --key Items.JackieNuePrereq --scenario '{"equipment":{"AttachmentSlots.WeaponRight":"Items.Preset_Nue_Jackie"}}'
python.exe -m edgedb gameplay stock251 chain --scenario '{"equipment":[]}'
```

`GET /api/gameplay?catalog=stock251&edition=ep1&group=record&key=202360152146` opens the same record. Use `q` for substring searches, `kind` for an exact record class, `key` for an individual lookup and `scenario` for URL-encoded JSON. `query` takes a query ID or name from `queries`. Page with `limit` from 1 to 100 and `offset` starting at zero. A record's page controls its incoming uses. All of its own fields remain visible. Each symbol list uses the same page, with complete candidate sets for every displayed call. The complete-item control accepts equipment and status lists. Individual slot conditions accept a map from slot to item. The [condition guide](P4_CONDITIONS.md) covers all inputs.

The gameplay database (`.local/structures/p4-records.sqlite`) keeps `directory`, `owner`, `evidence`, `asset`, `provider`, `membership`, `marker` and `supplement`. Join `s` to `source` for the file and digest. Join `(s,g,i)` to `datum` in the pool database (`.local/structures/selection-equipment.sqlite`) for the actual typed value. The schema-backed `reference` table there and `supplement` here partition the record links. A supplemental link can originate in an unassigned flat. The [script](P4_SCRIPTS.md), [item and effect](P4_CHAIN.md) and [condition](P4_CONDITIONS.md) guides describe their separate indexes.

## Rebuild and verification

Keep the pinned [Phase 3 prerequisites](SELECTION.md) and private indexes. Run these commands in PowerShell with the local Playwright and marked modules on `NODE_PATH`. The script pass reads only the stock file from each game's cache. Generated databases and record-level evidence stay local.

```powershell
python.exe tools/p4_labels.py
python.exe tools/p4_records.py
python.exe tools/p4_sparse.py
python.exe tools/p4_scripts.py --build
python.exe tools/p4_dictionary.py
python.exe tools/p4_fields.py
python.exe tools/p4_gaps.py
python.exe tools/p4_dispatch.py
python.exe tools/p4_conditions.py
python.exe tools/p4_rules.py
python.exe tools/p4_domains.py
python.exe tools/p4_chain.py
python.exe tools/p4_materials.py
python.exe tools/p4_loot.py
python.exe tools/p4_motion.py
python.exe tools/p4_pilot.py
python.exe tools/p4_ownership.py
python.exe tools/p4_spatial.py
python.exe tools/p4_context.py
python.exe tools/p4_consumers.py --scan
python.exe tools/p4_consumers.py
python.exe tools/p4_perk.py
python.exe tools/p4_decisions.py
python.exe tools/p4_states.py
python.exe tools/p4_execution.py
python.exe tools/p4_script_diff.py
python.exe tools/p4_fallbacks.py
python.exe tools/p4_versions.py
python.exe tools/p4_depots.py
python.exe tools/p4_resolution.py
python.exe tools/p4_spellings.py
python.exe tools/p4_predicates.py
python.exe tools/p4_receivers.py
python.exe tools/p4_providers.py
python.exe tools/p4_exclusions.py
python.exe tools/p4_exit.py
python.exe tools/p4_exit.py --check
python.exe tools/phase4.py
python.exe tools/phase4.py --check
python.exe tools/report.py
node.exe tools/build-roadmap.cjs
node.exe tools/build-roadmap.cjs --check
python.exe -m unittest discover -q
node.exe tools/check-gameplay.cjs
node.exe tools/check-readers.cjs
```

Each of the six new study builders supports `--check`. Rebuild private provider inputs with `python.exe tools/p4_providers.py --refresh` when required. The exit verifier checks 70,464 empty scenarios, 192 condition controls and 36 item cases. The final generator rejects mismatched fingerprints, checks both call controls, replays the original 96 and two sets of 168 additional condition evaluations plus 204 decision checks, 20 equipment scenarios and 24 domain gate cases, and verifies each of the 22 sample fields in all four caches. Browser checks use a temporary loopback port and an offline window. They cover the two builds, both editions, JSON download, all 47 gameplay operations, navigation, filters and widths from 320 to 1,440 pixels.
