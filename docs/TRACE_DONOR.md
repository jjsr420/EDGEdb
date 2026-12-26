# EDGEdb · Twelve stock animation and effect references

Machine report (`planning/trace-donor.json`) · [Rebuild tool](../tools/trace_donor.py) · [Gameplay chains](P4_CHAIN.md) · [Animation payloads](REPAIR_PILOT.md)

The [fresh 2.51 study](FRESH_INSTALL.md) adds static evidence for the [cover walk](RE_COVER.md), [animation setup](RE_FACIAL.md), [effect selector](RE_DODGES.md) and [key translation](RE_REDIRECTS.md).

## What the game stores

**All twelve original IDs occur in typed stock fields.** Each is absent from both archive provider tables. Three separate questions now have stronger evidence. The two facial dependencies have actual component consumers. The nine dodge effects share a compiled event with one shipped particle track. The cover workspots link to a shipped action database and animation sets covering every requested name on three rigs. None of those observations establishes a replacement chosen by the engine.

| Physical field or input | 2.5 | 2.51 |
|---|---:|---:|
| All typed fields referring to the 12 IDs | 41,380 | 41,390 |
| Synchronous controller references to the cover CSV | 1,984 | 1,985 |
| Facial animation-set fields | 21,864 | 21,864 |
| Dodge effect descriptor fields | 17,532 | 17,541 |
| Additional world packages checked | 78,131 | 78,102 |
| Resource imports in those packages | 578,556 | 576,674 |
| Facial fields recovered from those packages, included above | 41 | 40 |

The table counts physical copies. Duplicate archives and repeated fields can increase a total. The unit is a stored use, with no inference about how frequently a character plays that animation.

## Facial dependency lists reconcile completely

Both catalogs have 2,085 outer import entries for the two facial IDs. The import entries appear in 21,854 `resolvedDependencies` fields on appearance definitions and related owners. The scanner requires the same target ID, archive, file ordinal and owner chunk in a decoded component package. All 21,854 fields pass this test.

The two IDs point to the absent Mantis Blade and one-handed blunt finisher sets. The Mantis Blade set has 10,947 matching dependency fields. Nine additional uses occur in cinematic setup slots without a matching list entry. Two component fields in another package share a single import, adding one more use. This yields 10,957 typed Mantis Blade fields. The one-handed blunt set contributes 10,907.

The ordinary entity and appearance index leaves a small discrepancy. A census of all structural layouts identified embedded owners in streaming sectors, in-place content and cooked world prefabs. Decoding their component packages exposed the remaining 41 fields in five prefab IDs in 2.5 and 40 fields in four prefab IDs in 2.51. Both builds now have **zero list-only facial bindings** under this test. The setup fields still depend on priorities, variables and animation selection.

## One surviving Kerenzikov event

Each of the nine unresolved dodge effect paths has a descriptor in 1,948 physical spawner packages in 2.5 and 1,949 in 2.51. The tool follows each descriptor's handle to a root effect spawner and checks its effect label, compiled placement and event. Every descriptor carries the same event RUID `2218675861028204544`, a placement mask of 1, component mask of 0, the `Hips` tag, zero translation and identity rotation.

The 4,238 distinct stock layouts rooted at `worldEffect` contain 12,107 identified effect-track items per build. **Exactly one item has that RUID.** It is the sole event on `base\fx\characters\npc\kerenzikov\ch_kerenzikov_dodge_right.effect`. The supplied filename has no numbered suffix. Its 1.1-second particle event in chunk 4 points to an embedded particle system in chunk 9. The three external material and texture IDs in the file all have providers.

This identifies a surviving event that can be inspected directly. All nine requested paths have different depot IDs from that resource. An event ID can survive copying or editing. The data does not prove the nine requested effects were visually identical, that a redirect exists or that this track runs for the missing IDs.

## What supplies the cover motion

Every missing CSV field is the synchronous entry named `CoverAction` on an animation controller. None has an override on that entry. In 1,941 and 1,942 of the respective controllers, another entry does carry an override. Counting those as cover overrides would give the wrong result.

A separate stock action database contains 114 cover rows and 80 distinct clip names. Both `cover_workspot.workspot` and `vehicle_cover_workspot.workspot` directly import that database in seven state transitions and four phase slots apiece. Each workspot has two identical physical header copies. The report compares their common layout once per resource. It follows the workspot tree's gameplay animation slots and counts clip names only when the provider's rig agrees with the rig on that exact group.

| Matching clip names in each workspot | Without slot variable names | Including slots with variable names |
|---|---:|---:|
| Average male | 78 | 80 |
| Big male | 78 | 80 |
| Average female | 78 | 80 |
| Massive male | 0 | 1 |

These are unions of available names. In the average male group, `shoot_precise` and `netrunner_cyberdeck` occur only in slots with variable names. The report preserves priority and variable lists on matching slots. It cannot establish that all conditions coincide or that the separate action database replaces the missing CSV.

## Reproduce and inspect

Run the stock trace from the EDGEdb root after building the structure, package, reference and animation indexes. The full replay reads both official stock roots, including nested world packages. It takes several minutes.

```powershell
python.exe tools/trace_donor.py
python.exe tools/trace_donor.py --check
```

Each catalog's `rows` array has one entry per original ID with a histogram of component fields, counts and a witness. `extraBindings` supplies the newly decoded world uses and the cinematic fields missing an outer list entry. `profile` holds the shared compiled placement. `event` gives the track, embedded particle and external resource evidence. The `cover.workspots` array gives the database references and slot choices for each rig. Clip tuples hold the name, animation chunk and name-field offset. Package offsets are relative to decoded package bytes. Structural field offsets are relative to the decoded first segment. The `--check` command recomputes the report and compares it with the published JSON.
