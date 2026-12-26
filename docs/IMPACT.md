# Variant and material impact

Start Open EDGEcore.cmd (`Open%20EDGEdb.cmd`), choose **Material inspector** in the sidebar or open [the local inspector](http://127.0.0.1:8765/impact). The investigations dashboard (`artifacts/Investigations.html`) and preview (`artifacts/impact.png`) also work from disk. The combined JSON (`planning/investigations.json`) includes all four investigations, the direct sector mesh census and the material path checks.

The [next six studies](PHASE3.md) add **Declared parts**, **Equipment parameters**, **Loot assignments**, **Rig hierarchy** and **Shader passes**. Attachment, override, component, material and sector pages now display additional context where the corresponding indexes are present. For a fresh build follow the rebuild steps below through the material checks, then use the [full rebuild order](PHASE3.md#rebuild-and-verify) before publishing the report.

## Follow a texture into an appearance

1. Choose **Vendor template** and open `vendors_ma_vendor_ma_05`. Its stored internal name is `vendor_ma_05`. Both builds point to appearance definition 97.
2. Select `h0_010_ma_c__middle2985`. Compiled object 8 names the head mesh and requests `01_ca_pale`. **Mesh materials** opens the matching mesh appearance.
3. Slot 0 names material entry 2. The nested material starts at byte 1,269 of the decoded local buffer. Its Albedo field at byte 1,953 points to `h0_010_ma_c__middle_d01.xbm`. The selected layer also overrides Normal. Expand **Full record** to see parent layers, repeated names and source coordinates.
4. Select **Albedo** to look up the texture in reverse. A source row identifies the owning material and shows up to 16 example slots. **Components using this look** returns the mesh consumers. The **Source object** link opens the corresponding archive row in the original explorer. The browser's Back button restores your previous query.
5. Try **World placements**. The mesh with ID `1961087418045105513` has an explicit orange appearance on a destructible mesh node. **Sector uses** returns the stored field and placement count. **Cooked uses** reads the separate compiled references.

The verified example (`planning/impact-checks.json`) preserves the full route for both builds. **Save JSON** and **Save text** export the current page. Close the service with Ctrl+C.

## What was counted

Every root mesh, material instance, material template, multilayer setup, layer template, entity template, appearance resource, rig and sector in-place content file in both stock catalogs was reconciled against the structural baseline (`planning/structures.json`). The material scan also examined resources with embedded content. Physical copies count separately. The five additional private databases use about 3.82 GB together.

| Recorded evidence | 2.5 | 2.51 |
|---|---:|---:|
| Root mesh files | 107,388 | 107,390 |
| Mesh appearances including embedded meshes | 679,004 | 679,378 |
| Material entries | 927,269 | 927,749 |
| Local buffer material entries | 556,301 | 556,656 |
| Exact slot names / all slots | 3,173,767 / 3,173,828 | 3,174,672 / 3,174,733 |
| Exact template choices / all choices | 39,551 / 40,356 | 39,562 / 40,368 |
| Named component mesh choices resolved | 202,389 / 205,885 | 203,917 / 207,425 |
| Component matches for part overrides | 45,141 / 54,125 | 45,153 / 54,149 |
| Material instance parent comparisons | 421,718 | 421,870 |
| Comparisons sharing parameter names | 173,463 | 173,479 |
| Stored masks on component routes | 79,126 | 80,051 |
| All named mesh bones found on candidate rig | 99,260 / 159,044 | 99,254 / 159,038 |
| Unique attachment slot matches within a package | 90,053 | 90,084 |

The coverage report (`planning/impact.json`) keeps ambiguous, omitted and unavailable targets separate. The [sector guide](SECTOR_LOOKS.md) explains field ownership, embedded copies and appearance exceptions for every streaming sector.

- A template resolves only through one physical target and one exact definition name. A part override must match its named component in the referenced part package. The 2.51 component count includes 457,743 direct mesh references and 30,538 part override routes. Several routes can reach the same component. A matched component can have no mesh.
- A mesh name selects an exact appearance in its provider. Embedded meshes are scoped to the owning resource. When external copies share a verified content identity the reader can compare their common layout. It does not pick a runtime winner. A missing requested name receives no first-row fallback. All 61 unmatched chunk-material names per build were empty.
- The material reader distinguishes preloaded local instances, nested CR2W material buffers and external slots. An omitted entry index is treated as zero. Direct material and texture imports retain their original locations. The inheritance check compares exact parameter names to the parent instance. Distinct parent payloads remain unresolved. A repeated name indicates a potential override even if the value is unchanged.
- Rig candidates come from an exact skinning binding name in the same package or a consistent rig across all exact template callers. The name subset test checks mesh bone names against the candidate rig. It does not evaluate skin weights, rest poses or deformation. Attachment matches require an unambiguous binding and slot in the same package. References supplied by other packages can remain unresolved.

## Reading the mask results

The mask audit (`planning/impact-checks.json`) starts from every exact component and mesh appearance match. Each slot ordinal below 64 is compared with the corresponding bit of a stored 64-bit mask. An omitted mask or an ordinal outside that range remains unknown. The interpretation of that bit as a visibility control is an inference.

| Slot and route evidence | 2.5 | 2.51 |
|---|---:|---:|
| Exact routes | 202,389 | 203,917 |
| Material slots on those routes | 1,788,265 | 1,807,121 |
| Bit set | 353,967 | 358,265 |
| Bit clear | 373,911 | 379,280 |
| Unknown bit | 1,060,387 | 1,069,576 |
| Routes reaching a texture on a set or unknown bit | 189,596 | 191,099 |
| Routes reaching a multilayer mask on a set or unknown bit | 107,535 | 108,427 |
| Routes with texture paths only on clear bits | 10,848 | 10,873 |

The audit walks stored material links, multilayer setups and layer templates. It treats an exact parameter on a nearer instance as shadowing the same parameter farther up the base chain. Different parent copies interrupted at least one branch on 850 routes per build. No branch reached the 12-level safety limit. Missing links, defaults, shader logic, runtime equip state and rendering still limit the result. A texture or mask path is a potential dependency. A set bit alone cannot prove visibility.

## API and command line

The loopback server accepts `GET /api/impact?catalog=stock251&key=17550195990415026491&group=materials&name=01_ca_pale`. Keep depot IDs and unsigned masks as decimal strings. Continue with `nextOffset` until null, keeping the same build, generation and filters. A page has at most 30 rows. Optional `sid` and `ordinal` select a physical source together. `chunk` identifies the source object, or the appearance object for mesh materials. A negative material owner is an internal index for a nested or external instance. Use the file, material entry, kind and offsets for provenance.

| Group | Key and optional exact name |
|---|---|
| `choices` | Entity template and public appearance name |
| `components`, `overrides`, `attachments` | Appearance or entity and definition name |
| `materials` | Mesh or embedding file and mesh appearance |
| `fields` | Material or containing file and stored field |
| `sources` | Target texture, mask, setup, template or material and referring field |
| `users` | Mesh and requested mesh appearance |
| `skinning` | Rig and source definition name |
| `sectors`, `cooked` | Target mesh ID and optional page offset only |

```powershell
python -m edgedb impact stock251 16981794023684367237 --group choices --name vendors_ma_vendor_ma_05 --text
python -m edgedb impact stock251 6983223067121973451 --group components --chunk 97
python -m edgedb impact stock251 17550195990415026491 --group materials --name 01_ca_pale
python -m edgedb impact stock251 16647747627879665183 --group sources
python -m edgedb impact stock251 1961087418045105513 --group sectors
```

Compiled object offsets belong to the decoded package. Part override offsets belong to the source appearance first segment. Mesh slots and preloaded instances use first-segment offsets. Buffered material values use decoded local-buffer offsets. Mesh route previews show up to 16 slots. The layer view shows up to 80 fields per level. Use the paged materials and fields views for complete lists.

## Rebuild and verify

Use the published [structures](STRUCTURES.md) and [world data](WORLD.md) first. The [traffic](TRAFFIC.md), [world resolution](WORLD-RESOLUTION.md), [animation](ANIMATION.md) and [sector selection](SECTOR_LOOKS.md) guides document the other builders. Stop on any error and keep the explorer closed during publication. The two `--check` commands compare saved evidence without writing; omit `--check` only to regenerate.

```powershell
python tools/impact_components.py
python tools/impact_materials.py
python tools/impact_join.py
python tools/impact_measure.py
python tools/sector_looks.py
python tools/check_sector_looks.py --check
python tools/check_impact.py --check
python tools/investigations.py
python tools/investigations.py --check
python tools/report.py
python -m unittest discover -q
node tools/check-impact.cjs
node tools/check-investigations.cjs
```

The component pass checks every distinct compiled package digest before reading scalar names, masks and bindings. The nested material pass fails publication on any unread local material buffer. The combined report validates catalog snapshots and reconciles counts before writing the offline dashboard and JSON. The browser tests require local Chrome and Playwright. The inspector test starts and closes a temporary server on the launcher port.
