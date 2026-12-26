# EDGEdb · Dialogue event routes

Open the EDGE repair reader (`artifacts/Repairs.html`) · Read the scene totals (`planning/trace-scenes.json`) · Review the source comparison (`planning/source-scenes.json`)

**Which missing scene animation IDs have an explicit dialogue connection?** Follow an entry point through the stored scene graph to a dialogue event or a persistent line on a choice node. Then check the screenplay item, the primary speaker and any additional speakers. These fields establish a possible route through the scene. They leave the scene's activation, branch choice, lip-sync requirement and playback unverified.

| Evidence | Game 2.5 | Game 2.51 |
|---|---:|---:|
| Physical scenes inspected | 8,665 | 8,667 |
| Stored screenplay references in dialogue events and choice nodes | 256,837 | 256,961 |
| Screenplay lines with at least one reference | 215,164 | 215,242 |
| Missing scene animation IDs examined | 17,314 | 17,319 |
| IDs connected to an event or persistent choice line | 14,032 | 14,037 |
| IDs with assigned lines but no event | 305 | 305 |
| IDs with no assigned line | 2,977 | 2,977 |
| Individual uses, including unmatched actor rows | 233,797 | 233,881 |

In both builds 99 IDs occur among additional speakers. All also have a primary speaker connection somewhere. Of 2,510 additional speaker fields per build, 1,260 explicitly specify `OnlyLipsync` across 29 IDs. Another 1,250 lack an explicit role. The reader keeps those unspecified, even when the same ID carries the tag on another event.

## Follow a route in 2.51

Run the following commands from the EDGEdb directory. All use the published local indexes.

```powershell
python.exe -m edgedb repairs stock251 events --kind only --limit 5
python.exe -m edgedb repairs stock251 events --key 9585669622372089370 --kind only --limit 1
python.exe -m edgedb repairs stock25 events --kind unlinked --limit 5
```

The second command opens the first of 14 tagged uses of this ID. In `mq062_06_stealth_bathroom_package.scene`, archive 10, row 3,123, the additional actor is 3. The primary speaker is 5.

1. Entry 3 at byte 19,153 points to node ID 29 in chunk 33.
2. The stored node IDs along one route are 29 → 295 → 249 → 13. The corresponding chunks are 33 → 191 → 132 → 16. At byte 46,171 the host in chunk 16 has an `events[0]` handle targeting chunk 17.
3. At byte 46,429 the dialogue event identifies screenplay item 1. The first line in the screenplay holds that ID at byte 20,830 and has string ID `5445304808934109184`.
4. The event stores `OnlyLipsync` at byte 46,461 and actor 3 at byte 46,493. This use has a direct clip match. The missing archive path and any separately mapped clip remain distinct evidence.

## Query individual uses

Loopback clients can call `GET /api/repairs?catalog=stock251&group=events&key=9585669622372089370&kind=only&limit=1`. Keep large IDs as strings. Each page includes its snapshot, generation, version, limit, offset, total and rows.

| `kind` | Without a key, count target IDs | With a key, count matching uses |
|---|---|---|
| Omitted | All examined IDs | All rows for that ID |
| `linked` | At least one event connection | Rows with an event |
| `unlinked` | No event connection | Rows with no event |
| `primary` | At least one linked primary line | Primary links |
| `additional` | At least one additional speaker | All additional speaker links |
| `only` | At least one explicitly tagged additional speaker | Only the fields carrying `OnlyLipsync` |
| `unbound` | Assigned lines and no event connection | Assigned lines without an event |
| `noLine` | No assigned line or additional link | Actor rows without an assigned line |

The listing searches target IDs and paths with `q`. With a key, the search also covers source IDs, source paths and string IDs. Pagination uses zero-based offsets and up to 100 rows per request. The tag filter runs before pagination. An ID can have mixed use rows, so the target-level classification and the filters on its individual uses answer different questions.

Each detail page includes the target's `classification`. Its `route` describes the mapping evidence. Each row's `scene` gives the source ID, path, archive, ordinal and content hash. Inspect `proof` for the following information.

- `entry`, `route` and `node` retain one path from a scene entry to a host. The first step's `at` locates the entry reference. Later steps give the stored destination ID offset in `fromChunk`. The route does not enumerate every possible path.
- `handles` connects the host to the referencing chunk. A choice node can store `customPersistentLine.id` itself, leaving this list empty.
- `event` and `line` identify the same screenplay item at two separate offsets. `role` and `roleByte` retain the explicit additional-speaker role where present. Event properties pair each captured value with its offset.
- An unbound line retains its line evidence. An unassigned actor has a null line. Both have null event, entry, route, node and handle data. A missing connection in these decoded fields leaves open other uses in opaque data or native code.

## Reproduce the check

Run `python.exe tools/trace_scenes.py --check` to compare the stored summary and every classification and use row with a replay from the local indexes. The reader checks the report generation, catalog snapshot and row counts, joins each physical scene by archive and ordinal, then loads the versioned scene record by its content hash. It validates the item, speaker and host chain for each returned event. No game process or installation scan is needed.
