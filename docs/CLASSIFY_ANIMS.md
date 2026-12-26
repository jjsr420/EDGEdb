# EDGEdb · Missing animation files in stock 2.51

Evidence for all 17,520 IDs (`planning/classify-anims.json`) · Import paths and locations (`planning/fresh-imports.json`) · [Replay tool](../tools/classify_anims.py)

**A supplied English mapping can coexist with a request for the missing file.** The English map covers all of the original actor bindings for 4,601 missing scene IDs. In 542 of those cases, an actor with a different binding would select the missing key by array index on a map miss. That leaves 4,059 with complete coverage of their original bindings and no such incoming index choice in this replay.

The replay uses the stock 2.51 catalog and the installed English map. It models the two actor loops independently, starting at zero in each stored array. Native ordering after scene preparation, language choice, event execution and playback remain unverified. All 17,520 imported animation IDs remain absent.

[A separate twin study](LIPSYNC_TWINS.md) adds the supplied localized copy under `base\localization\en-us\lipsync\`. Of the 17,520 IDs, 12,992 have that twin at a deterministic path, 12,985 have a twin referenced by the English map, and 8,384 have a same-voice map row at the same-stem current scene against a `versions\<token>\` revision scene. The original import stays absent and no redirect is applied.

## Scene selection

The [selector analysis](RE_LIPMAP.md) describes the map and local branches. The replay joins 17,319 original IDs to 23,342 actor bindings in 8,304 physical scenes. It checks the stored voice, declared lip-sync slot, import position and field offsets. The scene's original binding identifies the missing import. On a map miss the modeled lookup uses the actor's index in its own array. Those two numbers differ on 4,244 bindings, including 3,362 map misses.

| Selection using the current scene key and voice tag | Actor bindings |
| --- | ---: |
| Supplied English key | 8,002 |
| Nonzero English key with missing file | 3 |
| Map miss and local index selects the same missing key | 11,991 |
| Map miss and local index selects a different missing key | 3,109 |
| Map miss and local index is outside the array | 236 |
| Map miss and local index selects another actor's supplied set | 1 |
| **Total** | **23,342** |

The 15,337 map misses comprise 13,476 missing scene entries and 1,861 missing voice tags. Each local lookup tries the asynchronous reference before the synchronous one. The 236 out-of-range cases produce empty slots across 179 IDs. The 3,109 different missing choices point to 2,568 IDs. Counting both same-key and different-key choices, the local branch would select 10,927 distinct absent files. An additional 5,196 actor rows have a zero voice or sentinel lip-sync field, and one eligible actor has a supplied original file. These rows sit outside the 23,342 missing bindings.

### One concrete example

In `pac_cvi_techstore_01.scene` at archive 10, row 56,069, the first player has actor ID 1, slot 1 and voice `1103967280742240864`. The missing `v.anims` is `depot:6659711749663736072` at byte 12,028. The map has no row for that voice. Using player index zero selects slot 0 at byte 12,015. It names the supplied `civ_low_f_51_afam_40.anims`, key `depot:13760608060793465122`. The first ordinary actor declares slot 0 with a different voice. Two dialogue links for the player give no evidence of suitable player animation in that file.

### Reading a scene row

* `lookup` counts all bindings. `localOnMiss` counts only local branches after a lookup miss. `mapped` and `uncovered` give representative actors. A mapped sample's `local` describes what its index would select **if** the map were unavailable. The nonzero result takes precedence.
* `localRequests` counts incoming selections of the key, split into its original bindings and other bindings. `otherActor` gives one incoming example. An ID can receive both kinds of request.
* `eventLinks` counts primary and additional [dialogue and persistent choice links](TRACE_SCENES.md) for the original actors. There are 14,037 IDs with links and 3,282 without. An incoming actor can have its own event links.
* `revisedComparison` gives the first confirmed same-voice comparison for 8,354 IDs. Of those, 5,630 lack a direct supplied match and 2,724 have both. `revisionRows` preserves all 9,592 physical rows including one without actor confirmation. `bindings` preserves the full replay for each original actor. The six-check reader (`artifacts/Evidence.html#tag=bothEvent`) also shows incoming requests from other actors. The selector requires the current scene key. A revision match grants no fallback.
* Two other missing IDs are themselves English map destinations. Their three `mappedRequests` come from two medical center actors and one Misty player. The selector passes on the nonzero result. No local retry after a failed file load was observed on this path.

## Components, workspots and the drone

The remaining 199 IDs comprise 198 setup or workspot keys and one smart-object key.

| Setup evidence | Missing IDs | Indexed fields |
| --- | ---: | ---: |
| Animated components and setup extensions | 185 | 23,620 |
| Workspot animation lists | 16 | 35 |
| Keys appearing in both | 3 | Counted separately in each list |

Of the component fields, 23,595 are gameplay and 25 cinematic. A separate supplied set shares the same list in 23,115 fields across 149 IDs. Variable names occur on 270 fields across 49 IDs. The report records a representative component, its list position and priority, nearby supplied entries when present, and any indexed wrapper-name matches. These are separate entries. The [traced setup builder](RE_FACIAL.md) can request an uncached set and skip an unavailable entry before comparing priorities. Activation, cache state and actual attachment are unknown. Workspot lists contain 30 gameplay and five cinematic entries. Their own failure handling remains open.

Package counts include 11 fields whose enclosing physical row lacks a matching direct import, recorded as `otherPackageFields`. The two donor facial sets also have 40 fields in world objects outside these packages. The dedicated facial trace counts 10,957 Mantis and 10,907 one-handed blunt fields in total. It finds their specific supplied peers alongside them in 10,940 and 10,907 fields respectively. A shared list or matching rig provides no proof of substitution.

The Wyvern body in `drone_jump_down.smartobject` imports the missing `drone_base.anims`. All [133 compiled patterns](CLOSE_WORLD.md) use the supplied `av_militech_wyvern.anims` for startup and recovery. This establishes a separate compiled assignment. The authored path remains absent.

## Flags and replay

Flags overlap. Each ID appears once in `byID`. Join on the full `depot:` string to retain 64-bit precision.

| Flag | IDs | Evidence threshold |
| --- | ---: | --- |
| `conditional` | 7,349 | At least one supplied selection by English map or local ordinal |
| `handled` | 364 | An empty result on an out-of-range branch or the traced setup-builder skip |
| `risk` | 13,379 | A modeled request or authored entry has missing coverage, including a missing choice under another binding |
| `compiled` | 1 | A supplied assignment in the compiled smart object |

From the EDGEdb directory, replay against the pinned catalog, structure shards and existing local indexes. The check reads the report and compares every result without replacing it.

```powershell
python.exe -B tools/classify_anims.py --check
```

Omit `--check` to regenerate only the JSON report. No game launch, network connection, mod source or installation write is needed.
