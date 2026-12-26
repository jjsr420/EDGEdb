# EDGEdb · Six whole-game investigations

Open the EDGE dashboard (`artifacts/Phase3.html`) · Downloadable evidence (`planning/phase3.json`) · Earlier studies (`artifacts/Investigations.html`) · World atlas (`artifacts/World.html`)

Choose **2.51** or **2.5** in the dashboard. Each build covers its 57 stock base and Phantom Liberty archives. All six studies use the same structural generation. The archive census counts physical copies, including duplicate providers, unless a row specifically counts distinct IDs or payloads. Only archives named in the [game register](../edgedb/game-builds.json) contribute to these counts.

You can read the findings, compare parents, filter records and save the selected build as JSON from disk. Run **Open EDGEcore.cmd** to inspect source objects, follow callers or export a page as text. The source links target the local explorer on port 8765. The live game is unnecessary.

The [subsequent selection investigation](SELECTION.md) verifies the four Phase 3 exit checks. It also identifies the previously unnamed equipment slot and adds a per-host test for the weighted skeletons. The results below preserve the earlier baseline. The vendor check (`planning/structure-pilot.json`) now reads the template and appearance from the two game catalogs, verifying 643 reference locations in each build.

## What changed

| Evidence | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Placements with the 1,026 disputed IDs | 38,193 | 38,173 |
| Placement IDs also found on their own nodes | 626 | 626 |
| Part components with a shared nonzero ID | 70,088 | 70,088 |
| Attachment references with a common host bone | 45,297 | 45,105 |
| Weighted names covered on previously flagged routes | 49,311 | 49,311 |
| Render chunks inspected | 720,252 | 720,624 |
| Material base fields reaching one template layout | 900,687 | 901,173 |
| Base fields with different parent copies | 8,956 | 8,958 |
| Previously discrepant traffic pairs explained within 1 mm | 331 | 331 |
| Different clip orders among 182 competing groups | 168 | 168 |

### 01 · Quest and always-loaded placements

Inspect placements (`artifacts/QuestIdentities.html`) · [Method and caveats](QUEST_IDENTITIES.md) · Per-ID evidence (`artifacts/quest-identities.json`)

Every occurrence has a known host sector. Of the 1,026 IDs, 626 match a `sourcePrefabHash` on at least one owner, 81 match a different node only and 319 have only cooked placement evidence. One ID has twelve conflicting owner values. All 5,151 and 5,153 quest sector descriptor names reproduce from their recorded quest references. Those are names for the containers. None of the disputed IDs has a proven depot path or direct provider.

### 02 · Parts, attachment slots and equipment

Inspect components (`artifacts/Phase3.html#view=components`) · [Equipment](EQUIPMENT.md) · Components JSON (`planning/component-contexts.json`)

For both versions, 31,039 of 32,408 declared part links share at least one unique nonzero component ID with the compiled appearance. Of the rest, 1,318 share no ID and 51 lack a definition package. Every one of the 70,088 shared occurrences has the same name and type on both sides. An ID is compared within the two packages, never as a universal component key.

* **Read an override.** In appearance object 454 the named target `MorphTargetSkinnedMesh7243` is absent. A single identity, `2213012886316204032`, changes to the requested `pimples__black_01`. That is one of 954 single-candidate changes. The 39,748 changes that also match the declared name are counted separately. A missing input remains missing.
* **Read a slot.** The tarot card has a `Slot5946` binding with slot `Base`. The parent template supplies bone `base` at byte 1,728 of its decoded package. Only references unresolved locally were followed into exact choices and declared part hosts. Every recorded host must supply one slot with the same nonempty bone. After local and host agreement, 5,239 and 5,623 slots respectively still need review.
* **Read an equipment parameter.** The first-person player package stores the animation parameter `renderPlane` beside slot ID `118070326407` at byte 59,776. A physical bone slot, a TweakDBID and an animation parameter are different fields. Both builds have 421 parameter entries, 396 stored slot IDs and 25 omissions. Each has 341 fields from 134 loot components. Follow the shotgun token example to see its quest container and item ID. Conditions for equipping or receiving an item are outside this evidence.

### 03 · Skeletons, pose and weights

Inspect rigs (`artifacts/Phase3.html#view=rigs`) · Route counts (`planning/rig-evidence.json`) · Spelling comparisons (`planning/rig-spellings.json`)

The reader checked 1,587 physical rigs per build, including every parent link and 184,480 bones. The deepest chain has 102 edges. Six physical fields explicitly identify a retarget source. The reader exposes the target and offset. Retarget execution remains unobserved.

For each mesh the geometry pass records the header, bone table, bind matrices and decoded buffer digest where skin data is present. The first stream must begin with a short four-component position, followed by unsigned-byte indices and matching normalized weight lanes. A checked chunk requires in-range indices for positive weights and a positive sum within one unit per lane of 255. 8,028 chunks per build fail the sum check and 694 have positive indices outside the bone table. Those chunks are withheld, including layouts that might repurpose the channels. They do not establish broken assets. The checked chunks cover 182,345,729 and 182,349,444 vertex occurrences respectively.

| Of the 59,784 flagged routes in each build | Routes |
|---|---:|
| Direct rig contains every positive-weight name | 570 |
| Rigs linked in every recorded context supply the missing names | 48,741 |
| Each host works individually through different rig IDs | 104 |
| Some hosts supply every name | 8 |
| Weighted names remain outside the linked graphs | 8,960 |
| Weight evidence incomplete | 1,401 |

The graph starts at the named binding and follows unique control and parent transform links in either direction. The shared set intersects rig IDs across hosts. The 112 context-dependent cases were then checked separately within each individual host. No case requires combining mutually exclusive hosts to get its reported individual match.

A second check compares all 398,631 outstanding name occurrences on 9,072 routes against complete parent paths and reordered tokens. The cinematic headless player mesh uses 23 fully qualified names. All 23 paths match the linked skeletons from root to leaf. A train joint reverses `connection_back` and `back_connection`. A Wyvern mesh has a case-only `base` and `Base` lead for one of 49 names. These comparisons preserve the original strict results.

The optional A-pose check applies the stored mesh matrix to the matching model-space bone translation using a row vector. Of 740,227 comparable direct bone uses, 735,823 land within 1 mm of the origin. All tested bones pass on 55,993 of 57,574 comparable routes. For the first-person legs example the linked deformation rig supplies 20 missing names and all 26 tested origins fall within 1 mm. This test cannot establish rotation, animation retargeting or deformation in play.

### 04 · Material parents, passes and visibility

Compare parents (`artifacts/Phase3.html#view=materials`) · Render evidence (`planning/render-evidence.json`) · [Missing chains](CHAIN_GAPS.md)

Compare every one of the 44 parent IDs with differing payloads. Search for `cyberware__03.mi` to see two different IDs sharing the same filename. Expand a record to compare stored values, provider rows and byte offsets. Both builds contain 2,153 direct references whose children repeat every differing parameter name. The other 6,803 and 6,805 references have differences still visible at this stage. None selects the winning archive copy. All 477 incomplete chains per build stop immediately at 135 missing IDs. The dashboard includes every missing target and its caller links.

Every stored mesh appearance was compared against render chunk counts. Of 679,004 and 679,378 appearances, 67 in each build have different counts. On routes with exact appearance selections, 17 per build were withheld from the ordinal comparison. The remaining routes expose stored mask bits, scene and shadow flags and LOD masks where present. The 791 template occurrences include 3,292 recorded passes per build. The shader view shows each stored field and offset. The existence of a discarded-stage name alone cannot prove a discard.

For omitted selections the reader distinguishes a single look, equal slot-name sequences, an unnamed look among alternatives, differing alternatives and missing providers. No default is chosen. A common sequence can still carry different appearance properties. A clear mask bit, an absent field and a live draw decision are distinct.

### 05 · Traffic geometry

Inspect traffic (`artifacts/TrafficExceptions.html`) · [Measurements](TRAFFIC_EXCEPTIONS.md) · Per-pair data (`artifacts/traffic-exceptions.json`)

Every one of 123,654 directional records per build matches one persistent lane. The two vectors reproduce at the recorded distance and three metres farther along the lane, clamped to the endpoint. For the 331 previously discrepant pairs, 265 differ by parent length, 64 by anchor position and two by both. The largest residual is below 0.283 mm. This explains the geometry. Why the parent value differs remains open. Four Kabuki IDs match persistent poses without a corresponding placement. Five workspot resources lack providers. Both additional words are zero in every record and have no confirmed interpretation.

### 06 · Animation priority

Inspect motions (`artifacts/AnimationSemantics.html`) · [Selection evidence](ANIMATION_SEMANTICS.md) · Per-pair data (`artifacts/animation-semantics.json`)

The audit covers all 622 motion and set pairs. All 182 competing groups have coexisting alternatives. Their order varies in 168 groups. All 225 override pairs have workspot priority evidence and 60 have differing values. Of 42 motions absent from local rig lists, 28 have matching gates and coordinates. The other 14 are rifle climbs with different authored sets. All 155 mismatched navigation links involve three Oda jumps. The compiled nodes carry matching names on the same rig in another set. Seven unresolved-rig sets still contain 21 animation entries. Runtime precedence remains unverified.

## Query contract

The combined JSON contains `generation`, per-study SHA-256 fingerprints, detailed file fingerprints, `catalogs.stock25` and `catalogs.stock251`. Each build includes its snapshot, six studies, parent copies, chain gaps, equipment, rig spelling comparisons and source examples. **Save JSON** exports the selected catalog. Large IDs are strings. Do not join archive rows across different snapshots.

The material inspector and `GET /api/impact` use the same query parameters as the command line. Pages contain at most 30 results. Read `nextOffset` until null. The `focus` parameter in a browser link only selects a row in the page. It is omitted from the API query.

```powershell
python.exe -m edgedb impact stock251 642026419774476157 --group attachments --chunk 40 --text
python.exe -m edgedb impact stock25 10193113560071498966 --group parts --chunk 454
python.exe -m edgedb impact stock251 1925576907472423714 --group equipment
python.exe -m edgedb impact stock251 948076956119145290 --group loot
python.exe -m edgedb impact stock251 1707357870198610305 --group bones --offset 30
python.exe -m edgedb impact stock251 3279866675148157797 --group fields
python.exe -m edgedb impact stock25 9714784765942412 --group passes --text
```

`hostEvidence` includes at most eight contexts and `skinEvidence.hostExamples` at most three. Counts reflect every recorded context. The private `.local/structures` indexes hold all rows. Use `contexts.sqlite` for host links, parts, overrides and slot answers, `equipment.sqlite` for equipment records, `geometry.sqlite` for bones, passes and render chunks, `skinning.sqlite` for route tests and `render.sqlite` for parent and layout comparisons. Compressed columns hold zlib-compressed UTF-8 JSON. Row numbers and package IDs are local to the generated index.

## Rebuild and verify

Start with the [stock structural indexes](STRUCTURES.md), [world evidence](WORLD.md), [earlier investigations](IMPACT.md) and their associated indexes. Run from the EDGEdb directory in Python 3.14 with NumPy for weight lanes. The browser checks use local Chrome and Playwright. The impact and Phase 3 checks each open a temporary loopback server on port 8765 and close it on completion.

```powershell
python.exe tools/quest_identities.py
python.exe tools/traffic_exceptions.py
python.exe tools/animation_semantics.py
python.exe tools/p3_geometry.py
python.exe tools/p3_contexts.py
python.exe tools/p3_equipment.py
python.exe tools/p3_rigs.py
python.exe tools/p3_aliases.py
python.exe tools/p3_render.py
python.exe tools/p3_chain_gaps.py
python.exe tools/check_impact.py --check
python.exe tools/investigations.py
python.exe tools/phase3.py
python.exe tools/phase3.py --check
python.exe tools/report.py
python.exe -m unittest discover -q
node.exe tools/check-impact.cjs
node.exe tools/check-phase3.cjs
node.exe tools/quest_identities_check.cjs
node.exe tools/check-traffic-exceptions.cjs
node.exe tools/check-animation-semantics.cjs
```

The full pass remains offline. Preserve the scope and limitations of each measurement when using it in another EDGEkit tool.
