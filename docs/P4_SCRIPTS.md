# EDGEdb · Compiled gameplay scripts

Script checks and fingerprints (`planning/p4-scripts.json`) · Animation, rigs and visibility (`planning/p4-motion.json`) · Local symbol index (`.local/structures/p4-scripts.sqlite`)

## Follow one effect through two kinds of calls

On stock 2.51 open symbol **127702**, `ApplyStatusEffectEffector.ActionOn`. At byte **14,847,785** the compiled call names function index **127700**, `ProcessAction(owner: ref:GameObject)`. This gives an exact target, even when another class has a similar function name. Selecting the function's callers follows the same link in reverse.

From `ProcessAction`, the call at **14,847,722** leads to `ApplyStatusEffect`, function **127688**. At byte **14,847,055** the instruction requests `GetCount` on the current object. Its declared class is `ApplyStatusEffectEffector`. Two implementations of the compiled signature remain plausible.

| Owner | Function in 2.5 | Function in 2.51 |
|---|---:|---:|
| ApplyStatusEffectEffector | 127678 | 127708 |
| ApplyStatusEffectBasedOnStatEffector | 128288 | 128285 |

The second owner inherits from the first. Both methods take a game instance and entity ID and return an unsigned 32-bit count. A concrete receiver instance would be needed to pick the implementation. The index preserves both in each direction. In 2.5 the control callers are **127672** and **127658** respectively. Their offsets and native boundaries are stored separately.

## What the scan covers

Each installed build supplies one fingerprinted `r6/cache/final.redscripts` file containing stock gameplay metadata. The pass reads those two exact paths. Only the registered cache path is eligible. A script cache covers the installed build and has no separate base-only edition switch. The script receipt (`planning/p4-scripts.json`) includes SHA-256 for the inputs and the archive snapshot used for each.

| Stored or derived evidence | 2.5 | 2.51 |
|---|---:|---:|
| Definitions excluding the slot-zero sentinel | 209,156 | 209,168 |
| Class declarations | 9,977 | 9,976 |
| Source file descriptors | 2,210 | 2,210 |
| Functions | 53,875 | 53,875 |
| Functions with decoded bodies | 38,108 | 38,109 |
| Native declarations | 15,011 | 15,010 |
| Explicit base-method pointers | 1,492 | 1,492 |
| Callback declarations | 7,376 | 7,377 |
| Decoded instructions | 1,447,191 | 1,447,598 |
| Direct call sites | 230,133 | 230,185 |
| Direct sites reaching native declarations | 165,592 | 165,615 |
| Virtual call sites | 8,978 | 8,979 |
| Sites with a receiver class recovered | 8,376 | 8,377 |
| Sites narrowed by the receiver hierarchy | 5,483 | 5,484 |
| Virtual calls retaining multiple declarations | 3,548 | 3,548 |
| Field operands | 136,585 | 136,649 |
| Definite assignment destinations | 30,980 | 31,002 |
| TweakDB operands | 5,260 | 5,261 |
| Resource operands | 175 | 173 |

The body counts need not add to the native counts to cover every function. A declaration may have no stored body and no native flag. Source descriptors and line numbers come from metadata. No source text is reconstructed.

### How to interpret a result

* A **direct** instruction stores an exact function index. A **virtual** instruction stores a dispatch key including the compiler's overload suffix when present. Exact key equality identifies the initial declaration set. For known receiver types the resolver keeps the nearest declaration in the ancestry and matching declarations in the receiver subtree. A class name alone never creates an edge.
* The resolver checks enclosing bytecode context ranges. It can use implicit self, local and parameter types, casts, typed fields and agreed return types. Complex receivers retain all compatible keys. No virtual site in these builds was left without a candidate. One retained entry still describes static evidence. Candidate rows reference the specific class and offset. Each site gives the receiver, the original match count, the retained count and its evidence. A class hierarchy can support alternatives even when the method's explicit base pointer is absent.
* **Write** identifies a direct or context-qualified assignment destination. **Read candidate** retains every other field use, including possible output parameters or mutations through a reference. The access index can be followed by field or by caller.
* The labels **subscription**, **unsubscription**, **dispatch** and **constructed** identify method-name patterns at actual invocation sites. Constructors, callback flags and name literals offer separate clues. They do not establish listener registration, event delivery or dynamically generated values. Native declarations mark the boundary of observable implementation.
* TweakDB constants come from typed operands and retain the exact string and decimal ID. Resource keys use the stored UTF-8 path. CName constants have no inferred record ID. `outerSite` is the nearest enclosing invocation, when present. The importer checks call lengths and parameter endings in the VM's address space independently of file bytes.

## Phase 3 questions revisited

### Animation overrides

Motion evidence (`planning/p4-motion.json`) checks all **299** assignment variable names in 2.5 and **300** in 2.51 against populated `animationWrapperOverrides` arrays from both AI actions and gameplay logic packages in both editions. In each build 60 names have a corresponding override value. Separately, 59 occur as CName literals inside weight calls. These categories can overlap. The JSON retains all assignment profile IDs, exact array rows, record offsets and source identities. `overrideRows` contains zero-based indexes into that build's `wrappers.overrides`.

In each expansion-inclusive cache, eight actions explicitly list `OdaCybMalfunctionWrapper`. Three belong to Oda. The names are `SprintToTargetLos`, `SprintToTargetMelee` and `SprintToMovementDestinationNoSandevistan` under `OdaBoss`. The other five carry the same string under different boss records. Action selectors and prerequisite links are retained. In the compiled `TweakAIActionAbstract` logic, activation and deactivation inspect the override count and supply weights **1.0** and **0.0**. The setter reads the AI action's list and calls the weight helper for the owner and items. That helper calls the native event queue.

Oda's status callbacks separately pass **OdaSearchingCustom** to the weight helper. This prevents an unrelated Oda callback from being mistaken for proof that the malfunction wrapper was active. The priority-90 animation assignment (`artifacts/AnimationSelection.html`) now has a plausible input path. No executed jump, selected priority or live wrapper state was observed.

### Skeleton comparisons

The pass checks all routes with no rig link or missing weighted names against complete uses with the **same mesh and geometry record**. Of 8,973 weighted gaps in each build, 5,897 have such a comparison. A candidate supplier must carry all names of a particular missing set in one rig under an already complete route. This is a comparison for investigation. It does not add a binding to the original host.

All ten animation-set gaps on Evelyn's coat shadow mesh occur on **Q303 Paradise crowd templates**. In six complete uses of that geometry, `woman_base_deformations.rig` supplies the four missing shoulder joints. Their absence on the ten routes remains explicit. The JSON gives the ten entity paths, mesh offsets, package IDs and comparison routes. Use the rig reader (`artifacts/RigSelection.html`) to inspect the corresponding host.

### Visibility switches

The forced-visibility manager contains both true and false calls to each of `AnimationSystem.SetForcedVisible` and `SetForcedVisibleOnlyInFrustum`. The native boundary prevents a conclusion about a drawn frame or shadow. The separately withheld 435 slots across 17 component routes come from three mesh payloads. Thirteen routes have 27 material entries for 18 chunks. The remaining four have 21 for 20. No ordinal binding was manufactured for unequal lists. The motion report includes every affected route, original mask and chunk role.

## Query and reproduce

Run from the EDGEdb folder. Searches accept class names, qualified methods, signatures and literal IDs. `--limit` is 1–100 and `--offset` starts at zero. The symbol detail applies that page to each list independently. Each returned call keeps its full candidate set. Use `totals` to request more.

```powershell
python.exe tools/p4_scripts.py --search ApplyStatusEffectEffector.ActionOn
python.exe tools/p4_scripts.py --detail 127688 --catalog stock251
python.exe tools/p4_scripts.py --search tweak:91301791029
python.exe tools/p4_scripts.py --check
python.exe tools/p4_motion.py --check
```

For a rebuild, first regenerate the stock structures, equipment, visibility, animation and rig indexes described in the [selection guide](SELECTION.md). Run `python.exe tools/p4_scripts.py --build` followed by `python.exe tools/p4_motion.py`. The script builder writes a private SQLite stage, checks it and replaces the old file once both catalogs have been read. Use `--check` to compare the script receipts against the actual stock files and verify the two control operands independently. The motion check rescans its inputs and compares the full result. The Python reader `edgedb.p4_scripts` checks the active generation and archive snapshot on each request. It serves the pinned graph offline and does not rehash game files on every query.

The [REDS definition layout](https://github.com/jac3km4/redscript/blob/master/crates/io/src/definition.rs) and [bytecode instruction layout](https://github.com/jac3km4/redscript/blob/master/crates/io/src/instr.rs) informed this independent Python reader. The importer targets the two local v14 caches. It validates seven directory CRCs, contiguous definition bounds, function metadata, serialized and loaded instruction lengths, and call targets. Unsupported or inconsistent layouts stop the import.
