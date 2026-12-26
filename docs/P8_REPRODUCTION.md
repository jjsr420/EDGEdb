# Reproduce the historical P8 report offline

From the repository root, use Python and its standard library.

```sh
python -B tools/p8_report.py --public
```

This creates `planning/p8-exit.json` and `docs/P8_EXIT.md` from four small files
in [tests/fixtures/p8](../tests/fixtures/p8). It needs no game installation,
database, network, or access to saves. It refuses to replace a different report.
Use a fresh checkout if the destination already contains private evidence.

To verify the result without writing files, run the command below. It also
works before generation. It compares both regenerated outputs with pinned
SHA-256 digests and checks any corresponding files already on disk.

```sh
python -B tools/p8_report.py --public --check
```

Expect **5 of 5 report checks passed, 1 prediction observed and 14 unobserved**.
The five checks concern the historical approval and build, live controls,
isolation and cleanup, coverage of all predictions, and which rows carry a
runtime claim. Running them today verifies the saved evidence. The command
performs no new live observations.

## What happened on December 22, 2026

The session ran on stock **2.51**, build `3.0.5832351`, catalog `stock251`.
The 2.5 RedModFix comparison installation played no part in this observation.

1. [P8.1](../tools/p8_replay.py) assembled three high-impact hypotheses and
   twelve pilot cases from the static studies. The prediction fixture preserves
   their original order, IDs, expected outcomes and historical source references.
2. [P8.2](../tests/fixtures/p8/p8-boundary.json) recorded approval of one
   specific test, `p8-tdb-squad-fence-base`. [P8.3 preflight](../tools/p8_observe.py)
   compared the executable digest with the approved build, checked the plugin
   inventory and read the reference values from disk.
3. [Session p8-live-7f332395ec94](../tests/fixtures/p8/p8-observation.json)
   ran from 04:05:47 through 04:06:05 UTC. A read-only probe examined the
   loaded record map and both padding values on each of three records. It
   mirrored the lookup without calling the C++ getter. The two controls
   resolved and returned 3.0 and 1.0. The subject record was absent while both
   of its flat values were 0.0. This superseded an early sample during startup
   and an attempt that sourced the float values from disk.
4. [P8.4](../tools/p8_report.py) joined this single observation to its matching
   prediction. The [report builder](../edgedb/p8_report.py) kept the other
   fourteen unobserved. Later owner acceptance of four follow-up checks
   left these mechanical labels unchanged.

The archived probe matched the instrumentation digest recorded in the
observation. The checked-in probe has since changed. The fixture preserves
the digest from the recorded session.

## What is reproducible

The public Markdown matches the historical report byte for byte. The public
JSON preserves all 15 prediction rows, labels, live controls, build pins and
check outcomes. Its `reproduction` field identifies this offline reconstruction.
The inputs omit user paths, process addresses, save metadata and individual
plugin names. Only the historical isolation verdicts and plugin count remain.
The public JSON therefore has its own digest.

| File | SHA-256 |
| --- | --- |
| Public JSON | `a5d0e65f6ad6a599082d6f678cf31814fe607019f358e0288a6f54d224f7095c` |
| Historical Markdown | `2b93656c7204108301a557f7f238fe3e52cec6e1151c54d8d3aa3dc0aa834e9d` |
| Original private EDGEdb JSON | `1938f2dc6200a190f2229b9a0d3a5a57122363ee7fe9b093202989efcba5d6a2` |

## Check the separate synthetic replay

```sh
python -B tools/p8_replay.py --public --check
```

P8.1 uses synthetic events to test the evaluator, including dropped and
unmapped events. This command compares the complete synthetic result with
its original digest. To print that JSON to standard output, omit `--check`.
Synthetic labels never enter the P8.4 report.

## Public database recovery and the original study

The [public recovery downloads](FULL_DATABASE.md) preserve the P8 findings used
by PostgreSQL. The source ZIP contains portable importer inputs. The original
owner records, unredacted observations and local save details remain private.
Keep extracted release data in a separate directory from the checkout.
Use `--public` in the checkout for both offline commands above. The database
verifier [checks the P8 rows](FULL_DATABASE.md#check-the-result) as part of the
full restore or import.

The public fixture starts at the historical prediction rows. Its
`sourceEvidence` paths identify the original studies. The public replay
does not open those files or claim to regenerate the underlying studies.
The original prediction pack recorded EDGEcore hashes for
`trace-inkatlas.json` and `trace-anims-selection.json`. Their subsequent
schema prefix change to `edgedb.` changed both file digests while leaving the
trace data identical. The fixture excludes those obsolete file pins.

Only with the original private study, use `python -B tools/p8_report.py --check`
to compare the unredacted report against four inputs in `planning/`.
Omitting `--check` writes that private report. For a new private prediction
pack, `python -B tools/p8_replay.py` rebuilds the pack, synthetic replay and
HTML with the current source digests. Use a separate working copy to preserve
the historical inputs. The private `--check` still rejects mismatched hashes.
