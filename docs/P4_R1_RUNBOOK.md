# P4 · R1 runbook — how each approved experiment runs

**Status: approved 2026-12-23, no run performed yet.** Boundaries:
[`docs/P4_R1_BOUNDARIES.md`](P4_R1_BOUNDARIES.md) · twin:
`planning/p4-r1-boundaries.json`.
Precedent: the P8 run used a **zero-install read-only memory probe**
([`docs/P8_OBSERVATION.md`](P8_OBSERVATION.md)) — the same pattern applies here.

Offline only: this page records *how a run proceeds*. It answers nothing by itself and
makes no runtime claim. The owner launches the game and performs every visual check
(standing rule — no agent-driven screen capture).

## Shared pre-flight (before every experiment)

Run in order; any failure stops the experiment before launch:

1. **Pin check.** Confirm the executable hashes to the pinned
   `d9e567071cf23b4d…d299b2` and reports `3.0.5832351`. A mismatch stops everything.
2. **Plugin sweep.** Count unrecorded plugins/overrides in the game install. Must be
   `0` beyond this experiment's manifest, or stop.
3. **Save snapshot.** Record the save-directory file count and digest; nothing but the
   designated slot may be touched for the session's duration.
4. **Catalogue pins.** Catalog `stock251`, snapshot `207aaafd…`, generation `499bcbf9…`
   — every observation records all three plus the session id.
5. **Manifest.** Write the instrumentation manifest (below) **before** installing
   anything. No uninstall path, no experiment.
6. **Launch + attach.** Normal client launch (`R7`); attach read-only
   (`PROCESS_QUERY_INFORMATION|PROCESS_VM_READ` — the P8 pattern). Write-attach is not
   part of any P4 experiment.

## Instrumentation manifest (template, filled per run)

```
experiment:      p4-r1-<slug>
session:         p4-live-<16 hex>
probe:           tools/p4_live_probe_<slug>.py
probe sha256:    <hash of the probe file at run time>
probe version:   1.0.0
source:          this repository
install path:    none (zero install; probe reads from outside the process)
uninstall:       delete tools/p4_live_probe_<slug>.py; zero files written into the game
                 install; read-only handle closed on exit
other plugins:   none (or list + hashes + uninstall path)
```

A probe that writes into the game install is a different experiment: stop, amend the
boundary and manifest first.

## Observation log scaffold

One record per experiment, stored under `planning/p4-r1-observations/` at run time and
pinned like every report:

```json
{
  "experimentId": "p4-r1-<slug>",
  "session": "p4-live-<16 hex>",
  "build": "3.0.5832351",
  "catalog": "stock251",
  "snapshot": "207aaafddfd63b7f9cbc1e0ee4b8e5df0ad271d5dd5418093284173c99611dff",
  "generation": "499bcbf9209296e614c73ed189558dfe158439a2191ab457f0416eae1421af77",
  "exeSha256AtLaunch": "d9e567071cf23b4d...",
  "manifest": {"probe": "tools/p4_live_probe_<slug>.py", "sha256": "...", "uninstall": "delete the probe file; zero install"},
  "events": [{"at": "ISO-8601Z", "kind": "preflight-pin|launch|attach|resource-load|visual-check|stop", "detail": "..."}],
  "verdicts": {"subject": "observed|contradicted|unobserved|dropped|unmapped",
                "controlPositive": "...", "controlNegative": "..."},
  "notes": ["owner visual verdict, in their words, pinned to the session"]
}
```

`dropped` events record their cause; `unmapped` events record the raw payload.

---

## Experiment 1 — lip-sync map selector (13,180 rows)

1. **Probe:** log every `.anims` resource load and every lip-sync map lookup during the
   scene; record whether the subject key (`depot:1000576166128932167`, the absent
   `versions\gold\…\teddy.anims`), the twin (`depot:6405265270661032073`,
   `base\localization\en-us\lipsync\…\q114_09a_construction\teddy.anims`) or neither loads.
2. **Reach.** Main quest `q114`, scene `q114_09a_construction` (the `versions\gold`
   revision — scene `depot:17257442797747414598`, actor index 5, slot 5, voice
   `1537319182029307904`; the English map row sits at entry 2474 of the current-stem
   scene `depot:12888370076744619739`). Play the quest to the conversation and let the
   Teddy lines play.
3. **What the owner watches:** whether Teddy's mouth moves in sync with his lines.
4. **Verdicts.** `observed` = both controls behaved and Teddy's lip-sync plays (twin
   loaded in the log). `contradicted` = controls behave but no lip-sync and no twin load.
   `inconclusive` = the scene/actor is unreachable in a normal playthrough.
5. **Positive control:** any current-scene conversation whose lipsync import is
   map-covered (e.g. any non-`versions` scene from the 4,601 `covered` class).
   **Negative control:** a scene whose import has no map row and no twin.

## Experiment 2 — material-override inheritance (1,690 rows)

1. **Probe:** log texture loads/failures around the subject key
   (`depot:10000091156986136612`, the absent `rt_2lanes_highway_10m_no_barrier_side_l_e.xbm`)
   and the ancestor texture's key.
2. **Reach.** The subject is a Night City road-surface texture under sector
   `_external\proxy\1178130208`. Travel the matching highway stretch and frame the road
   surface the material belongs to.
3. **What the owner watches:** the road surface at that spot — ancestor texture visible,
   or empty/default/untextured parameter.
4. **Positive control:** a nearby road stretch whose override texture is present.
   **Negative control (reference):** the parent material's parameter value — what the
   inherited value should look like.

## Experiment 3 — mesh proxy substitution (418 rows)

1. **Probe:** log mesh loads/failures for the subject key
   (`depot:10271619340981373282`, the absent `l1_formal_04_rich_03_m` proxy mesh) and the
   appearance-sharing sibling's supplied mesh.
2. **Reach.** Equip the formal legs clothing item `l1_formal_04_rich_03_m` (player
   wardrobe; the appearance the proxy fields belong to).
3. **What the owner watches:** the item's first-person/third-person presentation —
   normal mesh behavior, or the missing-proxy presentation established by the negative
   control.
4. **Positive control:** an appearance whose proxy mesh is present. **Negative
   control:** the same appearance family with the proxy field verified absent.

## Experiment 4 — atlas slot selection (215 rows)

1. **Probe:** log texture loads/failures for the subject key
   (`depot:10143588524992009886`, the absent `atlas_base_milit_hd.xbm`) and the
   alternate numbered slot's supplied texture.
2. **Reach.** Any device UI surface that uses the base military device widget library
   atlas (the `milit` device skin family — e.g. a corporate/kitsch-adjacent device panel
   that binds this library).
3. **What the owner watches:** whether the device panel renders its military-skin
   imagery (alternate slot) or an empty/unskinned slot.
4. **Caveat pinned in the record:** the selected resolution can change the request —
   record the game's render resolution for the session.
5. **Positive control:** a device whose atlas textures are all present. **Negative
   control:** a binding with no supplied slot anywhere.

---

## After every experiment

1. Save the observation record under `planning/p4-r1-observations/<experimentId>.json`.
2. Update the affected classification class per the review rules — a single `observed`
   result moves the class (per-row verdicts stay keyed to the session pin).
3. Regenerate the classifications, run the full suite, refresh the baseline
   (`handoff.py --refresh`), `team.py check`, and record the session in `HANDOFF.md`.
4. `unobserved` never becomes "impossible"; a `contradicted` result is published as-is.
