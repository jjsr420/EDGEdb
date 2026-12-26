# Phase 9 — Cross-Build Diff: stock 2.5 vs stock 2.51

- `stock25`: build `3.0.5813403`, snapshot `5a0690305c91...`, `57` archives
- `stock251`: build `3.0.5832351`, snapshot `207aaafddfd6...`, `57` archives
- `runtimeClaimsMade`: `false`

## Identity Diff Summary (Exact Depot IDs)

| Bucket | Count |
| --- | ---: |
| Total distinct depot IDs | `553643` |
| Unchanged (digest + rawSize) | `528866` |
| Changed digest | `24472` |
| Added in `2.51` | `173` |
| Removed from `2.51` | `132` |
| Provider count changed | `84` |
| `xbm` textures changed | `0` |

## Changed Digests by Extension (Top 12)

| Extension | Count |
| --- | ---: |
| `streamingsector` | `23603` |
| `smartobjects` | `373` |
| `acousticdata` | `99` |
| `cfoliage` | `90` |
| `json` | `63` |
| `questphase` | `51` |
| `anims` | `39` |
| `ent` | `39` |
| `scene` | `30` |
| `inkwidget` | `15` |
| `app` | `10` |
| `mesh` | `9` |
| `(other)` | `51` |

## Top Impacted Non-Sector Changed Assets (`stock251` Incoming Edges)

| Depot Key | Name | Ext | Incoming Edges |
| --- | --- | --- | ---: |
| `depot:12700040395217180881` | `base\characters\appearances\corpse\generated\wa_generic_citizen_06.app` | `app` | `237` |
| `depot:4056669609255888194` | `base\animations\npc\archetype_characters\corpo_male\interactive_scene\corpo_male__stand__rh_gun.anims` | `anims` | `37` |
| `depot:5270383648509995898` | `base\gameplay\gui\widgets\scanning\scandetails.inkwidget` | `inkwidget` | `30` |
| `depot:11689935640517147543` | `base\gameplay\gui\common\tooltip\itemtooltip.inkwidget` | `inkwidget` | `24` |
| `depot:13353873573177704434` | `base\gameplay\gui\widgets\quests\quest_tracker.inkwidget` | `inkwidget` | `24` |
| `depot:2553631555693439911` | `base\gameplay\gui\widgets\healthbar\playerhealthbar.inkwidget` | `inkwidget` | `20` |
| `depot:9313977669842219564` | `base\vehicles\appearances\special\zetatech_atlus.app` | `app` | `19` |
| `depot:819436754889302865` | `base\open_world\phases\open_world_content.questphase` | `questphase` | `14` |
| `depot:3302999707406381981` | `base\gameplay\gui\fullscreen\common\general_fluff.inkwidget` | `inkwidget` | `10` |
| `depot:14295287680960266750` | `base\gameplay\gui\fullscreen\main_menu\load_game_menu.inkwidget` | `inkwidget` | `8` |
| `depot:14437112207150518066` | `base\quest\main_quests\part1\q101\scenes\q101_07c_johnny_triggers.scene` | `scene` | `8` |
| `depot:12261673382072564925` | `base\characters\cyberware\player\a0_005__strongarms\entities\pimp_chrome\wraiths\meshes\a0_005_ma__strongarms_holstered_r_wraiths.mesh` | `mesh` | `7` |
| `depot:9648504631117625951` | `base\characters\cyberware\player\a0_005__strongarms\entities\pimp_chrome\wraiths\meshes\a0_005_wa__strongarms_holstered_r_wraiths.mesh` | `mesh` | `7` |
| `depot:13687979879563606003` | `base\gameplay\gui\widgets\ammo_counter\crouch_indicator.inkwidget` | `inkwidget` | `6` |
| `depot:2554592715451874772` | `base\quest\minor_quests\mq062\scenes\mq062_15_escape_exit_cellblock.scene` | `scene` | `6` |

## Decoded TweakDB Edition Diff (`base` vs `ep1`, `stock25` → `stock251`)

| Metric | `base` (`tweakdb.bin`) | `ep1` (`tweakdb_ep1.bin`) |
| --- | ---: | ---: |
| Records (`2.5` → `2.51`) | `196423` → `196568` | `213586` → `213731` |
| Flats (`2.5` → `2.51`) | `3005358` → `3007165` | `3434633` → `3436440` |
| Changed flats | `2173` | `2176` |
| Records added / removed | `147` / `2` | `147` / `2` |
| Fields changed / class changed | `391` / `16` | `394` / `16` |
| Total deltas | `2194` | `2201` |

- Cross-edition overlap: **`2155`** shared (`2147` same status), **`39`** `base`-only, **`46`** `ep1`-only.

## Notes

- Archive-level byte/digest differences are reported separately from decoded gameplay-cache field diffs.
- tweakdb.bin (base) and tweakdb_ep1.bin (expansion) are compared separately via p4-versions.sqlite (both pinned to the same generation and snapshot hashes).
- Negative result recorded: 0 xbm texture files changed digest between stock 2.5 (3.0.5813403) and stock 2.51 (3.0.5832351).
