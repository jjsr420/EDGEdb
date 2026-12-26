# EDGEdb · Missing loot and record classes

Inspect the report (`planning/repair-records.json`) · [Prior record comparison](P4_RESOLUTION.md) · [Entity loot](P4_LOOT.md)

## What the stock files tell us

In each build the decoded world loot appendices contain 57,235 ID occurrences. The base cache lacks records or queries for 118 IDs across 1,107 uses. EP1 supplies definitions for 16 IDs, each used once. The remaining 102 IDs span 1,091 uses. The two builds are separate observations of the same totals.

A search using district/category combinations and faction/role/tier names suggests **46 spellings covering 904 uses**. The remaining 56 IDs account for 187 uses. The report preserves every tested match and the stock sibling names. The numeric key includes the UTF-8 byte length and checksum. A matching key alone cannot establish a unique spelling. No matching ID has any of the six ordinary LootTable fields tested, including lootItems and lootTableInclusions. The candidate names cannot establish drops or weights.

For example, ID `163276397455` matches `Loot.SantoDomingoRanchoFabricEnhancers`. Stock siblings include `Loot.SantoDomingoRanchoGadgets` and `Loot.HeywoodFabricEnhancers`. All 200 occurrences share a group with the Rancho Coronado district assignment. Of these, 124 also have the gadgets table and 76 have the clothing table. Each occurrence is a physical archive location. Repeated providers may contain the same group.

The earlier 14 compiled entity keys form a separate set. Eight have candidate spellings. Six remain unnamed across eight uses. All 14 still lack a record or query in either edition. Their original entity offsets and candidate spellings are retained.

## Which classes fit the 24 missing targets?

All 24 have a candidate class consistent with compiled getter declarations and the prior stock peer comparison. The cache still lacks those record definitions. Across 57 incoming references, 30 use a known owner class, 16 depend on a previously inferred parent and 11 rely on field names alone. Only a unique declaration target consistent with a prior class contributes a proposal. The procedure repeats until stable.

The earlier four-way tie on `Character.CPO_Enemy_Items_Base` is instructive. The only matching ItemGroups declaration returns an array of InventoryItemGroup references. Its Items declaration then points to InventoryItem references, supporting the four missing weapon inventory records. The first link depends on a suffix because the caller has no record. The independent `Character.CPO_Scientist_Test.items` use retains all four possible target types.

A second check compared the proposed classes with each prefix field’s stored pool. Compatible getters exist for 1,215 of 1,276 fields in 2.5 and 1,216 of 1,277 in 2.51. Unmatched names may reflect aliases or different storage. No directory assignment changes.

## Reproduce and inspect

Run `python.exe tools/repair_records.py` in EDGEdb. Run `python.exe tools/repair_records.py --check` to recompute and compare without writing. Checks include the snapshot and generation, script and cache digests, orphan flat offsets, archive occurrence counts and an example location per key.

Under each catalog, `archiveUses[id]` lists archive key, provider, ordinal, node, byte offset and sibling IDs. Each edition contains `archive` with proposals, co-occurrences and expansion witnesses, and `absent` with incoming symbols and field evidence. Catalog summary counts use the EP1 residual plus the base-to-EP1 recovery counts. The report stores IDs as decimal strings. All evidence is static.
