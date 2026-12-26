> This historical phase report references local outputs under `artifacts/` and `planning/`. See the [rebuild instructions](README.md), [public handoff](HANDOFF.md), [checkpoint](CHECKPOINT.md) and [study index](docs/STUDY_INDEX.md) for the current checkout.

# EDGEdb

**Not technical? Start here → The whole database, in plain words (`artifacts/PlainGuide.html`)** — no jargon, no prior knowledge. [Same guide as text](docs/PLAIN_GUIDE.md).

**All eleven phases passed their checks: P0–P7, P9 and P10 are complete offline; one P8 question was tested by watching the game run (1 of 15 observed, 14 unobserved; the only live result). The scene-to-animation join is complete: it covers all 3,509 existing scene-referenced sets, 35,604 animation pairs and 86,659 events, with zero remaining and all four seam items closed. Selected 2.5_RedModFix and 2.51 files.**

Open all six checks (`artifacts/Evidence.html`) · [Guide](docs/EVIDENCE.md) · Machine index (`planning/evidence.json`) · Full evidence as JSON Lines (`planning/evidence.jsonl`)

**Six checks for every reference.** The stock 2.51 study covers all 27,530 resource keys, including the previously explained set. Each row preserves stored callers, naming patterns, version history, structural comparisons, selection behavior and negative evidence. The report restores 2,724 IDs where a direct actor mapping previously hid a confirmed scene revision. It also identifies 147 candidate path spellings, leaving 413 keys without a name. Exposure flags and exact providers remain independent of explanatory evidence.

[Public handoff](HANDOFF.md) · [EDGE reading edition](ROADMAP.html#worker-start) · [public handoff](HANDOFF.md) · Classification reader (`artifacts/Classifications.html`) · [Guide](docs/CLASSIFICATIONS.md) · Evidence (`planning/classifications.json`)

**Current stock 2.51 review.** All 27,530 resource IDs still lack a direct provider. The open review queue has 17,189 resources: 13,101 have only a risk signal, 4,039 have both risk and other evidence, and 49 remain unexplained (48 unowned TweakDB cache flats and one unselected parent material). Another 1,026 are retained placement metadata and count as explained, outside the open queue. These 17,189 open resources and 19 separate TweakDB IDs are listed together for both AIs. In total, 10,341 resources have an explanation without a current risk flag. Five orphan TweakDB records also remain unexplained in the separate record queue. Runtime behavior remains unverified. The later classification review updates the triage of these IDs while preserving earlier study results.

Widget dependency trace (`artifacts/WidgetDeps.html`) · [Guide](docs/TRACE_WIDGETDEPS.md) · Evidence (`planning/trace-widgetdeps.json`) · All 37 missing non-atlas widget dependencies are requested directly by typed fields in stock widget packages. They stay open and move from unexplained to priority.

Widget atlas trace (`artifacts/InkAtlas.html`) · [Guide](docs/TRACE_INKATLAS.md) · Evidence (`planning/trace-inkatlas.json`) · All 67 missing `.inkatlas` IDs are requested directly by `textureAtlas` fields in stock widget library items. They stay open and move from unexplained to priority.

Remaining gaps trace (`artifacts/RemainingTrace.html`) · [Guide](docs/TRACE_REMAINING.md) · Evidence (`planning/trace-remaining.json`) · All 165 resources and 5 records left unexplained by earlier studies are traced. 116 referenced resources move to risk / priority; 49 resources and 5 records keep the unexplained label with documented negative evidence.

Appearance field trace (`artifacts/Appearances.html`) · [Guide](docs/TRACE_APPEARANCES.md) · Evidence (`planning/trace-appearances.json`) · All 30 missing `.app` IDs have direct typed field bindings in 532 entity templates and 2 main-menu presets: 556 import slots, 534 owner templates and 915 field bindings. Six IDs have a stored caller path to an owner; 24 occur only in unreachable owners, where stored direct-field exposure is the only evidence and owner loading is unproven. All 30 move to risk / priority.

[Phase 5 exit report](docs/P5_EXIT.md) · P5 motion/event index and vendor reader (`artifacts/P5Motion.html`) · P5 behavior, effect, selector and case reader (`artifacts/P5Analysis.html`) · P5 motion index (`planning/p5-motion-index.json`) · P5 exit JSON (`planning/p5-exit.json`) · P5.1–P5.5 evidence and five scoped offline exit checks are complete within the offline scope. All P5-scope seam items are closed: `P5.1-graph-ownership` (mis-scoped), `P5.1-animset-population-coverage` (population-census: full decoded census of all 3,509 existing scene-referenced sets, 35,605 entries, 35,604 pairs, 86,659 events, 43,801 scene edges) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys absent in stock across all scene copies — 17,315 named-scene of 20,824 + 5 unnamed-only; 17,520 missing `.anims` stay an exposure summary). P5.1's smart-object index keeps 622 pairs and 3,952 event records. The [P5 × P6 animation join](docs/P6_ANIM_JOIN.md) (`planning/p6-anim-join.json`, [full decoded census](docs/P51_ANIMSET_CENSUS.md)) is complete (`seam.joinComplete = true`, zero remaining) across all 3,509 existing sets and all 35,604 pairs and 86,659 decoded events. `P6-indirect-scene-reachability` is closed with the indirect route study. Phase 5 is complete by owner direction and makes no runtime claims.

Fresh 2.51 comparison (`artifacts/FreshInstall.html`) · [Findings and replay](docs/FRESH_INSTALL.md) · JSON (`planning/fresh-install.json`)

Review repairs and open gaps (`artifacts/Repairs.html`) · [Repair guide](docs/REPAIRS.md) · Evidence for both builds (`planning/repairs.json`)

Check the game files (`artifacts/Repairs.html#study=trust`) · [Read the source audit](docs/SOURCE_AUDIT.md) · [Compare a fresh installation](docs/COMPARE_GAME_SOURCE.md)

**Game files only.** Each registered build has 57 archives and three gameplay or script caches. A new scan verifies the selected names, sizes and SHA-256 fingerprints against the [build profiles](edgedb/game-builds.json). Unlisted inputs and mods are excluded from EDGEdb. The four historical folders were copied from one installation lineage. The owner’s subsequent 2.51 reinstall matched all 60 selected files and reproduced the original gaps. Publisher file checksums remain unavailable.

The [cover controller](docs/RE_COVER.md), [facial setup](docs/RE_FACIAL.md) and [dodge effect](docs/RE_DODGES.md) traces identify distinct failure branches. No [stock content swap](docs/RE_REDIRECTS.md) redirects the twelve IDs. A stored reference alone cannot establish a live failure.

RTDB.SquadFenceBase (`artifacts/Gameplay.html#catalog=stock251&edition=ep1&view=exit&panel=1`) has 12 uses per cache, two stored Float fields and no record row. Both fields are 0.0. Compare the named alternatives and [inspect the evidence](docs/TRACE_RECORDS.md). Every one of the 24 shared record gaps has stored fields.

The 49 follow-up studies per build describe what changed after the Phase 4 acceptance checks. Every one of the 26,185 unmatched external IDs in each build now has a source chain. Open **External references** to search for an import or a source file, inspect its callers and export the evidence. Use **Condition follow-up** for the current 11 open handlers per cache. The reader also covers recovered paths, payload comparisons, speech, materials, rig weights, wind and traffic. The original phase dashboards preserve their earlier measurements.

Open the [EDGE report](REPORT.html) to compare all 122 root classes. For a specific field, double-click **Open EDGEdb.cmd**, choose a build and select **Vendor character template**. Choose **Inspect structure** to explore object names, stored fields, byte positions, variants, compiled components and referring files. **Save text** and **Save JSON** export the current page. See the illustrated example (`artifacts/structure-stock251.png`) and [structure guide](docs/STRUCTURES.md).

[Read the findings](REPORT.html) · [Open the guide](docs/USAGE.md) · [View the roadmap](ROADMAP.html) · [Review the build checkpoint](CHECKPOINT.md)

EDGEdb maps Cyberpunk 2077 resources for people and for tools across EDGEkit. Pick a resource to see what it is, which files refer to it, what it points to and what still needs investigation. Every explanation comes from the same records as the JSON response. File names and positions remain available for checking.

## Explore the results

**Open the Phase 4 dashboard (`artifacts/Gameplay.html#view=exit`)** to replay the nine equipment and status combinations and inspect the four passing checks. The [verification guide](docs/P4_EXIT.md) covers the 47 local gameplay operations, exit evidence (`planning/p4-exit.json`) and remaining limits. The base and expansion caches were each checked in both stock builds.

Follow a missing record (`artifacts/Gameplay.html#view=exit&panel=1`), compare proposed spellings (`artifacts/Gameplay.html#view=exit&panel=2`), inspect open conditions (`artifacts/Gameplay.html#view=exit&panel=3`), narrow call targets (`artifacts/Gameplay.html#view=exit&panel=4`), review exclusions (`artifacts/Gameplay.html#view=exit&panel=5`) or check missing assets (`artifacts/Gameplay.html#view=exit&panel=6`). The reader distinguishes a supported name from a supplied resource. The twelve vendor asset paths still lack stock providers.

Compare stock builds (`artifacts/Gameplay.html#view=investigate&area=10`) to find a changed character, gameplay rule, resource or function. The [new guide](docs/P4_VERSIONS.md) follows an NCPD guard whose equipment now occupies an ID previously used by its archetype data. State execution (`artifacts/Gameplay.html#view=investigate&area=11`), AI decisions (`artifacts/Gameplay.html#view=investigate&area=12`), Script paths (`artifacts/Gameplay.html#view=investigate&area=13`) and Fallback checks (`artifacts/Gameplay.html#view=investigate&area=14`) connect the changed data to possible gameplay use.

Open Player states (`artifacts/Gameplay.html#view=investigate&area=5`) to follow sprint into slide, inspect its parameter readers and trace transitions back to their source fields. Related studies cover Spatial & AI (`artifacts/Gameplay.html#view=investigate&area=6`), Call context (`artifacts/Gameplay.html#view=investigate&area=7`), Field roles and perk changes (`artifacts/Gameplay.html#view=investigate&area=8`) and Resource use (`artifacts/Gameplay.html#view=investigate&area=9`). The [field guide](docs/P4_OWNERSHIP.md) explains the scope and the remaining gaps.

Open the Phase 4 investigations (`artifacts/Gameplay.html#view=investigate`) to follow weapons, cyberware, perks, abilities, vehicle weapons, consumables and AI actions. Try a melee hit with different inputs, inspect a conditional callback, or filter missing definitions and files. The [investigations guide](docs/P4_INVESTIGATIONS.md) covers the full name dictionary, field conflicts, dispatch evidence and the earlier operations. [Version query examples](docs/P4_VERSIONS.md) cover the nine comparison operations.

Start with Gameplay and scripts (`artifacts/Gameplay.html`). Test the Kerenzikov boost system with missing, present or absent equipment and status information. Compare the base and expansion-inclusive caches in both builds. Double-click **Open EDGEdb.cmd** and select **Gameplay & scripts** for full record, script and condition searches. The Phase 3 review (`artifacts/Gameplay.html#view=review`) revisits disputed parents, equipment gaps, rigs, visibility and the twelve vendor asset paths. [Read the guide](docs/PHASE4.md) or open the JSON (`planning/phase4.json`).

Open Resource selection (`artifacts/Selection.html`). It covers material providers, equipment definitions, animation priority, rig selection and visibility. Check the results (`artifacts/Selection.html#view=exit`) to follow one changed texture to its applicable appearances. Both stock builds passed all four structural exit tests. See the [technical guide](docs/SELECTION.md), combined JSON (`planning/selection.json`) and full texture example (`artifacts/changed-texture.json`). The engine’s live choices remain untested.

Open Inside the game files (`artifacts/Phase3.html`) for six whole-game studies. Compare quest placement IDs, equipment and part inheritance, weighted bones, material parents and visibility, traffic geometry and animation priority. Each card opens supporting evidence. The [guide](docs/PHASE3.md) covers methods, remaining gaps and local API calls. Combined JSON (`planning/phase3.json`) includes both stock builds and the pinned source evidence.

The earlier Phase 3 investigations (`artifacts/Investigations.html`) cover the first four studies. Follow a traffic workspot (`artifacts/Traffic.html`), explore world resource and animation matches (`artifacts/Exceptions.html`), or start **Open EDGEdb.cmd** and choose **Material inspector**. The [impact guide](docs/IMPACT.md) traces a character choice to individual texture fields and back. The combined JSON (`planning/investigations.json`) includes the coverage, remaining exceptions, and source fingerprints.

Open the World Atlas (`artifacts/World.html`) to compare sector placements, cover, shooting spots and other compiled smart objects by build and archive. For direct jumps, start **Open EDGEdb.cmd** and follow **Source records** in a selected cell. The [world guide](docs/WORLD.md) traces a real placement to a motion clip, explains the JSON pages and lists the unresolved fields. See the machine-readable readback (`planning/world.json`).

Double-click **Open EDGEdb.cmd**. Choose Cyberpunk 2077 2.5 or 2.51 and search for **vendor appearance**. Open a missing animation in the sidebar to trace it back to the character template. Choose **Save explanation** for a portable text copy or **Technical details** for the exact ID and evidence. Press Ctrl+C in the command window when finished.

**Try a reverse search.** Select **Missing · Mantis blade facial animation**, click **Find paths** and search for `service__vendor_ma.ent`. Select the vendor template and click **Trace paths**. Two different appearance files lead to the animation. Expand **Show evidence** to check each step. Use **Continue** for more links, **Cancel** to stop a request or **Save paths** for a readable copy. The [guide](docs/USAGE.md) explains how to resume a partial search from its saved text.

[REPORT.html](REPORT.html) compares the two installations. Expand **Browse the scan by file type** or follow the vendor examples. On the machine that ran the scan, the private unmatched reference list (`artifacts/Unresolved.html`) shows each missing match, the files that mention it and differences between versions. Both pages work offline from disk. The interactive explorer uses local Python and the private catalogs. A new checkout can run the synthetic Scenario lab without a game installation.

## Current coverage

EDGEdb inspected every entry in all 57 installed stock game and expansion archives per build. Each copy counts once. The reader identified file formats, decoded the standard resource headers and read supported audio metadata.

| Stock build | Archive entries checked | Resource headers read | Header references including repeats | Unmatched external IDs |
|---|---:|---:|---:|---:|
| 2.5 | 592,631 | 467,666 | 4,112,323 | 26,185 |
| 2.51 | 592,669 | 467,695 | 4,113,596 | 26,185 |

Phase 3 links these header slots to serialized fields, handles, embedded objects and selected compiled packages. Other archive entries have container or format-specific records. Uninterpreted data has explicit byte ranges. Phase 4 adds compiled calls and explicit condition tests. Live activation and rendering still require separate evidence. The [checkpoint](CHECKPOINT.md) covers checks, exclusions and remaining work.

EdgeCharacter and EdgeNPC remain on hold. EdgeTerrain stays independent. The separate CG experiment remains paused. No city or campaign is required.

| File | Purpose |
|---|---|
| [EDGEcore.code-workspace](EDGEcore.code-workspace) | Open this project independently |
| [docs/USAGE.md](docs/USAGE.md) | Walkthrough, commands, local service and contract 0.1 |
| [ROADMAP.md](ROADMAP.md) | Work packages, milestones and dependencies |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Intended architecture and future integration |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | Acceptance plan and future release checks |
| planning/calibration.json (`planning/calibration.json`) | Current measured counts and snapshot identities |
| planning/phase2.json (`planning/phase2.json`) | Whole-catalog integrity, forward and reverse totals, and positions |
| planning/structures.json (`planning/structures.json`) | Per-build object, field, buffer and reference counts for every root class |
| planning/packages.json (`planning/packages.json`) | Entity and appearance package coverage and component identities |
| planning/media-structure.json (`planning/media-structure.json`) | Container checks and remaining opaque media bytes |
| planning/structure-pilot.json (`planning/structure-pilot.json`) | Game vendor template and appearance with 643 binding locations per build |
| planning/routes.json (`planning/routes.json`) | Verified reverse searches, late occurrences and cancellation results |
| planning/gaps.json (`planning/gaps.json`) | Unmatched ID counts by type and version, with the private report fingerprint |
| planning/baselines.json (`planning/baselines.json`) | Historical counts and source receipt fingerprints |
| planning/benchmark.json (`planning/benchmark.json`) | Small synthetic benchmark results |
| planning/trace-remaining.json (`planning/trace-remaining.json`) | Trace of the 165 remaining resources and 5 orphan records |
| planning/trace-appearances.json (`planning/trace-appearances.json`) | Owner, field-binding and reachability evidence for the 30 missing appearance files |

## Documentation maintenance

Use the EDGEkit REDnode HUD for every EDGEdb view. The explorer, comparison, unmatched list and roadmap share [hud.css](edgedb/hud.css). [type.css](edgedb/type.css) embeds the Latin WOFF2 files and their license notices from Fontsource 5.3.1. Chakra Petch is used for headings, Rajdhani for reading and JetBrains Mono for IDs and labels. The generated files work offline. Print styles use dark text on white paper.

After HUD changes, restart the local explorer and regenerate the unmatched list, atlas, comparison and roadmap in the order shown in [the guide](docs/USAGE.md). The browser checks verify the shared palette and fonts.

The Markdown files are authoritative. To rebuild the reading edition, make the `marked` 17 module available to Node 24 through local dependencies or `NODE_PATH`, then run `node tools/build-roadmap.cjs` in this directory. Run `node tools/build-roadmap.cjs --check` to test that the edition is current. Reading the generated HTML needs neither dependency.

Keep local game paths, indexes, extracted files and logs out of version control. Use synthetic fixtures for portable tests. The historical receipt names in `planning/baselines.json` allow local comparison when those original files are available.
