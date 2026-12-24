# RED declarations

Run `python tools/types/build.py` at the EDGEdb root to regenerate
`.local/types/types.sqlite`. Requires the .NET 10 SDK and the pinned REDbridge
0.24.0 installation. Use `--bridge DIRECTORY` to select another directory
containing exactly the supported versions of WolvenKit.Core.dll and
WolvenKit.RED4.dll. The command checks both hashes, reads their metadata
without executing WolvenKit, validates counts and references, tests two
lookups, then atomically replaces the index. SDK outputs stay in the private
directory. There are no package sources or game installation writes.

Use `edgedb.types_index.type_summary()` for provenance, hashes and counts.
`describe_type('array:handle:entEntity')` returns wrapper information and
the declaration of the innermost RED type. Inheritance starts at the nearest
parent. Properties retain each declaring owner and duplicate names. Enum
values are decimal strings to preserve precision and aliases.

The index covers public managed IRedType implementations in
WolvenKit.RED4.Types and nested Enums declarations. Type kinds describe their
managed representation. For example, Vector3 appears as a class. Properties
come from RED name attributes. Ignored editor helpers remain available in SQL
with ignored=1 and stay out of the public property list. Ordinal, before and
after are annotations. They do not prove on-disk ordering, field presence,
dynamic editor patches or live runtime behavior. An unknown type may still
occur in game data.

SQL readers can query type_defs by name or parent, enum_values by owner,
and properties by target. For instance, this finds declarations referring
to CMesh, even through array or reference wrappers.

```sql
SELECT owner, name, type FROM properties
WHERE target = 'CMesh' AND ignored = 0 ORDER BY owner, position;
```
