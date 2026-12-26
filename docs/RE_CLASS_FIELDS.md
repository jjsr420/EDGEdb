# EDGEdb · What a class name under RTDB can tell us

Fresh class evidence (`planning/re-class-fields.json`) · Fresh record comparison (`planning/fresh-records.json`) · [Squad fence walkthrough](TRACE_RECORDS.md) · [Rebuild tool](../tools/re_class_fields.py)

**The game stores a large set of class fields without corresponding record rows.** In both 2.51 gameplay caches, 933 of 940 class names without a row in the earlier dictionary study have at least one typed field supported by a compiled getter. Every one of the 933 has at least one field whose storage type agrees with the getter after mapping references. The other seven classes have no fields declared in the schema used here.

These 940 names are a search population. They are not 940 unresolved requests. Of the 24 IDs actually requested and absent from both record tables, five are in this population. The other 19 use different prefixes.

## Direct evidence in compiled scripts

There are six direct calls to TweakDBInterface in the 2.51 script index with four distinct RTDB field literals. In both fresh caches the literal keys exist in the flat table and the stored types agree with the calls. Neither RTDB.Vendor nor RTDB.MappinUIPreventionSettings has a record row.

| Stored literal | Direct method | Calls |
|---|---|---:|
| RTDB.Vendor.customerFilterTags | GetCNameArray | 2 |
| RTDB.MappinUIPreventionSettings.preventionDetectionThresholdForVisionCone | GetFloatDefault | 2 |
| RTDB.MappinUIPreventionSettings.preventionMappinMaxDistance | GetFloatDefault | 1 |
| RTDB.MappinUIPreventionSettings.preventionVehicleMappinMaxDistance | GetFloatDefault | 1 |

The inventory UI uses the vendor key. Minimap controllers use the prevention settings. The six static sites are shared by both editions because both use the same compiled script bundle. The JSON contains the caller, symbol ID, call and literal offsets, target declaration and cache offsets under each edition's scriptSites. None of these calls uses SquadFenceBase. They demonstrate explicit reads of other class fields. They leave the native lookup of a missing record ID unresolved.

## Field groups and named records

| Search within the 940 unlisted dictionary names | Base | Expansion-inclusive |
|---|---:|---:|
| Class groups with supported fields | 933 | 933 |
| Groups with every declared field accounted for and at least one declaration | 916 | 916 |
| Classes with a named record of the same concrete class | 829 | 832 |
| Classes with a typed field in common with a named record | 826 | 829 |
| Classes sharing at least one value entry with a named record | 673 | 676 |
| Classes with a named record sharing every compared entry | 179 | 177 |
| Of those, classes with at least two compared entries | 143 | 141 |
| Named records sharing every compared entry | 1,865 | 1,945 |

A shared entry requires the same field suffix, typed value pool and item index within one cache. The tool recomputes the full key for each class field and for each corresponding field on the named record. A complete match covers all supported fields on this class prefix. The named record can have additional fields. Value reuse can also arise through deduplication. Neither a full match nor a common zero value proves inheritance.

## Controls from the expansion-inclusive cache

| RTDB class | Fields | Named records of the same class | Best count of shared entries | Complete matches |
|---|---:|---:|---:|---:|
| SquadBase | 9 | 25 | 9 | 1 |
| SquadFenceBase | 2 | 2 | 0 | 0 |
| SquadBackyardBase | 2 | 1 | 1 | 0 |
| CrowdSlotMovementSettingsBase | 50 | 27 | 44 | 0 |
| VehicleFlatTireSimParams | 4 | 8 | 3 | 0 |
| NewPerkLevelData | 6 | 236 | 6 | 14 |

Squads.DefaultSquad matches all nine SquadBase fields. Both listed fences have the same two Float fields as the fence class, but neither shares either value entry. The fresh cache stores inner and outer padding of 0.0 each for the class, 1.0 each for the defensive fence and 3.0 each for the offensive fence. Both named fences tie. Substituting either would change both values.

NewPerkLevelData illustrates a different ambiguity. Fourteen named records share all six entries. Those matches do not identify a unique replacement. One of its six field names, onBuyDataPackage, is supported by compiled getter and numeric key evidence even though the field dictionary omits it. The cache confirms the key and storage type. The original spelling remains a proposal.

## Where the counts change

The record-name dictionary contains 960 RTDB labels. Twenty are listed inline records. Expanding the search to all 992 compiled record classes adds 32 names absent from that dictionary section. All 32 have a supported field group. Across the full 972 unlisted class prefixes, **965 have fields** and seven have none confirmed. In base, 695 classes share at least one entry with a named record and 180 have a complete match. In the expansion cache those counts are 698 and 178.

The seven unconfirmed names are AIRecord, AISubAction, AISubActionBlockData, AISubActionFail, CPOItemCategoryBase, NPCEquipmentGroupEntry and SearchFilterMaskTypeCondition. Three of these have named concrete records. Empty field coverage alone cannot establish that a class is unused.

The tool tests 7,156 schema suffixes for the original 940 prefixes. Of these, 7,139 have a supported key, four have no key and 13 collide with another field spelling. An additional 17 fields have a matching registered class getter and a stored key outside those schema declarations. That brings the supported total back to 7,156. The equality of the two totals is coincidental.

- **Four absent keys.** Three ticket subclasses lack stdDevStarsTrash. GameplayLogicPackage lacks prereq and has a key for prereqRecord supported by a compiled getter.
- **Thirteen collisions.** Twelve alternate names agree with another record's schema and one is a proposed spelling. Both candidate strings produce the same numeric field ID in each case. These rows are retained under unconfirmed and excluded from comparisons.
- **Type checks.** All 7,156 fields in the original population have compiled getter names. Storage and return types agree for 7,088 after mapping references. The remaining 68 have gamedataLocKeyWrapper storage and CName getters. They remain separate from verified type matches. Across the expanded set, 7,375 of 7,445 agree, leaving 70 of those same type differences.

## Replay and limits

Run from the EDGEdb root after verifying the fresh cache comparison.

~~~powershell
python.exe -B tools/re_class_fields.py "D:\Games\Comparison251" --check
~~~

The tool reads the two fresh caches, verifies both SHA-256 digests against the pinned 2.51 profile and fresh comparison, and checks every record key, record offset and concrete class hash against the selected catalog. It reuses local script, dictionary, schema and competing-name evidence. No game launch or installation write is involved.

The JSON separates counts for 940 unlisted dictionary prefixes, additional for 32 prefixes outside that name section, allAbsent for their union and listedInline for the inline controls. Each class row includes the compiled symbol, matching flat keys, pool numbers, offsets, absent suffixes, conflicting labels and member comparisons. Best examples represent a ranking by shared entries and then shared types. A tie is retained in bestCount. Named peers exclude the RTDB namespace and include named inline records elsewhere. The result does not establish a runtime fallback, native class initialization, acronym expansion or object creation.
