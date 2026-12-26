# Mesh selections in world sectors

This audit follows direct CMesh import fields in every stock sector through its owning object to its placement count. Cooked mesh IDs and placement hash words follow separate paths described in [the world guide](WORLD.md). A named selection records the appearance requested by a specific field. It does not establish visibility or the appearance rendered during play.

## Coverage

| Measure | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Sectors checked | 47,987 | 47,988 |
| Sectors with direct CMesh fields | 31,138 | 31,141 |
| Direct fields | 1,836,256 | 1,836,260 |
| Embedded fields | 2,934 | 2,934 |
| Owning objects | 1,824,134 | 1,824,138 |
| Placements counted once per owner | 3,123,048 | 3,123,164 |
| Placements counted for every field | 3,152,656 | 3,152,772 |
| Fields with an explicit appearance | 74,636 | 74,636 |
| Fields without a supplied appearance | 1,761,620 | 1,761,624 |

Every direct field has at least one placement. An object can own separate mesh, static mesh and fractured mesh references. Counting placements once per field therefore produces a larger number than counting once per object. Embedded meshes are scoped to the archive row even when their original path is available.

The coverage JSON (`planning/sector-looks.json`) counts selections by field and stores physical examples. The readback JSON (`planning/sector-look-checks.json`) checks representative source imports and placement counts and classifies all named exceptions. The same split applies to each build.

- **57,571 exact selections** have one mesh provider and one matching appearance name. For example, in 2.51 archive 5, row 5616, object 10 uses the mesh at byte 8,107 and the name `orange` at byte 8,117. Its two placements begin with placement 55.
- **5,268 selections have multiple providers**. Each provider contains exactly one matching appearance in 5,162 cases. In the other 106 cases no provider has the named appearance. The archive winner remains unresolved.
- **11,797 selections have one provider and no name match**. In 3,683 cases the mesh has a sole unnamed appearance. The remaining 8,114 have multiple appearances with other names. No fallback was applied. For example, `branch_cluster_a.mesh` has one unnamed appearance, while some foliage objects request `brown`.

## Local machine interface

Open `.local/structures/sector-looks.sqlite` read-only. Compare the `metadata` generation and catalog snapshots with the active structural generation first. In `refs`, the columns `catalog, sid, ordinal, k, chunk, field, at` identify the source. The value of `mesh` is the scoped import ID. `depot` retains the original path ID when available, and `embedded` is the local object number or null. `appearance` and `appearanceAt` store the explicit selection and its byte position. Secondary mesh fields use only their own role-specific declarations. `lookState` distinguishes exact, multipleProviders, unmatched and omitted. A missing name stays omitted.

```sql
SELECT sid, ordinal, k, chunk, field, at, appearance, appearanceAt, placements, lookState
FROM refs
WHERE catalog='stock251' AND mesh='depot:1961087418045105513'
ORDER BY sid, ordinal, chunk, at
```

Use the resulting key, physical copy and chunk to retrieve `world --group nodes` pages. For the example above run the following command.

```powershell
python -m edgedb world stock251 1012026726631161937 --sid 5 --ordinal 5616 --chunk 10 --group nodes --text
```

## Reproduction

After publishing both sector placement and materials indexes, run the following commands from EDGEdb. The builder uses six local read workers with independent staging partitions and then verifies and publishes one lookup database. `check_sector_looks.py --check` recomputes and compares without writing; omit `--check` only to regenerate.

```powershell
python tools/sector_looks.py
python tools/check_sector_looks.py --check
python -m unittest tests.test_sector_looks -q
```
