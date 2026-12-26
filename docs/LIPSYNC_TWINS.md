# EDGEdb · Localized lip-sync twins and scene revisions

Open the EDGE reader (`artifacts/LipsyncTwins.html`) · Evidence for all 17,520 IDs (`planning/lipsync-twins.json`) · [Animation classification](CLASSIFY_ANIMS.md) · [Replay tool](../tools/lipsync_twins.py)

**A missing scene lip-sync request has a second, supplied copy under the localization folder.** The copy has the same scene folder stem and the same actor file name. In stock 2.51, **12,992 of 17,520** missing animation IDs have this localized twin. **12,985** of those IDs have a twin referenced by the English lip-sync map (7,349 distinct files). The other **7** IDs (6 files) have a supplied twin with no stored map reference.

This study keeps the original missing import and adds the twin, the map row, the requesting scene revision and the incoming references. No provider changed. The map selector keys on the exact scene ID. A scene under `versions\<token>\` has a different ID from the same-stem current scene, so the modeled lookup still misses and the local actor array still selects the missing legacy path. No automatic substitution, redirect or playback is established.

## Where the twin path comes from

The requested import path and the localized twin path differ by one deterministic rewrite:

| Step | Example |
| --- | --- |
| Requested import path | `base\quest\side_quests\sq012\scenes\lipsync\en\sq012_07a_conclusions\ncpd_mid_m_04_jap_40.anims` |
| Remove `\lipsync\en\` | `base\quest\side_quests\sq012\scenes\sq012_07a_conclusions\ncpd_mid_m_04_jap_40.anims` |
| Prefix `base\localization\en-us\lipsync\` | `base\localization\en-us\lipsync\base\quest\side_quests\sq012\scenes\sq012_07a_conclusions\ncpd_mid_m_04_jap_40.anims` |

When the requesting scene path contains `\versions\<token>\`, that segment is removed from the twin path too. The tool computes the twin path, its depot ID and then checks the provider table. It does not guess names.

## Classes over all 17,520 missing animation IDs

| Class | IDs | Open | Meaning |
| --- | ---: | ---: | --- |
| `covered` | 4,601 | 542 | Every inspected actor binding has a map row at its own scene and voice pointing to the twin. The 542 open IDs stay open through another actor selecting them by index. |
| `covered+revision` | 2,747 | 2,737 | Some bindings map to the twin. The others come from a `versions\<token>\` scene whose same-stem current scene maps the twin with the same voice. |
| `revision` | 5,637 | 5,615 | Every binding is a `versions\<token>\` scene revision with a same-voice map row at the same-stem current scene. |
| `unmapped-twin` | 7 | 7 | The twin file is supplied. No map row references it. |
| `no-twin` | 4,327 | 4,277 | No supplied file exists at the computed localized path. |
| `not-scene-request` | 201 | 201 | Not a scene lip-sync path: 198 setup or workspot keys, one smart-object key and two missing map destinations. |

Open counts use the current [classification review](../docs/CLASSIFICATIONS.md). `covered` IDs with the `mixed` state are the 542 IDs where another actor's local index can still select the missing key. The earlier animation study already reports that incoming selection.

**The revision group is the main new result.** For 5,615 open IDs with no other binding, every actor row points to a scene under a `versions\<token>\` folder. The English map contains a row for the same-stem current scene, the same voice tag and the actor's file name, and that row requests the supplied localized twin. For 2,737 more open IDs this applies to part of the bindings.

The scene-version database confirms 8,354 of these IDs: 5,630 with no direct map result and 2,724 with both. The earlier report showed only the 5,630 without direct mappings; the 2,724 with both are now visible (`artifacts/Evidence.html#tag=restored`). The path-and-voice relation finds 8,384, including 30 additional open IDs (`artifacts/Evidence.html#tag=outside`) with no confirmed version comparison: 29 match by path and voice only, and one has a version record without actor confirmation.

Each ID row carries `versionEvidence`: `direct-and-revision` (direct map result and confirmed version record), `revision-only` (confirmed version record without a direct map result), `unconfirmed-actor` (version record with no actor confirmation), `path-and-voice-only` (path and voice agree, with no confirmed version record) or `none` (no revision relation).

### What the twin proves and what stays open

- The twin is a supplied stock resource. All 7,349 twin files that the map references have `en-us.lipmap` (`depot:7502921276676023990`) as their only stored incoming edge. The 6 files behind the 7 `unmapped-twin` IDs have no incoming edge.
- The computed twin path, the map path and the provider name agree exactly. The requested import is the older path form without the localization prefix.
- The map row is the selector's data for the current scene and voice tag. It does not prove the revision scene selects the twin.
- The revision scene stores the legacy path in its own actor array. If that revision loads, the modeled selector uses that array after the scene-key miss.
- Content equality with the absent original cannot be checked. A revision can have different dialogue, timing or animation.

## Requesting scene revisions

3,952 distinct `versions\<token>\` scenes carry the revision bindings.

| Version folder | Revision-mapped bindings |
| --- | ---: |
| `gold` | 5,759 |
| `patch1_3` | 1,191 |
| `patch0` | 1,127 |
| `patch1_2` | 803 |
| `patch2_0` | 621 |
| `patch1_5`, `patch2_1`, `patch2_3`, `patch2_5` | 139 |
| **Total** | **9,640** |

Stored consumers of those scenes:

| Incoming stored references | Scenes | Note |
| --- | ---: | --- |
| Scene version database only | 3,662 | `scenesversions.scenesversions` history record |
| Scene and scene version database | 268 | A scene file also references the revision |
| Quest phase and scene version database | 10 | A quest graph points at the revision scene (4 also have a plain scene edge). This covers 58 bindings. |
| No stored incoming edge | 12 | Only found through the actor rows of their own file |

A revision scene that is referenced only by the history database is not requested by the stored gameplay graph. The 10 quest-phase references show that a revision scene can still be named by a quest node. One example is `depot:1050170416221350034`, `base\quest\side_quests\sq024\scenes\versions\gold\sq024_02b_santo_domingo_race_end.scene`, with four revision bindings. Activation of that node was not observed.

## Examples

### One revision request

`depot:1000576166128932167`, `base\quest\main_quests\part1\q114\scenes\versions\gold\lipsync\en\q114_09a_construction\teddy.anims`:

1. The supplied scene `base\quest\main_quests\part1\q114\scenes\versions\gold\q114_09a_construction.scene` (`depot:17257442797747414598`) stores the legacy path at actor 5, slot 5.
2. The map has no row for that scene ID. The local actor index selects the same missing key.
3. The map has a row at `base\quest\main_quests\part1\q114\scenes\q114_09a_construction.scene` with voice tag `1537319182029307904`, actor name `teddy.anims`. It requests the supplied twin `depot:6405265270661032073`, `base\localization\en-us\lipsync\base\quest\main_quests\part1\q114\scenes\q114_09a_construction\teddy.anims`.
4. The revision scene `depot:17257442797747414598` is referenced by the scene version database.

### Seven supplied twins with no map reference

| Missing ID | Requested path | Supplied twin |
| --- | --- | --- |
| `depot:11253741937380906773` | `ep1\quest\main_quests\q305\scenes\lipsync\en\q305_04_pre_ambush_meeting\sec_low_f_01_enus_25.anims` | `depot:14471109020483973074` |
| `depot:13884389765340909954` | `ep1\quest\minor_quests\mq304\scenes\lipsync\en\mq304_06a_meet_bodyguards\mq304_actor_male.anims` | `depot:2713141910283400499` |
| `depot:15237382072302421346` | `base\open_world\street_stories\heywood\vista_del_rey\sts_hey_rey_06\scenes\versions\gold\lipsync\en\sts_hey_rey_06_gangers\gang_val_m_04_mex_40.anims` | `depot:8458748016569781768` |
| `depot:3392116788853316333` | `base\open_world\street_stories\heywood\vista_del_rey\sts_hey_rey_06\scenes\lipsync\en\sts_hey_rey_06_gangers\gang_val_m_04_mex_40.anims` | `depot:8458748016569781768` |
| `depot:3533176752815148237` | `ep1\quest\main_quests\q305\scenes\lipsync\en\q305_08_outer_bunker_scenes\songbird_blackwall.anims` | `depot:2521026266746262484` |
| `depot:3872488434148998803` | `base\quest\minor_quests\mq061\scenes\lipsync\en\mq061_07_rancho_scene\aera.anims` | `depot:14137967003613271048` |
| `depot:4766745200747263780` | `ep1\quest\main_quests\q305\scenes\lipsync\en\q305_04_pre_ambush_meeting\sec_low_m_03_afam_30.anims` | `depot:10746348707088959015` |

Two IDs share one twin (`sts_hey_rey_06_gangers`). The map has no matching row, so the local actor array branch applies. Four of the seven IDs are selected by it; one index is out of range, and two select a different missing key (one selects another ID in this table). Each twin is a supplied file with no stored consumer.

### No twin

`depot:10022685807312873009`, `base\quest\main_quests\prologue\q001\scenes\lipsync\en\q001_01_wakeup\stanley_media_radio.anims` has no file at the computed localized path. The localized folder for that scene exists and contains `jackie.anims` and `v.anims`. The ID has two bindings. The current scene `q001_01_wakeup.scene` is in the map but has no row for voice tag `1852954556737638400` (voice miss). The `versions\patch1_3\` revision scene key is absent from the map (scene miss). Another actor's index also selects this key. There is no localized copy under the actor's own name.

Of the 4,327 `no-twin` IDs, 3,341 have a localized folder for the scene with other actor files, and 986 have no localized folder at all.

## Reproduction and limits

Run from `D:\EDGEdb` with the existing local stock 2.51 catalog and structure indexes. The tool reads the catalog provider, name and edge tables, the English lip-sync map and actor tables, the fresh import evidence and the animation classification report.

```powershell
python.exe -B tools/lipsync_twins.py --check
```

`--check` rebuilds the report and the EDGE reader in memory and compares them with the saved files. Without `--check` the tool writes `planning/lipsync-twins.json` and `artifacts/LipsyncTwins.html`. Join entries on the full `depot:` key. The top-level `requestingScenes` list keeps the token, the mapped scene, the binding count and the incoming edge kinds for each revision scene.

No game process, network connection, mod, save or installation write was used. Activation of revision scenes, playback and content equality remain unverified.
