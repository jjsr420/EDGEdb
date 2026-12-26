# Phase 6.3 — Dialogue, Localization & Language Coverage

- Catalog: `stock251` (snapshot `207aaafddfd6...`).
- Strictly offline inventory across all **40** installed language/voice archives (`runtimeClaimsMade = false`).

## Installed Language Archive Matrix

| Scope | Lang | Kind | Providers | Decoded | Other (e.g. audio) | Raw Bytes |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `content` | `ar` | `text` | 3,128 | 3,128 | 0 | 35,929,622 |
| `content` | `cs` | `text` | 3,128 | 3,128 | 0 | 27,428,727 |
| `content` | `de` | `text` | 3,128 | 3,128 | 0 | 27,838,787 |
| `content` | `en` | `text` | 3,128 | 3,128 | 0 | 26,463,303 |
| `content` | `es-es` | `text` | 3,128 | 3,128 | 0 | 27,526,580 |
| `content` | `es-mx` | `text` | 3,128 | 3,128 | 0 | 27,467,545 |
| `content` | `fr` | `text` | 3,128 | 3,128 | 0 | 28,729,480 |
| `content` | `hu` | `text` | 3,128 | 3,128 | 0 | 27,537,322 |
| `content` | `it` | `text` | 3,128 | 3,128 | 0 | 27,286,381 |
| `content` | `ja` | `text` | 3,128 | 3,128 | 0 | 30,297,774 |
| `content` | `ko` | `text` | 3,128 | 3,128 | 0 | 28,574,941 |
| `content` | `pl` | `text` | 3,128 | 3,128 | 0 | 27,319,316 |
| `content` | `pt` | `text` | 3,128 | 3,128 | 0 | 27,325,891 |
| `content` | `ru` | `text` | 3,128 | 3,128 | 0 | 34,868,473 |
| `content` | `th` | `text` | 3,128 | 3,128 | 0 | 45,806,035 |
| `content` | `tr` | `text` | 3,128 | 3,128 | 0 | 27,080,241 |
| `content` | `ua` | `text` | 3,128 | 3,128 | 0 | 35,292,573 |
| `content` | `zh-cn` | `text` | 3,128 | 3,128 | 0 | 26,220,142 |
| `content` | `zh-tw` | `text` | 3,128 | 3,128 | 0 | 25,987,895 |
| `content` | `en` | `voice` | 93,003 | 5,843 | 87,160 | 7,646,617,773 |
| `ep1` | `ar` | `text` | 717 | 717 | 0 | 10,097,618 |
| `ep1` | `cs` | `text` | 717 | 717 | 0 | 7,422,691 |
| `ep1` | `de` | `text` | 717 | 717 | 0 | 7,514,843 |
| `ep1` | `en` | `text` | 717 | 717 | 0 | 7,087,359 |
| `ep1` | `es-es` | `text` | 717 | 717 | 0 | 7,420,986 |
| `ep1` | `es-mx` | `text` | 717 | 717 | 0 | 7,386,627 |
| `ep1` | `fr` | `text` | 717 | 717 | 0 | 7,814,194 |
| `ep1` | `hu` | `text` | 717 | 717 | 0 | 7,330,903 |
| `ep1` | `it` | `text` | 717 | 717 | 0 | 7,289,588 |
| `ep1` | `ja` | `text` | 717 | 717 | 0 | 8,396,995 |
| `ep1` | `ko` | `text` | 717 | 717 | 0 | 7,599,758 |
| `ep1` | `pl` | `text` | 717 | 717 | 0 | 7,349,427 |
| `ep1` | `pt` | `text` | 717 | 717 | 0 | 7,448,682 |
| `ep1` | `ru` | `text` | 717 | 717 | 0 | 9,631,617 |
| `ep1` | `th` | `text` | 717 | 717 | 0 | 13,404,471 |
| `ep1` | `tr` | `text` | 717 | 717 | 0 | 7,245,588 |
| `ep1` | `ua` | `text` | 717 | 717 | 0 | 9,664,556 |
| `ep1` | `zh-cn` | `text` | 717 | 717 | 0 | 6,938,913 |
| `ep1` | `zh-tw` | `text` | 717 | 717 | 0 | 6,913,537 |
| `ep1` | `en` | `voice` | 27,513 | 1,585 | 25,928 | 2,377,834,471 |

## Summary

- Text languages installed: **19** (`73,055` providers across base + `ep1`).
- Voice languages installed: **1** (`en`, `120,516` providers across base + `ep1`).
- Text languages missing a voice pack: **18**.
- Note: a missing voice pack (`missing-language-pack`) is kept strictly distinct from a missing dialogue key inside an installed pack (`missing-dialogue-key`).
