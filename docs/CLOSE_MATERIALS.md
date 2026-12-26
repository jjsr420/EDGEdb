# Comparing the material inputs

In both stock builds, 43 of 44 disputed material IDs agree on the inspected material and texture inputs. Together they account for **every direct reference** to those IDs in the indexed material fields. This leaves one provider conflict with missing external textures and a separate set of 135 missing parent IDs. Archive priority and rendered output remain unverified.

| Evidence | 2.5 | 2.51 |
| --- | ---: | ---: |
| Disputed material IDs | 44 | 44 |
| Root layouts matching after decoding and normalizing imports | 44 | 44 |
| Differing import fields with equal input evidence | 71 of 74 | 71 of 74 |
| Direct parent uses covered by those agreements | 8,956 | 8,958 |
| Other covered material references | 123 | 123 |
| Child uses of missing parent IDs | 477 | 477 |

## What the comparison measures

Each disputed field in the selection study (`planning/selection-materials.json`) is located again by offset and type. The tool checks the archive stamps, rereads the first block and verifies its SHA-256 against the stock inspection. It follows local handles in encounter order, preserves repeated links and field order, and compares decoded names, enums, types, scalar bytes and resource IDs. Local imports retain their enclosing source for lookup. The tool compares their depot IDs with the corresponding external IDs, then reads the embedded object and every available external provider.

Per build this covers 355 object visits and 14,217 fields. The comparison includes the lengths and SHA-256 hashes of 121 decoded buffers totalling 39,309,248 bytes. The machine report (`planning/close-materials.json`) keeps original block hashes, source ordinals, offsets, chunk numbers, normalized hashes, buffer segments and individual comparisons under `catalogs[build].comparisons`. Shared onward external references are compared by ID. This evidence does not establish which archive wins or how a shader renders those inputs.

The unresolved material is `bullet_holes_series_metal_c.mi` (`depot:17635054185739283108`). One provider supplies diffuse, normal and roughness textures locally. The corresponding external IDs lack providers. The material index has zero direct fields pointing to this material. Other consumers may exist.

## Can children identify a missing parent?

The tool checks the owner, source and byte location of each child in the prior material study (`planning/p4-materials.json`). Among 477 uses, 434 have no indexed overrides and 30 have other parameter types or scopes. For 13 children the complete indexed override list consists of external resource references. The search compares ordered parameter names and resource IDs to children with supplied parents in the same catalog.

Only two children have matching peers. Both refer to the missing hair parent `_master__cap_afro.mi` (`depot:17145352653562455958`). Children sharing that HairProfile input use **nine different supplied parents**. All 135 missing IDs stay open. The tool records peer examples under `catalogs[build].absent` and makes no redirects.

## Reproduce offline

Run from the EDGEdb directory with the pinned selection and Phase 4 studies, local indexes and stock archives available. The first command writes the report. The second rebuilds the evidence in memory and checks the saved result.

```powershell
python.exe tools/close_materials.py
python.exe tools/close_materials.py --check
python.exe -m unittest discover -s tests -p test_close_materials.py
```
