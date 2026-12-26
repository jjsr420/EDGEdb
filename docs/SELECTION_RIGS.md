# Phase 3 · Host-specific rig selection

Open the EDGE reader (`artifacts/RigSelection.html`) · Selection dashboard (`artifacts/Selection.html`) · Build summary (`planning/selection-rigs.json`) · Private SQLite evidence (`.local/structures/selection-rigs.sqlite`)

**Every recorded host supplies all required bone names for 1,006 of the 1,205 previously host-dependent routes in each build. The other 199 have a mixture of complete and incomplete hosts.** None requires combining mutually exclusive hosts to obtain its reported match. A match means the stored rig paths contain the mesh's positive-weight bone names. It cannot establish which template the game chooses, whether a component is activated or how it deforms.

## Read a concrete route

The reader starts on the 199 mixed cases. Enter `#523987` on 2.51 or `#36485` on 2.5. The Silverhand shoe component in `ma_q116_01_saul.app` binds to `root`. Of its 17 template contexts only `base\quest\secondary_characters\saul.ent` supplies all eight positive-weight names. In the first host a corpse component named `root` has no explicit rig. Change **Individual host** to compare the component types, IDs, files, source rows and rig paths. Save trace JSON includes every recorded host for the selected route.

To see another discovery choose **no identified rig** as the previous finding and **all hosts** as the current coverage. This displays 5,593 routes per build whose skeleton is reached through an instanced animation component. Changing the coverage to **weighted names missing** shows ten more routes. All ten point to Evelyn's coat fur shadow mesh. Its four outstanding shoulder joints are `l_SHL_0_JNT`, `l_SHL_1_JNT`, `r_SHL_0_JNT` and `r_SHL_1_JNT`. The links to the animation set show the exact byte of the stored rig field.

## Census

The unit is one physical mesh component occurrence. A host check pairs that occurrence with one stored definition and root context from the earlier component index. A standalone package uses its local context. Physical copies remain separate. The same package can participate in many routes.

| Measurement | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Mesh routes | 483,947 | 488,281 |
| Individual host checks | 1,996,886 | 2,001,231 |
| Full coverage in every host | 148,593 | 148,587 |
| Full coverage in some hosts | 199 | 199 |
| Rig reached with remaining weighted names | 8,973 | 8,973 |
| No rig link found | 157,586 | 160,773 |
| Weight evidence withheld | 17,407 | 17,738 |
| No recorded skinning binding | 151,189 | 152,011 |

Of the earlier host-dependent routes, 104 with previously missing names and 902 with unresolved bindings have full coverage. Another eight and 191 respectively work in only some hosts. The direct and shared-graph passes from the earlier study retain their full matches. These counts describe each build independently.

| Reason to withhold a route | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Weight sum or zero-sum exception | 15,885 | 16,214 |
| Mesh payload unavailable to this route | 1,260 | 1,261 |
| No verified positive weights | 236 | 237 |
| Positive bone index outside the mesh table | 26 | 26 |

The mesh record retains the reason, counts by chunk status, individual failed chunk offsets and measured bounds. Positive names from valid chunks can be present on a withheld route. Branch measurements on those partial names are diagnostic only. The checked flag and route status govern the reported coverage.

## How a binding is tested

1. Read each package's stored skinning name and compiled object index. Preserve component identity, package, object, binding offset and mesh offset. Compare that exact name against the component instances in the child, definition and recorded root. Collapse repeated package references within a context. Keep separate objects even if their IDs coincide.
2. For a named rig, follow the stored control and parent transform graph from that specific instance. Omit an edge if more than one component instance has its destination name. Each build has 68 such edge occurrences. Across 4,049 routes, 262,232 host checks encounter multiple same-name instances. In 261,154 of these checks the instances share one nonzero ID. An ID alone does not establish precedence. Each candidate path must independently cover every required name to count as complete.
3. Re-read the compiled external, placeholder and instanced animation objects from packages checked against their archive and package digests. Across both catalogs there are 10,498 distinct package objects in these classes. A named external link can point to another package in that host. Repeated references terminate at a visited object. No checked route gained full coverage through an external link in these catalogs. For a binding spelled `Component` with no exact instance, an unnamed external object is displayed as a lead. No implicit match receives coverage credit.
4. For `entInstancedAnimationComponent`, follow the explicit `animations` import. Inspect every installed set provider and require an `animAnimSet` root with a stored `rig` field for a rig link. Per build, 692 such component fields led to 104 different sets and 104 rig fields. Preserve archive row, byte offset and target key. The earlier unidentified population gains 5,593 full matches and ten incomplete links.
5. Test exact positive-weight bone names against the graph of each candidate. Hierarchy, reordered-token and punctuation-folded spellings remain separate leads. A candidate cannot fill a gap in another branch. No runtime winner is assumed.

## Rebuild and query

Run from EDGEdb with the stock structural generation and its impact, components, materials, geometry, contexts, packages and skinning indexes present.

```powershell
python.exe tools/selection_rigs.py
python.exe -m unittest tests.test_selection_rigs
node.exe tools/check-selection-rigs.cjs
```

The build caches the verified package projection under matching generation and snapshot pins. It stages SQLite independently and checks the route census, host counts and database integrity before publication. Use `--reader` to republish the offline files from the matching database or `--template` to refresh only the HTML. Keep `artifacts/rig-selection/` beside the reader. The browser reads local compressed script files and loads route details in small batches. Following a source link requires the local EDGEdb explorer. The browser tests use Playwright and Chrome offline.

The private database preserves the upstream route ID. Read the summary in `metadata` and use `route.scope → scope.id` and `route.geometry → mesh.id`. Decompress `scope.variants`, `route.detail`, `mesh.detail`, `source.files` and `animation.proof` as zlib JSON. Host and branch indices line up in the variant and verdict arrays. Join `source` by catalog and package ID. Resolve names through `resource` by catalog and key. A missing scope indicates no binding. The reason column gives the most frequent observed method for a route or its withholding reason. Consult the individual paths before drawing conclusions about a specific host.

```sql
SELECT cat, rid, component, coverage, hosts, k, sid, ordinal, chunk, obj, bindAt
FROM route
WHERE previous = 'context dependent' AND status = 'some hosts'
ORDER BY cat, rid;
```
