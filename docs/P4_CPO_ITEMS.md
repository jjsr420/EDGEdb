# CPO enemy inventory records — reference-driven explanation (offline)

- Version `p4-cpo-items-1`, build `3.0.5832351`, snapshot `207aaafddfd6...`; `runtimeClaimsMade = false`.
- Static data and code inspection only. Reference flats, offsets and indices are pinned per cache edition in planning/fresh-records.json; typed classes, getters, code uses and the record-lookup miss semantics are pinned in planning/re-record-lookup.json. No game execution and no proof that any branch runs.

## The five records

| ID | Name (from executable literals) | Candidate class | Getter | Code uses | Fields |
| --- | --- | --- | --- | ---: | ---: |
| `132942646175` | `Character.CPO_Enemy_Items_Base` | InventoryItemGroup | `GetInventoryItemGroupRecord` | 2 | 1 |
| `144763861206` | `Character.CPO_Enemy_Nue_Inventory` | InventoryItem | `GetInventoryItemRecord` | 2 | 5 |
| `169019237159` | `Character.CPO_Enemy_Lexington_Inventory` | InventoryItem | `GetInventoryItemRecord` | 1 | 5 |
| `170156521141` | `Character.CPO_Enemy_Tactician_Inventory` | InventoryItem | `GetInventoryItemRecord` | 1 | 5 |
| `172226738637` | `Character.CPO_Enemy_Copperhead_Inventory` | InventoryItem | `GetInventoryItemRecord` | 1 | 5 |

All five are **absent from all four caches** (no record row, no decoded flats — verified against the stock study before writing this report).

## Reference chain (pinned flats, one row per cache edition)

```
Character.CPO_Current_Combat_Enemy[.Alarmed].itemGroups -> Character.CPO_Enemy_Items_Base.items[6..9] -> the four per-weapon inventory records; Character.CPO_Scientist_Test.items[2] -> Character.CPO_Enemy_Nue_Inventory.
```

| Referencing flat (named) | Cache | Index | Flat key | at / valueAt |
| --- | --- | ---: | --- | --- |
| `Character.CPO_Current_Combat_Enemy_Alarmed.itemGroups` | stock251/base | 0 | `228782764683` | 8775265 / 5151974 |
| `Character.CPO_Current_Combat_Enemy.itemGroups` | stock251/base | 0 | `194722665943` | 9288517 / 5151974 |
| `Character.CPO_Current_Combat_Enemy_Alarmed.itemGroups` | stock251/ep1 | 0 | `228782764683` | 10001187 / 5923808 |
| `Character.CPO_Current_Combat_Enemy.itemGroups` | stock251/ep1 | 0 | `194722665943` | 10586019 / 5923808 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/base | 9 | `157574393233` | 11867197 / 5816209 |
| `Character.CPO_Scientist_Test.items` | stock251/base | 2 | `150081152430` | 13743673 / 5701093 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/ep1 | 9 | `157574393233` | 13521363 / 6632876 |
| `Character.CPO_Scientist_Test.items` | stock251/ep1 | 2 | `150081152430` | 15656619 / 6510915 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/base | 6 | `157574393233` | 11867197 / 5816185 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/ep1 | 6 | `157574393233` | 13521363 / 6632852 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/base | 8 | `157574393233` | 11867197 / 5816201 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/ep1 | 8 | `157574393233` | 13521363 / 6632868 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/base | 7 | `157574393233` | 11867197 / 5816193 |
| `Character.CPO_Enemy_Items_Base.items` | stock251/ep1 | 7 | `157574393233` | 13521363 / 6632860 |

## Family context (named records in the caches)

The CPO family carries **54 distinct named records**, including `Character.CPO_Stat_Modifiers_Group` (+31 inline stat modifiers), `Character.CPO_BossFight_Group`, `Character.CPO_Exo_Enemy`, `Character.CPO_Enemy_Drone` and `Character.CPO_Scientist_Test` — a coherent special-enemy gear and stat system. The five absent records are its per-weapon inventory arm (weapon-family names in the record names: Copperhead, Lexington, Nue, Tactician); the surrounding family is live named content, the inventory arm is not defined anywhere in stock.

## Runtime resolution (static, from the executable study)

- Typed record lookup at `0x157f2f0`, miss path `0x157f376`.
- The typed lookup returns an empty handle on a missing entry or incompatible class. This differs from looking up a field by its own key.

## Verdict

The five records are the per-weapon inventory arm of the named CPO enemy-gear family. They are absent from all four caches; every reference to them resolves through typed getters whose miss path returns an empty handle, so the stock dependency is inert by construction (handled lookup failure), not a crash risk.

Classification impact: the five `tdb:` review entries move from `unexplained` to a handled lookup failure (`handled` flag, review explained). The reference chain itself stays visible as retained stock data; no runtime behavior is claimed and nothing is invented to fill the missing definitions.
