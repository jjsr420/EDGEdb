# EDGEdb • Equipment selection

Open the offline reader (`artifacts/EquipmentSelection.html`) · Coverage and cache digests (`planning/selection-equipment.json`) · Local SQLite evidence (`.local/structures/selection-equipment.sqlite`)

## What changed

All **19 compiled attachment slot IDs** have actual `AttachmentSlot` records in each of the four stock caches. The previously unnamed `147178870363` has the dictionary spelling `AttachmentSlots.PanamVehicleTurret`. Its stored `entitySlotName` is `turret`. The two compiled packages each contain a slot of that name on `turret_neck`. This explains why reconstructing the path from the slot suffix missed this ID.

Per build, 389 of 396 compiled parameter rows with IDs now match exactly one slot in the same package. The earlier animation parameter test matched zero. Seven uses still lack a local slot. All seven belong to `base\vehicles\sport\v_sport1_rayfield_caliburn__basic_01.ent`, which declares left and right weapon A slots. These omissions concern additional weapon and missile positions. The physical package may rely on surrounding context. Twenty-five `renderPlaneInspect` rows omit the ID entirely.

The 141 compiled loot fields with TweakDBIDs identify 111 base records and 121 EP1 records when counting uses. Within the EP1 cache, 12 item uses and eight query uses have no matching record, across 14 distinct numbers. The 30 matched query uses can be followed to stored result lists. The reader preserves alternatives, conditions and physical occurrences.

## Coverage by independent stock cache

| Evidence | 2.5 base | 2.5 EP1 | 2.51 base | 2.51 EP1 |
|---|---:|---:|---:|---:|
| Records | 196,423 | 213,586 | 196,568 | 213,731 |
| Item records including subtypes | 8,579 | 10,203 | 8,580 | 10,204 |
| Attachment slots | 302 | 302 | 302 | 302 |
| Loot tables | 2,765 | 3,105 | 2,765 | 3,105 |
| Characters including subtypes | 4,914 | 6,762 | 4,921 | 6,769 |
| Characters with equipment paths | 3,796 | 5,273 | 3,803 | 5,280 |
| Equipment paths | 28,440 | 40,475 | 28,454 | 40,489 |
| Paths through a weighted pool | 26,508 | 38,092 | 26,508 | 38,092 |
| Paths with explicit equip or unequip conditions | 13,771 | 20,923 | 13,778 | 20,930 |
| Flat directory entries | 3,005,358 | 3,434,633 | 3,007,165 | 3,436,440 |
| Flat entries without a verified record field | 293,488 | 257,804 | 293,840 | 258,156 |

Choose one cache in the reader. The two files overlap and should be interpreted separately. Summary `catalogs[cat].counts` reports the EP1 cache. `editions.base` and `editions.ep1` expose each complete file. All 22 typed pools were read for every file. The decoder checks exact value boundaries, field indexes and record, query and tag section lengths. Each cache has 459 queries. All record type hashes mapped to the local RED4 schema. The dictionary lacks names for 162 of 213,731 records in stock 2.51 EP1. Numeric IDs still allow field recovery.

## Follow a real equipment path

Open the Valentino example (`artifacts/EquipmentSelection.html#catalog=stock251&edition=ep1&key=169113958732`). One primary option reaches `Items.Preset_Nue_Pimp_Left_Hand_2` and `AttachmentSlots.WeaponLeft`. The pool entry stores minimum level 17 and weight 30. Its equip condition points to `WeaponConditions.BaseRangedPrimaryWeaponEquipCondition`. A weight is a relative input. The record alone cannot establish a final probability, condition result, or displayed item.

All enumerated equipment paths terminate on an existing item record and an attachment slot. The traversal preserves primary and secondary group order, repeated members, each pool index, entry index, member index, optional body slot and both condition lists. A direct `defaultEquipment` item on `TEST.corpo_handgun` bypasses groups and gets its own path. Characters without these declarations stay available for inspection.

## Reading the evidence

The local database stores one `source` row per file, keyed by `s`. Always include `s` in joins. `definition` contains every record with byte offset, type hash, matched dictionary name when known and a UTF-8 JSON field array. Each field is `[property, flatID, directoryOffset, poolGroup, valueIndex]`. Match the last two positions to `datum.g` and `datum.i` and use `pool.kind` for the type. The value offset and byte length include the array length prefix where applicable. Resource paths and TweakDBID values are kept as decimal text inside value JSON.

`reference` stores nonzero typed record links and original array indexes. `query` and `tag` retain the additional sections. `unbound` stores every directory entry that did not match a schema-derived field, including the value pointer and source offset. `compiled` keeps physical attribution by catalog, package, object, field and package-relative byte. `slotCheck` records same-package slot matches including bone and offset. `route` retains complete path alternatives and the condition arrays as JSON.

```sql
SELECT src.cat, src.edition, actor.name, path.field, item.name, slot.name,
       path.minLevel, path.weight, path.condition, path.unequip
FROM route AS path
JOIN source AS src USING (s)
JOIN definition AS actor ON actor.s = path.s AND actor.k = path.actor
JOIN definition AS item ON item.s = path.s AND item.k = path.item
JOIN definition AS slot ON slot.s = path.s AND slot.k = path.slot
WHERE src.cat = 'stock251' AND src.edition = 'ep1'
  AND path.actor = 169113958732
ORDER BY path.field, path.grpIndex, path.poolIndex, path.choiceIndex
```

The reader exposes selection families and linked condition records. Its reverse list is scoped to these records. The database covers the entire record directory and schema-matched links. Stock 2.51 EP1 has 30 nonzero typed links without a record in this file. Unmatched links, unnamed records and unattached fields are separate counts. The cache does not prove source inheritance, script execution, actual equipment or runtime rendering.

## Rebuild locally

The existing EDGEdb catalogs, compiled component and equipment indexes, game cache files, PowerShell 7 with .NET 10 and pinned local WolvenKit assemblies are required. No external name service is used. The PowerShell helper reads the schema and record type table from the pinned RED4 library. The Python reader checks the pinned Common assembly and reads its compressed name resource, verifying spellings by CRC32 and string length. Record field IDs are generated by extending the record's CRC and length with each schema property.

```powershell
python.exe tools/selection_equipment.py
python.exe -m unittest tests.test_selection_equipment
node.exe tools/selection_equipment_check.cjs
```

Staged switches are `--build`, `--analyze`, `--bundles` and `--render`. Keep all four `EquipmentSelection-*.js` bundles beside the HTML page. Chrome reads them from disk. Explorer links use the local service on port 8765. The Playwright check covers both builds and both files, search, pagination, export, the shared EDGE theme and narrow layouts.
