# EDGEdb architecture

## One catalog for many clients

EDGEkit clients share local game catalogs. Each query pins one snapshot and can specify a gameplay cache edition. The registered builds are 2.5 (`stock25`) and 2.51 (`stock251`). One client can switch builds while another keeps inspecting its original snapshot.

| Component | Responsibility | Boundary |
|---|---|---|
| Source adapters | Match a registered executable version, check the selected files and read bounded ranges | Read-only access to registered inputs |
| Parser workers | Decode indexes, structures, symbols, relationships and domain rules | Isolated, cancellable jobs. No game installation changes |
| Catalog writer | Validate facts, index both directions, record coverage and publish snapshots | One publication coordinator. Readers retain the last valid snapshot |
| Query service | Resolve candidates, apply scenarios, find paths, compare views and explain evidence | Explicit version, resource budgets and supported capabilities |
| Clients | Present search, inspectors, maps, diagnostics and assistant queries | Depend on the published contract. No direct database writes |

The command line and the loopback service both read local SQLite catalogs. Standalone HTML readers present selected evidence offline. A live query to the local service adds access to the full indexes. Each result identifies its snapshot so clients can detect stale evidence.

The [game register](../edgedb/game-builds.json) names 57 archives and three gameplay caches for each supported build. The stock reader checks full-file SHA-256 values and rejects missing or redirected inputs. An approved spelling dictionary can supply candidate names. It cannot add physical providers. The calibration report (`planning/calibration.json`) compares the published inventories and reference checks with pinned results.

Archive source names in `sources.name` are relative to `archive/pc/` (for example `content/basegame_1_engine.archive`). Profile keys in `game-builds.json` use the full relative path (`archive/pc/content/basegame_1_engine.archive`). To join the two, add the `archive/pc/` prefix to `sources.name`; do not compare bare filenames. Calibration asserts all 57 mappings for each build. The `names` table stores candidate spellings and can contain several rows for one key. Count its rows, distinct `k` keys and named provider IDs separately; provider coverage uses distinct provider IDs, not `names` row counts.

CR2W import-table rows and archive dependency rows are different evidence. On the pinned builds, every archive dependency row matches exactly one flag-0 header import by archive, physical row, target and repeat occurrence. Flag-4 entries and flag-8 embedded entries are header-table rows with other roles and do not represent archive dependencies. Phase 2 records the composition and mapping digest; new catalogs also store the pair in `edges.corresponds`.

## Identity and storage

Separate the thing being discussed from the copies that can supply it. A depot path can have many archive entries. A named event can have several consumers and a name with no resolvable path. A local component has meaning within a particular resource.

### Proposed logical tables

| Family | Core data | Required lookup |
|---|---|---|
| Snapshot and source | Build, packs, scope, source fingerprint, parser and rule versions | Exact snapshot and comparable predecessors |
| Provider | Archive entry or cache, row ordinal, segment ranges, sizes, stored digest | Every physical occurrence including repeats |
| Identity and alias | Namespace, exact key, candidate name, spelling, origin, dictionary version | Name to candidate IDs and ID to all spellings |
| Object and location | Owning provider, local identity, class, chunk, property path, array index, source span | Original field behind an edge |
| Relationship | Source object, verb, target key, occurrence location, condition and evidence IDs | Outgoing and incoming edges with the same occurrence ID |
| Rule and expression | Typed operator, operands, ordering, source location, applicable versions | Conditions along a path and inputs still needed |
| View and resolution | Snapshot, game version, cache edition, language, candidate list and rule | Effective provider with reasons or explicit ambiguity |
| Job and coverage | Input, parser, attempt, checkpoints, eligible count, result, faults | Completeness by source, family and relation |
| Observation | Optional session, scenario, build, sequence, timestamp, shortfalls | Scoped evidence alongside static predictions |

### Identity rules

- Keep depot IDs, TweakDB keys, CNames, localization keys, entity IDs, script signatures, audio IDs and local handles in separate namespaces. Store bit width and original representation where available.
- Use lossless fixed-width values internally and strings at JSON boundaries. Test IDs above the safe JavaScript integer range. Keep unknown IDs addressable. A guessed name never overwrites an identifier.
- Distinguish a repeated archive row from a different physical provider or an identifier collision. Preserve all providers until a supported rule selects one. Mark unknown precedence explicitly.
- Treat local handles and array positions as snapshot-specific. Cross-build matching requires a stable identifier or a documented comparison rule. Mark weak matches as candidates.

### Storage decision

SQLite stores the local catalogs and dedicated indexes. Source and target indexes support reverse lookups. Integer keys support joins while original values remain lossless. Keep large payloads in their original sources and bound any decode cache. Consider partitioning or another engine when measured scale, concurrent access or query latency warrants it.

## Relationships and conditions

A relationship records **one occurrence**. Preserve both a file import and a decoded requesting field if both exist, and link them when their correspondence is known. In new catalogs, `edges.corresponds` stores the one-to-one link between an archive dependency row and its flag-0 CR2W import; existing pinned catalogs keep that mapping in Phase 2 (`planning/phase2.json`). Count distinct targets, referring objects and occurrences separately, and do not count the two evidence tables as independent relationships.

| Question | Example relations | Required evidence |
|---|---|---|
| What is stored here? | contains, embeds, inherits, overrides | Record, chunk or field identity |
| What is requested? | imports, references, binds, selects | Typed field, named selector or resource table |
| What can initiate it? | calls, emits, listens, routes, schedules | Call site, event track, socket or registration |
| Where can it appear? | places, instances, streams, spawns | Placement or spawning rule with source context |
| What supplies it? | provides, defines | Matching identity in a registered archive or cache, with edition and language where relevant |
| What happened in a test? | observed request, load or activation | Matching session evidence and collection scope |

Keep **evidence type**, **target resolution**, **condition result** and **observation status** independent. A directly decoded event may request an absent effect. A present effect might never be selected. A name match is a search result until a rule connects the two objects.

### Evaluation rules

Represent expressions as typed trees. Support comparisons, existence, membership, conjunction, disjunction and negation first. Record the input source and scope of each value. Use three-valued logic.

- For **all**, any false input excludes the branch. All true inputs qualify it. Otherwise the answer is unknown.
- For **any**, any true input qualifies the branch. All false inputs exclude it. Otherwise the answer is unknown.
- Negation preserves unknown. Unsupported operators, missing scenario facts and opaque engine decisions produce unknown with a reason.
- Compose conditions along each path. Retain different entry routes and their constraints. Ordered state changes require a state-aware traversal. Mark a path incomplete if the transition is unsupported.
- A qualifying path means the recorded predicates are satisfied. Scheduling, selection among alternatives and successful playback are additional questions.

The vendor template selects `vendor_ma_05` by name. This definition exists in the appearance resource on both builds. Two facial animation targets in these files lack matching archive entries. Neither the selector nor the missing targets establish that the game schedules a finisher for this character.

## Query contract

The current implementation is documented in the [local query guide](../docs/USAGE.md). The long-term target below extends that interface. Return the snapshot, view, scenario, evidence and coverage with every explainable result.

Keep a human explanation and the underlying facts together. Produce file descriptions, readable chains and downloadable reports from the same query data as the machine response. Distinguish a label inferred from a filename from a verified property. Preserve a way to inspect the original spelling, identifier, exact location, completeness and untested conditions.

| Operation | Intended answer |
|---|---|
| `capabilities` and `coverage` | Supported versions, indexed families, failures and limitations |
| `lookup` and `search` | Exact keys, aliases, type-filtered search and source candidates |
| `uses` and `usedBy` | Direct target and source occurrences with original locations |
| `explain` and `paths` | Bounded paths, selectors, evidence and missing inputs |
| `resolve` | Providers, effective value or ambiguity under a selected build and edition |
| `nearby` | Region matches, coordinate context and placement identity |
| `compare` and `impact` | Changes between pinned views and potentially affected consumers |

### Implemented path search

The Phase 2 reader enumerates simple paths by increasing length. At each length it walks one branch at a time in stable occurrence order, tracking the row position at each step. Each pass emits only paths of that exact length. Revisiting an earlier link counts against the work budget while cycle counts and path results are recorded only once. When a busy endpoint has over 200 neighbors and the other fits one page, the reader searches from the smaller end and restores the requested result order.

The continuation stores up to 12 active row positions, counters and representative unfinished and cyclic branches. The reader checks the continuation against the original snapshot, endpoints, direction, filters and scenario before resuming. The cursor is a portable position with a consistency checksum. It grants no access to new catalogs. Repeating a request from the same cursor is safe. A client appends only a successfully received page.

A query holds no graph-sized queue and writes no search session. Budgets cover link checks, returned paths, steps and elapsed time. A depth stop allows a longer pass unless the 64-step ceiling has been reached. Partial results keep explicit stopping reasons even at that ceiling. The [usage guide](../docs/USAGE.md) includes both human and machine examples.

### A real search result

Run `python.exe -m edgedb search stock25 "vendor appearance" --limit 1`. This excerpt preserves the exact key, stored path, display label and page boundary. The query can return more matching entries.

```json
{
  "contract": "0.1",
  "catalog": "stock25",
  "snapshot": "5a0690305c91cc6ce7333faa93f8ec885a614f7542ef0e387ed197b71404519a",
  "fieldCoverage": "separate-structure-index",
  "matches": [
    {
      "key": "depot:6983223067121973451",
      "name": "base\\characters\\appearances\\service\\service__vendor_ma.app",
      "title": "Vendor appearance options",
      "kind": "Appearance options"
    }
  ],
  "truncated": true,
  "observation": "untested"
}
```

Paginate by stable IDs within a pinned view. Limit depth, fan-out, result count, elapsed time and memory. Report truncation, cancellation and omitted branches. Detect cycles by object and relevant state. Keep the path into a cycle for inspection. Never claim a complete negative from a partial scan.

## Publication and integration

1. Capture an input manifest. Verify the input has not changed during reading. Requeue changed sources.
2. Stage rows under a new generation. Record completed ranges and rejected inputs. Validate counts, references, evidence links and schema compatibility.
3. Publish by switching the active generation atomically. Keep older generations available while clients hold them. A crash during staging leaves the published version unchanged.
4. Invalidate affected products when source bytes, dictionaries, decoders, editions or interpretation rules change. Compare incremental results with an independent clean rebuild.
5. Expose an explicit client refresh. A user must be able to compare the same query across generations before adopting a new result.

### Client responsibilities

Offer a TypeScript client, CLI output in JSON and a bounded read-only MCP adapter as candidates. Let editors render results using their own navigation and selection models. Negotiate capabilities before querying a domain. A missing service should leave the editor usable with an explicit unavailable state.

Map, terrain and character clients can consume indexed placements, appearance selections or script evidence independently through the public interface. Keep the source boundary the same for every client.

Keep the service machine-local by default. Limit callers to approved catalog operations. Keep arbitrary file access, raw SQL, deployment, game launch and global configuration changes outside the query interface. Export compact, inspectable reports with private paths and payloads excluded by default.
