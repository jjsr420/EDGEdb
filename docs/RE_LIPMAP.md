# EDGEdb · How the English lip-sync map is selected

Evidence per missing ID (`planning/re-lipmap.json`) · [Static replay tool](../tools/re_lipmap.py) · [Dialogue event routes](TRACE_SCENES.md)

**The 2.51 executable contains a selection path that prefers a localized animation key when the scene and voice tag both match.** The mapped key can differ from the one stored in a scene. This explains how an English animation can be requested even when the scene names an absent file. It leaves the original unresolved import in the catalog.

## Evidence and interpretation

The static check read the fresh 2.51 executable as data. The exact image SHA-256, relative locations, native property registrations and example scene bindings are in the JSON. The lookup replay used the previously indexed English data for the matching build. No game or code from its executable ran.

1. The path builder appends `base\localization\`, a variable token, a period and `lipmap`. Substituting the installed mapping's own `en-us` language code yields `base\localization\en-us.lipmap`, whose depot ID is `7502921276676023990`. This test uses the installed language as an input. No live choice of audio language was observed.
2. Two loops over the registered `actors` and `playerActors` arrays use the same selector. Both skip rows with a zero voice tag or a `0xffffffff` lip-sync sentinel. The selector checks for the registered `animLipsyncMapping` type.
3. The routine searches the sorted 64-bit `scenePaths` array for the first key greater than or equal to its input and requires an exact match. That index selects a `sceneEntries` row. The inner scan takes the **first matching voice tag** from `actorVoiceTags` and the corresponding `animSets` key. No preview-path lookup appears in this selector.
4. A nonzero mapped key goes to the resource request routine. If the map is unusable, the key is zero or either lookup misses, the code checks the actor loop index against the scene resource's `lipsyncAnimSets` array. It takes `asyncRefLipsyncAnimSet` first, then `lipsyncAnimSet` if zero. An out-of-range index produces an empty slot. The actor loop index and the actor's stored lip-sync field have separate roles.
5. Both request branches append their result to the same collection. **An absent file behind a nonzero mapped key is different from an absent mapping.** This routine contains no observed retry of the local array after a mapped file fails to load. Later handling remains unknown.

## Replay across the indexed 2.51 English data

The table has 3,530 strictly increasing scene keys and 7,638 physical tag rows. Of the scene and voice pairs, 225 occur more than once. Every repeated pair points to a single target ID. Taking the first gives the same provider as the earlier deduplicated join.

| Conditional lookup result | Actor bindings |
|---|---:|
| Nonzero key with a supplied English animation | 8,002 |
| Nonzero key with no supplied animation | 3 |
| Scene found, voice tag absent | 1,861 |
| Scene key absent | 13,476 |
| **Total** | **23,342** |

The three absent mapped uses are two `mq061_10_med_center_scene` actors sharing the same key and one `misty_default` player. Their row indices are 620 and 923. The JSON preserves the original and selected IDs, the actor, the voice tag and both map field offsets.

Of 17,319 distinct original missing IDs, 4,601 have supplied mapped targets for every inspected binding, 2,747 have both covered and uncovered bindings and 9,971 have no supplied target under this test. The 7,348 IDs with any supplied mapping count each original key once.

These are conditional results using the indexed scene resource IDs and actor voices. Reachability, the runtime key passed by a caller, the actual loop index for local fallback, completed requests and rendered animation remain unverified. A matching scene event alone does not establish playback.

## Replay

```powershell
python.exe -B tools/re_lipmap.py --check
```

The script rejects an unrecognized executable fingerprint. The recorded interpretation is specific to the examined build. Use a new analysis for a different image.
