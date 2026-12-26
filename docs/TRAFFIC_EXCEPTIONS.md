# Phase 3 · Traffic exceptions

Open the EDGE reader (`artifacts/TrafficExceptions.html`) · Machine summary (`planning/traffic-exceptions.json`) · Local records (`artifacts/traffic-exceptions.json`) · Traffic atlas (`artifacts/Traffic.html`)

**All 331 distance differences can be accounted for within one millimetre in each stock build.** This is a structural finding. The engine's reason for storing two lengths, its selection of spots and its treatment of missing data remain open. The reader works from disk. Source links open the local EDGEdb explorer on port 8765.

## What changed

The original test added two distances measured from opposite ends and compared their sum with the compiled parent float at +53. It succeeded directly for 61,209 of 61,540 pairs in both 2.5 and 2.51. The new test independently reads the persistent lane and its geometry. All figures below are per build.

| Contribution over 1 mm | Pairs | What the data shows |
|---|---:|---|
| Length only | 265 | The anchors meet. The persistent lane is shorter than the parent value. |
| Anchor only | 64 | The lengths agree. The two anchors fall on different parts of the lane. |
| Both | 2 | Both effects apply. |

For each pair, subtract the forward and reverse distances from the parent float. Compare the result with **parent float minus persistent length plus the 3D gap between the two first anchors**. The largest absolute remainder across all pairs is 0.28232 mm. The observed formula describes this population. A straight-line gap could underestimate distance along a curved path in other data.

* The largest difference occurs on Road 1490. The parent gives 35.750626 m and the persistent lane gives 4.795494 m. The two recorded distances sum to 4.795494 m. The anchors coincide.
* No other persistent lane sharing the same road reference anywhere in the build matches the parent value within 1 mm in any of the 267 length cases. The data does not tell us why the parent retained that value.
* The largest anchor gap is 71.178 mm. In every one of the 66 separated pairs one anchor matches the closest 3D projection of the workspot pose onto the polyline. The other matches a stored vertex. This observation does not establish the compiler's rounding rules.
* The 331 pairs represent 170 spot IDs and 209 distinct combinations of sector key, parent chunk and ID. The analysis preserves every archive copy. The two sorted multisets of IDs, sector paths, road references, parent chunks, categories and measurements match across builds. This comparison ignores archive row numbering. It does not assert that all resource bytes are identical.
* The 574 single directions cover 327 IDs. Of these directions, 114 also disagree with the parent by over 1 mm. Both vectors can be checked for all singles. No opposite direction was inferred.

## Coverage and method

1. Select all inspected stock resources whose root is `worldTrafficPersistentResource` or `worldTrafficPersistentLanePolygonResource`. Verify archive metadata, first-block digest and stamp. Five profile files contain two duplicate pairs and an empty menu profile. Three companion polygon files include the empty menu. Equal copies within one archive share a decode. Preserve both archives independently.
2. Read indexed `data.lanes` and decode the companion appendix using the layout in the local WolvenKit `ClassesExt/Appendix/worldTrafficPersistentLanePolygonResource.cs`. Bound the byte range, counts and per-lane indices. Require complete consumption and finite coordinates. Match by archive and lane index. The 31,718 base and 33,953 expansion lane rows contain 531,696 XYZ vertices and 1,063,392 XY polygon points. Recompute 466,025 cumulative lengths. The largest cumulative error is under 0.460 mm and the largest end-to-end error under 0.433 mm.
3. Use the compiled **parent** road reference at +36, width at +49, distance in the **workspot** at +0 and first vector to select exactly one archive-local lane. All 123,654 uses in 455 sector copies match. Interpolation along the lane at that distance reproduces the first vector within 0.171 mm. An independent prediction 3 m farther along, capped at the end, reproduces the second within 0.204 mm. The cap applies 8,241 times.
4. Preserve physical source, parent and ID when pairing. Verify opposite flags, reciprocal chunk pointers and exact reversal of the XYZ point sequence for every pair. Check the residual at 1 mm tolerance. The two **workspot** slots at +4 and +32 remain zero across 247,308 four-byte observations. These 989,232 bytes have no demonstrated semantic role. Workspot +36 is the global ID.

## Unresolved targets

The four Kabuki balcony references have 16 traffic records. Their compiled positions match the persistent spots within 0.004 mm and yaw within 0.000004 degrees. Their road anchors are 14.242–32.420 m lower than those positions. Neither build has a placement carrying one of these IDs. A road point cannot supply the missing placement.

The five missing workspot keys have 27 header imports and 39 bound fields. The 14 linked traffic IDs account for 28 fields. The other 11 are one additional quest-sector field for `man_stand_piss.workspot` and ten exterior-sector fields for `q105_braindance_patrol_scavenge_drone_parts.workspot`. The installed provider search found no known path sharing the missing basename. Unnamed provider contents and engine fallbacks remain unproven. No substitution was made.

## Reproduction and contract

Run from the EDGEdb root after the Phase 3 structure, sector and traffic indexes are published.

```powershell
python.exe tools/traffic_geometry.py
python.exe tools/traffic_exceptions.py
python.exe -m unittest tests.test_traffic_exceptions
node.exe tools/check-traffic-exceptions.cjs
```

The first command forces reconstruction of the geometry cache from stock archives. The second reuses a matching geometry cache or builds it if absent. Its optional `--reuse` switch also reuses measured pairs for a reader rebuild. The browser test requires Playwright with installed Chrome and checks both catalogs, the EDGE theme, downloads, filters, source parameters and layouts down to 320 px. It runs offline and does not navigate to the local server.

Version 1 has `generation`, `version`, `toleranceMetres`, `samePairMeasurements` and `catalogs` keyed by `stock25` and `stock251`. Each catalog has `snapshot` and `counts`. The public planning file adds `pairDigest` and counts by missing key. The private file exposes `pairs`, `singles`, `lanes` source manifests, `resources` with all bound fields and `kabuki` with physical uses. All distances are metres and yaw errors are degrees. Keep global IDs and road hashes as decimal strings. Pair records preserve forward and reverse source offsets, parent records, measured anchors, polyline and cumulative lengths. The reader exports an individual record in JSON or text. The generated data and embedded reader belong to the local installation.
