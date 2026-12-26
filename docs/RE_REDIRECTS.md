# EDGEdb | Does the stock loader swap any of the twelve missing keys?

**No.** In the fresh GOG 2.51 build, the optional key substitution seen in [the dodge trace](RE_DODGES.md) has a stock writer that reads `base\censorship_swap_list.csv`. The cover CSV, the two facial animation sets and all nine dodge effects have **zero matches** on either side of all 220 rows. Filtering this list for any active combination of reasons cannot introduce a match. The investigation read no settings and ran no game code.

Machine evidence (`planning/re-redirects.json`) | [Replay tool](../tools/re_redirects.py) | [Twelve stock references](TRACE_DONOR.md)

## How the stock loader sets the table

All addresses are relative to the reviewed executable. The replay verifies 46 instruction and literal sites against the pinned binary, checks the selected table's catalog identity and reads its decoded PC fields.

1. **Initialize.** At `0x3561cd` the loader's internal object starts with a null pointer at offset `+0x90`. This object occupies member `+0x48` of the loader published at global `0x4f41e28`.
2. **Rebuild on a mask change.** At `0x3832186` the code compares two 32-bit values and skips the update if they match. A changed value goes to `0x3831e00`. Zero returns an empty pointer. The builder otherwise calls `0x3831820`, which references the swap list path at `0x383183d` and requests its resource at `0x38318f3`.
3. **Choose rows.** The third column supplies reason text to `0x38319c0`. At `0x3831f20`, a row passes when its reason bits overlap the input mask. For accepted rows, `0x3831f79` and `0x3831fcc` convert the first two columns to 64-bit path keys. The code uses parallel source and destination arrays. A later pass at `0x383207f` can replace a destination with another mapped destination. That pass leaves the set of source keys unchanged.
4. **Install and use.** At `0x38321dc` the code replaces the pointer at `+0x90` under a lock. On the lookup path at `0x356413`, a non-null pointer enables a search for the submitted key. The match branch reads the corresponding destination at `0x356473` before the source lookup at `0x356496`. This happens before the source reports success or failure.

## What the complete table can supply

The only stock provider for the list is `content/basegame_4_gamedata.archive`, source 10, ordinal 26708. Its `C2dArray` has 220 rows, 216 distinct source keys and 103 distinct destination keys. The analysis covers all rows before applying reason filters. All paths use lower-case ASCII. The replay converts forward slashes to backslashes before applying the stock depot hash.

| Source has a provider | Destination has a provider | Rows |
|---|---|---:|
| Yes | Yes | 123 |
| Yes | No | 5 |
| No | No | 92 |
| No | Yes | 0 |

No missing source can reach a supplied destination through this table, including chained substitutions. Of 95 distinct missing endpoint keys, zero occur in the indexed compiled package imports. Two of the 26,185 missing CR2W import keys do appear in the source column. The donor comparison independently checks all twelve keys, including those outside the CR2W import set.

| Zero-based row | Missing source | Importing mesh |
|---:|---|---|
| 45 | `16x9_ver_nicola_b.xbm` | `vending_machine_ui_mesh.mesh` |
| 92 | `7x10_ver_cirrus_cola.xbm` | `test_demo_cirrus_bilboard_2.mesh` |

Both conditional entries name `1x1_censored.xbm`, key `depot:13992358801677153840`. That key has no provider and no further source row. These two matches explain a possible change of requested key only. They do not resolve either texture.

**Scope.** This result rules out the identified stock list as a replacement path for the twelve. It cannot establish which settings were active, whether a request reached this branch, or whether separate runtime systems could supply another result.

## Replay

Run `python.exe -B tools/re_redirects.py --check` from EDGEdb to compare the binary and stock evidence with the saved report. Run `python.exe -B tools/re_redirects.py` to regenerate the JSON. The replay uses the fresh executable and the matching read-only EDGEdb catalog, structure pages and import indexes.
