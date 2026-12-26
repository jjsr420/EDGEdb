# EDGEdb · What happens to cover_action.csv

Open the cover row (`artifacts/FreshInstall.html#view=vendor&q=cover_action.csv`) · Machine evidence (`planning/re-cover.json`) · [Offline replay](../tools/re_cover.py) · [Workspot and rig evidence](TRACE_DONOR.md)

**There is a real path to the missing CSV.** One native routine walks the controller’s entire database collection after it obtains the separate action database. A fresh table entry with no usable override and no usable CSV contributes an empty result on the traced path. The loop continues to the next entry. The game also has an independent source of cover motions. No automatic substitution was found.

## What a controller contains

EDGEdb reread the selected 2.51 archives, checked 467,695 CR2W first segments against the indexed bytes and decoded the affected packages again. All 1,985 physical `entAnimationControllerComponent` uses store the synchronous table reference in `animDatabaseCollection.animDatabases[0].animDatabase`. Its name is `CoverAction`. Its key is `628304274119368619`. None of these slots has a serialized override.

| Separate `actionAnimDatabaseRef` | Controllers | With override on `crowd_bumps` | Rows starting with Cover |
|---|---:|---:|---:|
| `action_animation.actionanimdb` | 1,966 | 1,929 | 114 of 816 |
| `exo_action_animation.actionanimdb` | 19 | 13 | 0 of 78 |

The 1,942 overrides all belong to the sibling table. Expand the cover row (`artifacts/FreshInstall.html#view=vendor&q=cover_action.csv`) for all 19 distinct exo hosts, including the Centaur, Minotaur, Militech and quest-specific mech entities. The JSON lists each package digest and offset in `exoCases`. The 19 exo cases deserve separate treatment. These files give no basis for assigning the 114 standard rows to them. An exo controller may receive additional data through other components.

## Two ways the controller is read

### A walk over all entries

The executable registers `actionAnimDatabaseRef` at offset `0xf8` and `animDatabaseCollection` at `0x110`. In a collection entry the table is at `+8` and its optional override at `+0x20`. The following addresses are relative to the exact Windows image recorded in the JSON.

1. The routine at `0x1898900` has object and context checks before it requests the action database via `0x18b05c0`. An empty action handle at `0x18989b9` exits this path. When the handle exists the routine searches its keys and passes the result to a consumer. Both a hit and a miss can then reach the collection walk.
2. `0x18b06b0` copies the controller entries and can add graph entries. The loop at `0x1898a60` passes a query key to each 96-byte entry. This loop does not require a `CoverAction` name match.
3. `0x814110` checks the override first. With no usable `animGenericAnimDatabase` and a clear initialization flag, it calls `0x8148f0` to build lookup arrays from the CSV. This path can request a nonzero key via `0x355e80`. A null payload or failed `C2dArray` class check branches to cleanup at `0x814d05` before building any rows.
4. The caller sets its initialization flag after this attempt. An empty array or an unmatched query returns a pair of zero words at `0x8141ce`. The consumer at `0x18987a0` returns immediately for the null input. The loop advances at `0x1898ac6`. This describes the checked copy of the entry. It does not establish that a future request can never retry.

### Selecting a single animation by inputs

The selector at `0x8143f0` also tries the typed override first. If unavailable it reads the CSV via `0x814570`. An empty or incompatible table returns the zero animation name at `0x8148be`. The three inspected controller callers compare against `crowd_bumps`, `hit` and `Dodging`. The fourth inspected call is a graph node using its own entry. None establishes a named request for `CoverAction` through this selector.

## Where the name does occur

The scan found 533 physical animation graphs with 502 distinct layouts. The raw node type appeared in 52 first segments across graphs and workspots. In the matching layouts, 97 graph nodes and 30 workspot nodes contain explicit database selections, or 153 nodes counting physical copies. Of those 127 distinct node positions, 58 carry the name `hit` and 69 omit the name. **Zero point to the cover CSV.** A separate node requests the absent `player_knockdown_airrecovery.csv`. That finding remains in the resource inventory (`artifacts/FreshInstall.html#view=resources&q=player_knockdown_airrecovery`).

Exactly two first segments contained the null-delimited name `CoverAction`. They are `q001_wheelchair_scavenger.animgraph` and `q001_wheelchair_dead_guy.animgraph`. Each declares `AnimFeature_CoverAction`, uses the name on six float inputs and eight transition conditions, and contains no database node. The standalone executable literal occurs in a player state machine enum registration. Matching text in those locations does not bind a CSV. The structural graph layouts retain 2,047 opaque regions totaling 67,186 bytes. Separately stored buffers and dynamically constructed names are outside this string test.

## The independent cover motion path

The game registers `base\animations\anim_motion_database\action_animation.actionanimdb` at `0x14a1ce`. The `gameSmartObjectDefinition` constructor prepares `CoverGetOut` in its actions array and checks the global reference. When the pointer and readiness checks pass, it populates `motionActionDatabase` at offset `0x50`. All three failed checks jump to the return path at `0x2864c20`. This constructor has no observed test for failure of the CSV.

The shipped database contains 114 cover rows across 80 clip names. Both inspected cover workspots reference it in seven transitions and four phase slots apiece. The [rig comparison](TRACE_DONOR.md) covers the available names and their slot conditions. Availability does not prove which movement a particular NPC plays.

## What stays open

The [stock content swaps](RE_REDIRECTS.md) contain none of the twelve original keys. The supplied databases and the empty-result branches explain how other animation work can continue. They do not recover the CSV, prove the intent behind its inclusion or establish activation, error logging, earlier loading behavior or visual results in a running game.

Run `python.exe -B tools/re_cover.py --check` from EDGEdb to repeat the offline survey. The verifier checks the exact executable fingerprint, 117 native instruction and registration checks, input archive directories, component digests and typed references. The JSON lists each selected node with its owner tuples in archive ID, file ordinal and depot key order.
