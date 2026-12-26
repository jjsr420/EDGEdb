# EDGEdb • Equipment and loot

Machine-readable counts and spelling evidence (`planning/equipment.json`) · [Offline builder](../tools/p3_equipment.py)

The compiled attachment component exposes animation parameter names and numeric slot IDs. Per build, 396 rows supply an ID and use `renderPlane`. The remaining 25 use `renderPlaneInspect` and omit the ID. Neither parameter name matched an `entSlotComponent` slot name in its own package.

| Physical records | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Attachment components | 2,133 | 2,134 |
| Animation parameters | 421 | 421 |
| Distinct slot IDs | 19 | 19 |
| IDs with a candidate spelling | 18 | 18 |
| Rows with a candidate spelling | 394 | 394 |
| Loot components across five classes | 134 | 134 |
| Loot fields and array elements | 341 | 341 |

The builder tests `AttachmentSlots.` followed by each distinct slot name in the same stock catalog. It compares CRC32 of UTF-8 bytes and the byte length in the upper word against the full stored unsigned integer. This yields 18 candidates. Three also appear as literals in the corresponding `r6/cache/final.redscripts`. These sources overlap. The remaining ID `147178870363` occurs twice per build, in `sq024_claire_truck.ent` and `panam_vehicle.ent`. Candidate spellings do not prove a TweakDB definition, an equipped item or a runtime action.

The [later equipment definition scan](SELECTION_EQUIPMENT.md) locates all 19 actual records. The remaining spelling in this earlier comparison is `AttachmentSlots.PanamVehicleTurret`. It has the entity slot `turret` and the package bone `turret_neck`.

## Inspect one package

Run `python.exe tools/p3_equipment.py` from EDGEdb after the component, package and impact indexes are built. It verifies first-segment and compiled package SHA-256 digests for every physical copy selected, then decodes each distinct package once. The public JSON retains snapshot, generation, script digest, counts, parameter pairs and candidate provenance. The local database is `.local/structures/equipment.sqlite`.

```sql
SELECT o.cat,o.sid,o.ordinal,o.k,o.chunk,o.buffer,c.obj,c.at,p.idx,
       p.paramName,p.paramAt,p.slotID,p.slotAt,p.slotMatches
FROM origin o JOIN component c USING(pid) JOIN param p USING(pid,obj)
WHERE o.cat='stock251' AND o.pid=172 AND c.obj=16
ORDER BY o.sid,o.ordinal,p.idx
```

Offsets are byte positions in the decoded compiled package. The example's index 0 stores only the CName at 59,756. Index 1 stores the ID at 59,776 and the CName at 59,784. Keep IDs as decimal text. An omitted field remains null. Join `spelling` by catalog and slot ID, retaining its source. Use `EXISTS` when counting matches so two sources cannot inflate the total. `param.candidate` tests only the corresponding animation parameter as a suffix, which yielded zero matches.

Join `loot` by package and object. Its field paths identify embedded array elements individually. TweakDBID values are decimal strings. Localization strings and loot-state fields marked `raw hex` remain undecoded. The component table retains objects with no serialized options.
