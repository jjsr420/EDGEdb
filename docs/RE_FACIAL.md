# EDGEdb · Facial animation selection in stock 2.51

**Both missing keys are real animation setup entries.** When an entry reaches the uncached loader it can generate an independent request. If the exact key is absent from the loaded animation set table, the traced builder advances to the next entry before processing priority. A separate, available set in that list can therefore participate under its own key. No replacement from either missing key to the available key was found on this path.

## Two missing sets and their supplied peers

Both paths below are relative to `base\animations\`. Each supplied file is in the same directory as its missing counterpart. Slot numbers are zero-based.

| Missing set | Supplied peer | Fresh fields | Same component and channel | Also matching ordered rig |
| --- | --- | ---: | ---: | ---: |
| `cyberware\mantisblade\mantisblade_01_enemy_face.anims` | `face_ma_mantisblade_finisher.anims` | 10,957 | 10,940 | 10,730 |
| `weapon\one_handed_blunt\face_one_handed_blunt_dildo_finisher.anims` | `face_ma_finisher_one_handed_blunt.anims` | 10,907 | 10,907 | 10,702 |
| Total | | 21,864 | 21,847 | 21,432 |

* **Mantis blade.** In 10,940 gameplay extensions the missing entry occupies slot 7 and the supplied peer occupies slot 30. The other 17 have no such peer on the same list. Eight use gameplay slot 13, including one directly on an animated component. Nine use cinematic slot 8. All 10,957 missing entries explicitly serialize priority 200. That priority cannot displace an available set through the traced builder when the missing key fails its lookup.
* **One-handed blunt.** Every occurrence is in an extension's gameplay list with the supplied set at slot 50 and the missing set at slot 51. Both omit priority. This adjacent pairing does not establish a retry or fallback relationship.

Neither missing entry nor its co-listed peer serializes variable names. The supplied Mantis set also omits priority. No containing extension has a serialized true `isOverrideContainer` flag. Omission alone cannot establish a runtime default. The [prior finisher study](REPAIR_PILOT.md) provides separate evidence about playable clip content in the supplied sets.

## From binding to lookup

These are static observations on the pinned executable. Addresses are relative to its image base. The machine report (`planning/re-facial.json`) records its SHA-256, property registrations and control-flow checkpoints.

1. **Attachment.** The factory at `0x16da9d0` recognizes the animated component and setup extension types and constructs an `entAnimationExtensionAttachment`. The collector at `0x1838fa0` tests for the attachment type and a live extension reference. It copies both extension channels and then the animated component's own channels. Of the physical fields, 21,855 have a control binding matching one animated component by name in that package. Five names have no local match, two point to a different local type, one has no binding and one is direct. A name match alone cannot confirm attachment.
2. **Load.** Setup caching can bypass fresh requests. On the uncached branch, `Anim/LoadAnimSets` at `0x85cf70` walks gameplay and cinematic lists through the same helper. A nonzero key reaches the request call at `0x85ce09`. An empty returned handle is skipped.
3. **Completion.** The loop at `0x861a50` skips a handle with no object or a failed `animAnimSet` type test. It inserts accepted results into a lookup table at `0x861b48`.
4. **Selection.** The setup builder at `0x85df10` passes both channels through `0x85d530`. The lookup checks the full 64-bit key after finding a bucket. A miss advances to the next 32-byte entry at `0x85d8e9` before variable or priority processing. This handles a miss locally. Other layers could still log an error or alter a request.

**Cinematic exception.** A separate extension dependency callback at `0x18a88f0` collects nonzero gameplay keys. For cinematics the inspected code tests lengths of two literal strings, `base\animations\facial\` and `ep1\animations\facial\`. Both literals are nonempty, taking the skip branches before any path comparison. The callback clears the cinematic count at `0x18a8a95`. This is consistent with the nine Mantis cinematic fields lacking an outer dependency in the [dependency trace](TRACE_DONOR.md). Invocation order and frequency remain unknown. The shared loader itself accepts cinematics when they reach it.

## Evidence and limits

The replay reread the fresh archive indexes, package payloads and all 21,864 facial fields located by the donor replay (`planning/fresh-donor.json`), checking source identity, package digests and field counts. The 40 world fields comprise 21 Mantis and 19 blunt fields. All 40 have the same-list peer. Counts represent physical serialized fields, including repeated packages, and say nothing about actor counts or frequency of use.

Both supplied sets reference the 344-bone `h0_001_ma_c__player_skeleton.rig`. The rig test compares the candidate component's indexed rig with this supplied rig using the matching stock structure snapshot. Among 21,847 co-listed cases, 21,432 have the same ordered bone names and parent names. This includes exact rig keys. It does not test transforms, runtime retargeting or the unknown skeletons of the missing sets.

The Mantis Blade row (`artifacts/FreshInstall.html#view=vendor&q=mantisblade_01_enemy_face`) lists all 17 fields without a co-listed peer. These belong to 14 distinct resource keys. The nine cinematic fields include both third-person player heads. The eight gameplay fields include the ramen cook and Trenton Croyle entities. The `withoutPeer` arrays in the machine report (`planning/re-facial.json`) give individual archive positions, objects, offsets and package digests. These are local setup observations. A different component can still supply additional animations.

**Keep both missing keys open.** There is evidence for a conditional request and a skip on lookup failure. Actual attachment, cache state, request result, selection of a particular clip and visible playback have not been observed. An automatic alias or deletion would go beyond this evidence.

Run `python.exe -B tools/re_facial.py --check` from EDGEdb with the pinned fresh installation and existing stock indexes. Each row groups identical selector combinations with physical counts and a package witness. Peer arrays contain slot, serialized priority and serialized variable names. A null serialized value means the field was omitted.
