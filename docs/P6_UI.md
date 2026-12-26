# Phase 6.4 — UI, Journal, Atlas & Style Traceability

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Strictly offline scan across all **3,268** decoded UI/journal resources (`runtimeClaimsMade = false`).

## Coverage Totals

| Resource Class | Decoded Entries |
| --- | ---: |
| `inkWidgetLibraryResource` | 1,702 |
| `inkTextureAtlas` | 1,355 |
| `inkStyleResource` | 208 |
| `gameJournalResource` | 3 |
| **Total** | **3,268** |

## Extracted Structure Counts

| Metric | Count |
| --- | ---: |
| Widget library items (`libraryItems`) | 5,555 |
| `inkTextureSlot` chunks | 3,963 |
| `inkTextureAtlas` parts (`slots[*].parts`) | 61,622 |
| `inkStyle` entries (`styles`) | 1,680 |
| `gameJournalEntry` / subclass chunks | 112,319 |
| Outgoing import edges from UI/journal resources | 14,452 |

## Sample Traceable Atlas Part

- `base\gameplay\gui\widgets\tutorial\tutorial_panel_stash.inkatlas` (`depot:23188331966991810`, `sid=3`, `ordinal=2`) → part `bg-stash` (chunk `0`)
