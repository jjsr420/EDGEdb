# EDGEdb · Comparing stock scripts

All changed bodies and unmatched signatures (`planning/p4-script-diff.json`) · [Purchase package evidence](P4_PERK.md) · [Call paths](P4_EXECUTION.md)

## The same number of declarations can hide changes

Each build contains 53,875 function declarations. Exact owner and rendered signature pair 53,860 of them. The other 15 keys on each side are listed individually. A signature edit can leave one key on each side. No duplicate keys required a tie-break. The comparison covers 38,108 compiled bodies in 2.5 and 38,109 in 2.51.

| Paired body measurement | Count |
| --- | ---: |
| Pairs inspected | 38,097 |
| Different serialized bytes | 37,211 |
| Differences explained by index or source-line shifts | 37,046 |
| Differences confined to numeric values of identically named enum members | 95 |
| Other normalized differences | 70 |
| Equivalent after resolving indices and ignoring line numbers | 37,932 |

The report includes all **165** normalized differences. A changed instruction, declaration flag or enum value alone cannot establish an observable gameplay change. Three declaration metadata differences are reported separately. Call counts are per body and retain direct names and virtual dispatch keys. They cannot identify which concrete class handled a call.

## A new reader for the purchase fact

The [earlier trace](P4_PERK.md) reaches the candidate fact `NeedFirstEquipDualWield` with value 1 on a 2.51 package. The purchase argument is true from `BuyNewPerk` and false from `OnRestored`. The stored package and the script class agree with a fact writer. Native effector dispatch is still unverified.

The 2.51-only `EquipmentBaseTransition.TryConsumeNeedFirstEquipDualWield` declaration is symbol **198325**. The direct call in `HandleWeaponEquip` is at byte **18779604**. Inside the enclosing branch, `isInCombat` and `preventFirstEquip` must be false. A left-hand weapon also requires a DualEquip request. The assignment to `firstEquip` uses short-circuit alternatives in order.

1. The request uses FirstEquip animation.
2. The static forceFirstEquip Boolean is true.
3. The request uses DualEquip and the helper returns true.
4. HasPlayedFirstEquip returns false.

If either earlier alternative succeeds, the expression can bypass the helper. In the helper, the positive-value test calls GetFact at 18782628. On success, SetFact at 18782655 receives the same name and zero, followed by a true return. The false branch skips the write. The receipt retains both zero operands as REDS opcode 3 and records the branch offsets. Another writer could supply the same fact. This does not show whether the package ran, whether this branch was reached or whether an animation played.

## How to audit

Run `python.exe tools/p4_script_diff.py --check` to recompute and compare. Omit `--check` to regenerate. Both stock bundles are read from their original pinned paths. The tool uses the earlier perk receipt and compiled call graph read-only.

Each function key includes owner, function name, rendered parameter names, modes and types, and return type. Repeated keys go into `collisions`. The reader rejects duplicate local or parameter names within a scope. It resolves symbol references, literal pools and virtual names before comparing bodies. The comparison keeps call flags, relative jumps, argument boundaries, constants, raw numeric enum values and unknown payload bytes. Source-line operands and absolute file positions do not determine equality. Each change gives both definition IDs, byte positions, normalized digests, first differing instruction and call-count changes. The separate `enumOnly` flag requires the same ordered instructions and member names throughout.
