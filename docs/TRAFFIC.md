# Traffic workspots

Use the offline browser (`artifacts/Traffic.html`) to choose a build, search a district, ID, marking or workspot name, and select an evidence filter. The browser embeds a compact searchable record for every global ID. **Save trace JSON** exports the selection. Start **Open EDGEcore.cmd** before following links into individual objects. Preview the browser (`artifacts/traffic.png`).

## How a traffic record reaches a workspot

Search for `4204174337535352649`. On 2.51, archive 5, row 755, traffic object 44, a stored handle points to compiled object 45. The 64-bit word 36 bytes into its payload matches the global node ID of a persistent AI spot and the named Northside reference `wat_nid_ws_wnid_06_03`. The two physical placements both point through `worldAISpotNode.spot` to `AIActionSpot.resource`, which imports `generic__stand_ground__stand_around__02.workspot`. Both placements have the same pose. Neither archive copy has been selected as the active one.

```powershell
python -m edgedb world stock251 135722822365033677 --sid 5 --ordinal 755 --group tails --chunk 45
python -m edgedb world stock251 7048892758527368216 --sid 5 --ordinal 39713 --group nodes --chunk 1 --text
```

The prior viewer labeled the final four workspot floats in placement order. Cross-checking actual records corrects that interpretation. The compiled 76-byte object stores quaternion components in R, I, J, K order. The placement buffer stores I, J, K, R. Reordering yields exact component and position agreement in all 61,963 physical placement matches in 2.5 and all 61,961 in 2.51. The stored bytes remain unchanged.

## Checks on both builds

- Every sector was included, 47,987 in 2.5 and 47,988 in 2.51. In each build, 455 sectors have 123,654 compiled uses. Every use has one parent. Each of 31,548 distinct IDs matches a named sector reference and one persistent AI spot. The largest discrepancy between the compiled position and fixed-point persistent position was below 0.014 mm. The conversion divides signed components by 131,072 using the local WolvenKit FixedPoint definition.
- Of those IDs, 31,544 have placements carrying the same ID. The four remaining references are the Kabuki balcony names `wat_kab_ws_wk_01_balcony` and its numbered variants 001–003. A second search checked all sector placement bounds and the coordinates of placements within overlapping sectors. No placement lies within 1 cm of any of the four persistent positions.
- The 339 distinct workspot resources include 334 with stock providers. The remaining five names occur in 28 fields for 14 global IDs. Use **Missing workspot resource** to inspect them. The same global ID never led to differing workspot IDs across matched copies. The ordered fingerprint of ID, unique reference names, resource IDs, markings and compiled pose is identical across versions. This comparison leaves physical archive locations out.
- For 61,540 pairs sharing a sector, parent object and spot ID, parent records agree on all checked fields except the flag at byte 48, which switches from zero to one. For 61,209 pairs, the two leading floats sum to the parent float at byte 53 within 0.001. A directional distance along the path is a plausible interpretation. Another 331 pairs exceed the tolerance, by up to about 30.96. The other 574 compiled uses have a single direction under that parent. The actual game traversal rules and choice of path remain unknown.
- Of the previous 2,457,837 unresolved workspot bytes per build, the word at 36 accounts for 989,232 bytes. The candidate distance at zero contributes 479,373 additional bytes after removing the 15,243 bytes already included in the generic scan. The two words at offsets 4 and 32 always equal zero and still account for 989,232 unexplained bytes. The old coverage reports remain as the original baseline.

## Data and reproduction

The machine summary (`planning/traffic-analysis.json`) contains generation, snapshot, coverage, exception IDs, missing names and examples. Expanded examples (`artifacts/traffic-analysis.json`), stock 2.5 traces (`artifacts/traffic-stock25.jsonl`) and stock 2.51 traces (`artifacts/traffic-stock251.jsonl`) stay local. Each JSONL line preserves one global node ID as a string, its persistent source, named references, placements and compiled uses. The `traffic` block on world pages adds the same links. Reverse links on placements and persistent rows enumerate compiled uses. Large IDs are decimal strings. Coordinates use the conventions in [the world guide](WORLD.md).

After rebuilding the world indexes, use the following commands. The renderer uses a local Chrome or Edge browser with Deflate decompression. The Python build requires no new packages.

```powershell
python tools/traffic_analysis.py
python -m unittest tests.test_traffic -q
node tools/check-traffic.cjs
```

To refresh only the display after changing HUD styles run `python tools/traffic_view.py --render`. The private database and trace files are excluded from version control.
