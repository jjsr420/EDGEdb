# EDGEdb · Repairs and open gaps

Open the offline EDGE reader (`artifacts/Repairs.html`) · Read the combined JSON (`planning/repairs.json`) · [Original Phase 4 receipt](P4_EXIT.md)

**All eleven phases passed their scoped checks: P0–P7, P9 and P10 complete offline; P8 passed-scoped-live for one prediction only (`p8-tdb-squad-fence-base`; 1 of 15 observed, 14 unobserved; the only runtime claim).** [Scoped offline results](P5_EXIT.md) cover P5.1–P5.5 and five exit checks; all are complete within the offline scope, and all four seam items are closed with none open. `P5.1-graph-ownership` is closed as mis-scoped (`animAnimGraph` has no animset-typed property or property path); `P5.1-animset-population-coverage` is closed by the full decoded census of all 3,509 existing scene-referenced sets (35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges; [census](P51_ANIMSET_CENSUS.md)); `P5.1-scene-anims-absent-in-stock` is closed with all 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies absent in stock characterized (17,315 named-scene of 20,824 + 5 unnamed-only; [closure study](P51_CLOSURE.md)); and `P6-indirect-scene-reachability` is closed with the indirect route study ([indirect reachability](P6_INDIRECT_REACH.md)). The P5 × P6 animation-event join is complete ([join status](P6_ANIM_JOIN.md), `seam.joinComplete = true`, zero remaining): all 3,509 of 3,509 existing sets, 35,604 of 35,604 pairs and 86,659 of 86,659 decoded events join to 43,801 scene import edge rows. P5.1's smart-object index keeps 622 pairs and 3,952 event records; the 17,520 missing `.anims` stay an exposure summary and the 17,320 scene-referenced absent keys across all scene copies (17,315 named + 5 unnamed-only) stay absent negative evidence. The 49 studies per build are limited to registered game files. The labels `stock25` and `stock251` identify the selections. Both editions within a build share data. Counts of providers, identifiers, references, array entries and field uses measure different things.

## Check the installation first

Source comparison (`artifacts/Repairs.html#study=trust`) and the [source audit](SOURCE_AUDIT.md) cover the 57 game archives and three caches per build. All four original folders share one copied lineage. The later [2.51 reinstall](FRESH_INSTALL.md) matches every registered input for that build. See the [cache evidence](SOURCE_CACHES.md) for the compiled functions and edition boundaries.

## Latest investigations

| Reader | Finding | Evidence |
|---|---|---|
| Record rows and squad fences (`artifacts/Repairs.html#study=fences`) | All 24 shared IDs have fields. Both fence padding values are 0.0. | [Records](TRACE_RECORDS.md) |
| Material assignments (`artifacts/Repairs.html#study=surfaces`) | 127 parents reach assigned mesh slots and one reaches a particle system. | [Materials](TRACE_MATERIALS.md) |
| Subtitle paths and scene text (`artifacts/Repairs.html#study=text`) | 38 absent paths have all bound string IDs elsewhere in the selected locale. | [Text](TRACE_TEXT.md) |
| Dialogue event routes (`artifacts/Repairs.html#study=events`) | 3,282 missing animation IDs per build have no linked event in the inspected fields. | [Events](TRACE_SCENES.md) |
| Cover, face and dodge (`artifacts/Repairs.html#study=donor`) | All 12 game targets remain absent. | [Vendor assets](TRACE_DONOR.md) |
| Script target reductions (`artifacts/Repairs.html#study=dispatch`) | 31 more call sites have one candidate. | [Dispatch](TRACE_DISPATCH.md) |
| Video boundaries (`artifacts/Repairs.html#study=videos`) | All frame boundaries pass. Three archive digest differences remain unexplained. | [Video](TRACE_VIDEOS.md) |

## Start with an import

Open **External references**. Filter by **Mixed actor results**, expand **Inspect callers and fields** under a result, then choose **Save all source rows**. The file contains the archive index, physical row, import number, byte location, fields, full source chain, routes from selected start groups, actor mappings and clip samples. A search can match a source file as well as the missing reference. The records in Depot names, Material inputs, Placements and proxies, Gameplay resource names, Condition follow-up, Loot names and Alternate voices have their own search and JSON export. The top **Save JSON** button exports the current study and the filtered list. **Full evidence** opens the source report for that study. The local explorer also has a **Repairs & gaps** link.

An effective way to review one missing reference is to keep three separate questions in view.

1. Does this exact external depot ID have bytes in the selected build?
2. Does a stored use also name a supplied resource in a specific context?
3. Has selection of those bytes actually been observed in the game?

These scans establish the first two where evidence exists. Live selection, callbacks, animation, rendering, sound playback and save behavior remain untested.

## What changed

| Area | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Physical providers read in full (`planning/repair-payloads.json`) | 592,631 | 592,669 |
| Uncompressed bytes read | 168,565,391,545 | 168,592,870,503 |
| [Unspelled physical IDs](CLOSE_NAMES.md) | 3 of 5 remain | 9 of 15 remain |
| Unmatched import IDs (`planning/repair-refs.json`) | 26,185 | 26,185 |
| Import slots traced to fields | 41,706 | 41,701 |
| Individual field uses | 66,888 | 66,884 |
| IDs with an English provider in at least one scene and voice context | 7,341 | 7,348 |
| IDs with both matching and unmatched actor rows | 2,743 | 2,747 |
| IDs with an exact clip name on a mapped actor (`planning/close-dialogue.json`) | 7,340 | 7,348 |
| IDs reachable from six selected starting groups (`planning/close-reach.json`) | 10,003 | 9,998 |
| IDs with a full source chain (`planning/close-origins.json`) | 26,185 | 26,185 |
| [Previously partial stock files](REPAIR_STRUCTURES.md) | 51,734 | 51,741 |
| Already covered by specialist world readers | 36,387 | 36,390 |
| Additional fully typed layouts | 13,802 | 13,806 |
| Files including inferred channel offsets | 1,145 | 1,145 |
| Files with retained buffers inspected below | 400 | 400 |
| Omitted mask bits modelled from the RED4 library (`planning/repair-visuals.json`) | 978,089 | 987,278 |
| [Disputed materials with matching inspected inputs](CLOSE_MATERIALS.md) | 43 of 44 | 43 of 44 |
| [Prefab spelling candidates after follow-up](RESOLVE_WORLD.md) | 710 | 710 |
| [Open script calls without a class example](RESOLVE_SCRIPTS.md) | 1,205 | 1,205 |
| [Remaining condition handlers](CLOSE_CONDITIONS.md) | 11 base, 11 EP1 | 11 base, 11 EP1 |

### Readers, performance and files

REDbridge 0.24.0 (`planning/repair-bridge.json`) read all 57 archive indexes per build in a private process. The fresh isolated views reproduced all 1,417 and 1,427 lookup results respectively. Each session verifies its selected directory and a known hash, restricts calls to inspection and dictionary lookup and closes before returning. The shared editor connection failed its status check. The private process provides independent read access. A shared-session reconnect remains unverified.

The local editor adapter (`clients/edgedb-inspector/extension.cjs`) reads the existing loopback service. Its Node client and Python agreed on the complete inspection and reverse-reference pages of the English lip-sync map. No extension installation, global configuration change or native-editor test was performed.

The stock comparison (`planning/repair-clients.json`) loaded all 5,044,207 and 5,045,615 edges in isolated workers. It checked 169 sampled positions in both directions, through a depot-only filter and through a bounded second hop, giving 676 comparisons per build. Peak worker usage was about 399 MiB. Times describe this machine and these samples. The SQL files include inspection data that the in-memory adjacency lists omit.

Decoded payloads (`planning/repair-payloads.json`) include every archive segment in stored order. The comparison uses each provider's SHA-256 over the uncompressed concatenation plus a separate segment-length fingerprint. It compares multisets and preserves repeats. Of 553,338 shared IDs, 528,866 agree, 24,388 have different bytes at equal multiplicity and 84 have different provider counts. Another 132 occur only in 2.5 and 173 only in 2.51. These are content comparisons. They cannot decide which competing provider the game loads.

Two new paths came from the owners' own lip-sync import directories. The reconstructed scene spelling reproduces the exact depot ID and the class is a scene. Search in the explorer for `mq062_stealth_cells_audiocall.scene` or `mq062_hook_briefing_audiocall.scene`. The supplemental names carry their own origin. Neither snapshot's original names table was edited. The [additional search](CLOSE_NAMES.md) recovers two Porsche mesh paths in both builds. It also recovers a generated appearance and head entity in 2.51. The reader checks the exact depot ID before adding any supplemental name.

[Media directories](REPAIR_MEDIA.md) now include frame ranges, ICU contents, audio groups and Wwise event chains. Of 20,638 groups all match event IDs. The 181 nonzero uncorroborated numbers and 637 zero entries still lack a verified interpretation.

### External links and local alternatives

Each of the 1,991 missing archive dependency IDs is among the unmatched imports. All 6,264 dependency occurrences per build have a matching owner and flag-zero import. Flag 4 covers the other unmatched slots. Flags alone do not establish optionality. Seventeen unresolved IDs have embedded objects elsewhere, with zero same-owner matches. Eight missing IDs in 2.5 and three in 2.51 have physical providers in the opposite build.

The locale join reads both 64-bit scene arrays from `base\localization\en-us.lipmap`. It pairs each stored scene entry's voice tags and imports by array position, then joins the exact scene ID and the actor's voice tag through its lip-sync reference. Numeric IDs remain strings in exports. Missing actor links and unmatched lookups are preserved. The map supplies 7,991 / 8,002 distinct physical actor bindings. The search checks player actors as well as regular actors. Repeated identical map rows previously multiplied the line counts. The reader retains every raw tag and reference offset, counting each distinct binding once. Two mapped IDs in MQ061 and Misty cover three roles without a supplier. The 5,320 subtitle references per build remain separate. A shared leaf name, a different language and a different installation cannot satisfy an original import by themselves.

An owner-requested [public path cross-check](PUBLIC_UNSHIPPED.md) on 2026-12-21 matched 26,174 of the 26,185 missing external IDs to VanStorm's public unshipped-path table with identical paths. It is external data, not stock evidence, and changed no count. The 11 exceptions and the 2.31 result are in that guide.

The explorer enumerates multiple simple paths to 64 steps and preserves budget, time and result continuations. **shortest** in the CLI uses breadth-first traversal for one route without a hop ceiling. It may retain a predecessor per reachable node. This heavier operation is local to the CLI. Both modes keep unknown conditions distinct.

The scene history audit (`planning/repair-versions.json`) reads all 4,438 explicit before-change links in the two scene-version databases per build. An earlier scene and its lip-sync reference are retained. A comparison requires a matching voice tag in the revised scene’s English map and a second check of that scene's actual actor slot. This supplies a comparison for 9,587 / 9,591 earlier actor rows. In each build 5,630 extra import IDs have this evidence and no direct actor match. Of the 17,314 / 17,319 distinct lip-sync imports, 4,343 / 4,341 have neither a direct match nor a confirmed revised-scene comparison. Searches for **Revised scene only** show the old and new evidence side by side. A revised scene can have different dialogue, timing or animation. No redirect was applied.

### Source chains, dialogue and recorded speech

The six starting groups (`planning/close-reach.json`) are the two caches of typed gameplay resources and the supplied quest, world, sector and game files. The groups overlap. Each cache directly references three missing IDs at zero hops. A missing path from these groups leaves 16,182 / 16,187 imports to examine in a wider graph.

Full source chains (`planning/close-origins.json`) cover those imports as well. Each link follows an import, media link or a compiled package use from source to destination. Positive evidence numbers in the SQLite route identify catalog edge rows. Negative numbers identify package IDs by magnitude. The reader shows the kind and positive ID separately. Each build has 26,183 selected paths starting at a file without an incoming edge. Two more begin in a self-referencing scene, **audio_custom_store** or **mws_thenerves**. All members of a source cycle count as starts. One shortest chain is retained for each missing ID. The union of all physical providers can combine links the engine never selects together. A starting file is a property of this graph, with no implication that the game activates it.

The dialogue comparison (`planning/close-dialogue.json`) reads 8,665 / 8,667 physical scene files and 72,979 subtitle files per build. It checks 2,026,065 entries across 19 languages. An explicit speaker ID must identify one actor with a voice tag and lip-sync slot. Across 452,526 / 452,694 stored male and female clip names for missing imports, 82,173 / 82,233 match the exact mapped provider and 106,777 / 106,796 more match the revised scene. A further 1,321 / 1,374 appear only on other targets. The physical clip search can return multiple candidate rows for one name. Six assigned lines per build have an already supplied lip-sync import and are excluded.

The 5,320 missing subtitle paths have scene candidates by filename stem. This association is inferred. For one basename, `vset_mq061_loudspeaker`, all ten stored string IDs appear in other files in all 19 locales. The remaining 5,301 paths cover 1,026 cases with no stored dialogue line and 4,275 without any matching nonempty entries in that locale. The reader keeps string IDs and offsets without copying dialogue.

The speech comparison (`planning/close-audio.json`) checks every field in the 17 installed common and English voice-over maps per build. It finds a physical sound resource for 192,984 / 193,000 voice fields. Two entries in each build omit the string ID and stay unassigned. All other joins require an exact stored string ID. The helmet, holocall and rewound maps remain distinct from the primary maps.

| Physical line uses with a missing lip-sync import | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Explicit actor and both stored clip names | 226,263 | 226,347 |
| Supplied primary speech | 221,965 | 222,020 |
| Both voice fields use one resource | 162,576 | 162,603 |
| Voice fields use separate resources | 59,077 | 59,105 |
| More than one possible primary pair | 312 | 312 |
| No mapped audio | 4,298 | 4,327 |
| Neither clip name found anywhere in stock | 48,422 | 48,451 |
| Neither clip found, primary speech supplied | 44,157 | 44,157 |
| Exactly one clip name found, one shared audio file | 161,069 | 161,090 |

The line counts overlap. One missing clip name can coexist with recorded speech on both fields. For example, look up the decimal string ID `748633411227205640` in **audio**. The two fields address the same recorded file. Whether the game needs a second animation is unknown. Use **variants** to find lines for a missing resource and then **audio** to see its voice fields, target paths and offsets. In the machine-readable evidence, the variant masks use 1 for the female field and 2 for the male field. The values describe the resource fields. They do not identify the speaker’s gender.

### Alternate voice evidence

The same-scene search (`planning/close-voice.json`) tests the 1,321 / 1,374 clip requests that had matches only outside their direct and revised maps. It requires the exact clip name under the English directory for that particular scene. It then checks the actual sound referenced by the corresponding voice field for the identical voice filename prefix. Nine requests in 2.5 and eight in 2.51 meet all three conditions. The full evidence includes string IDs, original and alternative resource IDs, clip offsets and sound map entries.

- In **mq061_10_med_center_scene**, the English map sends both Trauma Team actors to `ncpd_high_m_04_jap_30.anims`, which is missing. Lines 22, 42 and 43 of the first actor have matching stored clips in `ncpd_mid_m_04_jap_40.anims`. The three audio filenames independently begin with that second voice label. No explicit line is assigned to the second actor.
- In **mq062_12_escape_yard_fight**, all three Miniboss lines match `mq062_darius.anims` and the one PrisonYard_Guard_01 line matches `mq062_ncpd_commander.anims`.
- In **misty_default**, all 58 player lines have audio on separate voice fields. Neither animation name appears for any of the 58. The missing map entry still needs a provider or proof of native handling.
- The 2.5 map supplies Aera’s animation in **mq061_07_rancho_scene**, but the scene has no explicit line assigned to actor 4. This explains the difference of one between the mapped and clip-confirmed ID totals. The actor-specific map entry is absent in 2.51, although the animation resource still exists in that build.

A total of 2,977 lip-sync IDs per build have no line assigned through an explicit unique speaker in the inspected fields. A lack of assigned lines is insufficient evidence to remove a reference. No resource substitution has been applied.

### Buffers, traffic and visibility

The 400 retained files reconcile to **2,078,280 bytes per build**. The original structural result remains available. The following rows describe a second inspection of those same files.

| Retained files | Bytes | Evidence |
|---|---:|---|
| 386 meshes, templates and cooked prefabs | 398,164 | 403 SpeedTree blocks (`planning/repair-wind.json`) each reproduce a leading 1 and 246 finite float words. The 341 distinct byte sequences share 103 distinct suffixes beginning at byte 40. The interpretation as floats is inferred. Parameter names remain unknown. |
| Three spatial traffic files | 1,679,997 | [Traffic grid](REPAIR_SPATIAL.md) ties every lane and centerline vertex to the recorded grid. Matrix semantics and five signature bytes remain open. |
| Seven short traffic tails | 93 | Five match a prefix and the 15-byte empty body. Two are zero words. |
| Four world and location tails | 26 | Both streaming worlds store four zeros. Both location files store `000000000500000000`. Meanings remain open. |

The preceding structural pass also isolated 702,978 bytes of inferred channel offsets per build. The older world-reader ledger is separate. See [traffic exceptions](TRAFFIC_EXCEPTIONS.md) for its field checks and the two persistent zero words. Slot 7 in the Konpeki control declares a local texture. No ordinary material field consumes the slot.

[World and workspots](REPAIR_WORLD.md) accounts for the 574 single directions via 82 archive-local lanes and confirms every reciprocal directed edge. Four Kabuki names reproduce their IDs without a direct placement. Five requested workspot assets remain absent. The 1,090 earlier external world exceptions per build retain their original identities. A local mesh in another package cannot be promoted to a universal provider.

Mesh and rig comparisons (`planning/repair-visuals.json`) instantiate only the named component classes in the pinned WolvenKit RED4 library. The all-bits-set mask is a **library default**. Of the 1,069,384 unspecified 2.51 slots, 987,278 receive this model, 79,359 require an extra override inheritance assumption and 2,122 have no matching mask property. A further 491 omitted and 134 explicit slots exceed the 64-bit range. The 435 unaligned slots are a different cohort. Thirteen routes have three material cycles of nine and two chunk runs of nine. Four have three cycles of seven and runs of seven, six and seven. The 121 surplus slots have no proven ordinal binding.

Each of the 44 competing material IDs has at least two distinct decoded payloads. None differs within a single archive. The active provider and 135 missing material parents remain unresolved. Of 8,973 incomplete weighted routes, 2,767 have a complete single-rig name match somewhere in stock, 42 have only one, and 13 have such a rig elsewhere in a recorded host. These comparisons require the names on every provider of a candidate rig ID. A full match leaves attachment and deformation unverified.

The [placement comparison](CLOSE_WORLD.md) tests every one of the 1,039 placement IDs. Of the original 1,026 unnamed IDs, 659 have a path candidate that reproduces the stored number. The [additional search](RESOLVE_WORLD.md) identifies 51 more candidates across 743 uses, leaving 316 without names. All 12 truck and tent conflicts are distinct levels of the same nested reference. All 155 nonzero proxy placements have a supplied proxy mesh. This leaves the original full meshes absent. Of 15 remaining mesh IDs the follow-up identifies six more across 37 slots, leaving nine unnamed.

The [material comparison](CLOSE_MATERIALS.md) checks normalized object fields, handles and 39,309,248 decoded buffer bytes per build. Of 74 differing fields, 71 agree after accounting for embedded and external scope. All 8,956 / 8,958 indexed parent uses now have matching inspected inputs. The remaining bullet-hole material has three missing external textures and no indexed direct use. The 477 uses of 135 absent parents have no unique replacement.

The indexed triangle pass (`planning/close-rigs.json`) checks 26,579 / 26,910 routes and 23,461,548 / 23,464,518 vertices. Of the 8,973 routes previously missing weighted names in each build, 1,254 are disabled or have no selected positive influence. Another 233 have full coverage after applying the stored mask. On 632 routes, other components on the same host have those names without a confirmed binding. Four exceed the mask width, and 6,850 still lack names. Even among 8,562 rechecked routes with full name coverage on every explicit branch, 8,301 retain unusual weight sums. The actual deformation remains unverified.

### Gameplay and donor controls

- [Conditions](REPAIR_CONDITIONS.md) add 109 base and 102 EP1 models. Of these, 49 require explicitly supplied conversion facts. The [follow-up](CLOSE_CONDITIONS.md) models 11 more checks per cache using explicit observations. Three of the remaining 11 have indexed callers. All 70,464 empty-input replays retain their prior results. The [start and visualizer study](RESOLVE_HANDLERS.md) identifies start sources for 83 base and 85 EP1 checks out of 87 per edition. Native policy remains unknown. Independent sibling checks settle 30 of 40 visualizer cases.
- [Script calls](REPAIR_SCRIPTS.md) add conditional template paths to 722 of the 2,160 open calls. Of those 722, 51 require an owner hypothesis. The [additional class examples](RESOLVE_SCRIPTS.md) cover 233 of the 1,438 other calls. They narrow the combined set at 81 sites including 24 with one observed implementation. Among 1,205 sites still open, 104 have typed input leads. Twenty of 525 computed-name sites have literal input paths. Native method bodies remain inaccessible to the compiled script reader.
- [Record and loot evidence](REPAIR_RECORDS.md) proposes classes for all 24 missing definitions. The 434 base-only gaps with EP1 definitions remain edition-specific. The new archive loot population has 102 keys absent from both editions. The [expanded search](CLOSE_LOOT.md) recovers 42 additional candidate names, bringing the combined count to 88 and covering 1,031 of 1,091 uses. Fourteen IDs remain unnamed. Six of the earlier 14 compiled loot targets remain unnamed. The [placement follow-up](RESOLVE_LOOT.md) links all 60 outstanding world uses to 58 placements. Four of the six compiled IDs lead to placed values with 11 different supplied item definitions. The 20 names remain open. The [earlier asset search](P4_PROVIDERS.md) still has 160 base and 175 EP1 missing gameplay resource IDs, of which 121 and 132 initially lacked names. The [gameplay resource search](CLOSE_RESOURCES.md) adds 29 exact-ID candidates covering 33 uses to each cache. That leaves 92 base and 103 EP1 IDs without a full path.
- [Animation](REPAIR_ANIMATION.md) traces Oda's wrapper into compiled activation and deactivation. Fifty groups have a consistent numeric leader on every exact-rig contest. Live arbitration is unknown. The inspected Caliburn records request only their two present slots. The seven other slots have real declarations elsewhere. The three HeavyWeapon reload targets and 32 unmet method expectations remain distinct from candidate matches.
- [Donor audit](REPAIR_PILOT.md) finds every one of the 80 cover clip names on the SMG reference rig and 17 unpaired facial entries per build. None of the 114 comparison clips matches the Kerenzikov source bytes. All twelve original requested resources remain absent. No substitute or deployment was applied.

## Queries

Run in the EDGEdb directory. Replace `stock251` with `stock25` for the earlier build. Use `--edition base` for base-cache queries.

```powershell
python.exe -m edgedb repairs stock251 overview
python.exe -m edgedb repairs stock251 study --kind spatial
python.exe -m edgedb repairs stock251 refs --kind anims --limit 5
python.exe -m edgedb repairs stock251 refs --key depot:10000071048653421945
python.exe -m edgedb repairs stock251 lipsync --kind supplied --q evelyn
python.exe -m edgedb repairs stock251 versions --kind confirmed --limit 3
python.exe -m edgedb repairs stock251 payloads --key depot:7502921276676023990
python.exe -m edgedb repairs stock251 structures --q konpeki
python.exe -m edgedb repairs stock251 handlers --kind open
python.exe -m edgedb repairs stock251 resources --q multiplayer
python.exe -m edgedb repairs stock251 reach --kind quest --limit 2
python.exe -m edgedb repairs stock251 origins --kind cycle
python.exe -m edgedb repairs stock251 dialogue --q Player --limit 3
python.exe -m edgedb repairs stock251 clips --kind direct --limit 2
python.exe -m edgedb repairs stock251 subtitles --q loudspeaker
python.exe -m edgedb repairs stock251 variants --kind shared --limit 2
python.exe -m edgedb repairs stock251 study --kind voice
python.exe -m edgedb repairs stock251 audio --key 748633411227205640
python.exe -m edgedb repairs stock251 rigs --kind "names still missing" --limit 2
python.exe -m edgedb repairs stock251 scripts --kind calls
python.exe -m edgedb repairs stock251 rig --limit 2
python.exe -m edgedb shortest stock251 depot:10000775688511553383 depot:6540746239349325455
```

Loopback clients use `GET /api/repairs?catalog=stock251&group=handlers&kind=open`. The same query parameters work for `refs`, `payloads`, `lipsync`, `versions`, `mask`, `rig`, `material`, `structures`, `scripts`, `names`, `handlers`, `resources`, `rigs`, `reach`, `origins`, `dialogue`, `clips`, `subtitles`, `audio`, `variants`, `widgets`, `provenance`, `overview` and `study`. For a repeated structure provide both `sid` and `ordinal` with the depot key. The singular `study` takes one of the study names from the overview in `kind`. The earlier `conditions` group retains the first audit. Use `handlers` for the current result. Each report stays tied to one stock snapshot.

## Rebuild and verify

Use the existing pinned Phase 4 indexes and local stock roots. Run the numbered commands in this order. The payload scan reads about 337 GB uncompressed. Its progress database resumes completed archives after verifying their input stamps and indexes. A fresh physical read requires a new isolated staging area. A report check replays the stored classifications and source pins.

1. Run `python.exe tools/repair_payloads.py`, then `repair_bridge.py`, `repair_refs.py`, `repair_versions.py` and `repair_names.py` from the same tools directory. The references command also builds the voice tables.
2. Run `repair_structures.py`, `repair_world.py`, `repair_spatial.py`, `repair_wind.py`, `repair_visuals.py` and `repair_media.py`. Preserve the existing phase indexes. Their specialist guides describe dependencies.
3. Run `repair_conditions.py`, `repair_scripts.py`, `repair_records.py`, `repair_animation.py` and `repair_pilot.py`, then `repair_clients.py` for measured times and client checks.
4. Run `close_names.py`, `close_world.py`, `close_rigs.py`, `close_materials.py`, `close_resources.py`, `close_conditions.py` and `close_loot.py` with Python from the tools directory. Then run `close_reach.py` before `close_origins.py`, and `close_dialogue.py` before `close_audio.py`. Run `close_voice.py` after both. These depend on the pinned animation set index and dialogue tables. The dialogue collector reuses already decoded content by its digest.
5. Run `resolve_widgets.py`, `resolve_calls.py`, `resolve_writes.py`, `resolve_handlers.py`, `resolve_world_names.py` and `resolve_loot.py`. Follow the [source audit](SOURCE_AUDIT.md) to verify the seven source reports. Check the seven trace studies linked above before publishing.
6. Run `python.exe tools/check_routes.py` to independently validate every stored path, its starting group, all archive and package links, and the absence of outside callers at each starting file. Then run `python.exe tools/repairs.py` followed by `python.exe tools/repairs.py --check`, `python.exe tools/check_repairs.py`, `python.exe -m unittest discover -q` and `node.exe tools/check-repairs.cjs`. After publication, run `python.exe tools/check_sources.py` to replay the installation comparison. The browser checks use the local Playwright installation with Chrome. The per-study tools accept `--check`. The bridge receipt check uses the saved responses. For a fresh dictionary run, `python.exe tools/repair_bridge.py` stages only the published RDAR headers and index tables in temporary sparse files. The game executable pathname contains a zero-byte marker required for directory detection. No game code, cache files or archive payloads are copied. The private reader supports only status and hash lookups. Its temporary view is removed at exit.

This gate is lifted. Live observation, instrumentation, mods, installation edits and normal client launch are permitted under `R1` and `R7` ([RULES.md](RULES.md)), subject to a recorded experiment boundary, pinned build, snapshot and generation, and a restore path for anything installed.
