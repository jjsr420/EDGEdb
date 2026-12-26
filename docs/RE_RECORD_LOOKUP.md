# EDGEdb · How the game reads RTDB fields and records

Inspect the 24 cases (`artifacts/FreshInstall.html#view=records`) · Native checks (`planning/re-record-lookup.json`) · Fresh cache rows (`planning/fresh-records.json`) · [Class survey](RE_CLASS_FIELDS.md)

**A field lookup can succeed when the corresponding record lookup fails.** The 2.51 executable contains separate paths for those operations. This accounts for the apparent contradiction in the earlier report. Whether a specific record exists in the live table depends on the state of that table when the caller runs.

## What the executable does

The checks below use the exact 2.51 x64 image named by SHA-256 in the report. EDGEdb read the executable as a file. The numbers refer to positions relative to the image. The analysis used local MSVC disassembly and a separate replay that verifies the inspected instructions, branch destinations, method registrations, strings and game cache entries. No code from the game was executed.

1. **Make a class field key.** The routine at `0x166b530` starts with `RTDB.`. Its name normalizer at `0x166b3e0` checks for a leading `gamedata` and a trailing `_Record` and trims them when present. It appends a separator unless the field already starts with a dot. The resulting key goes through the ID builder and flat lookup.
2. **Look up the stored value.** The routine at `0x157fa10` searches sorted eight-byte entries by the 32-bit name component and length byte. On success it reconstructs the value offset from the remaining three bytes. On a miss it returns zero. A caller caches the result on the field description. A separate construction path tests the cached value while preparing a target field. This supports a class-default role. The trace does not establish that any particular missing ID enters the construction path.
3. **Request an object.** The four directional squad fields have both weak-reference and handle getters. Both variants access the corresponding field slot. All eight and `GetSquadFenceBaseRecord` reach the same typed lookup. Its record-map routine at `0x157f2f0` checks the ID and returns an empty pair on a miss. The typed wrapper also returns an empty handle for an incompatible class. The checked routine does not choose the closest record by field similarity.
4. **Check other classes.** The same lookup and empty-handle branches occur in all nine inspected class-specific getter families for the 24 targets. A candidate class indicates which getter was tested. It does not establish the type of an absent row or demonstrate invocation by every caller.

## Three controls

| Check | Result |
|---|---|
| Actual class field reads | Three complete minimap keys appear literally in the executable. Their Float values read back as 650, 90 and 650 in each cache. Six script call sites use those keys and a vendor key. |
| Squad parameters | The default squad shares all nine stored entries with the class group. The player squad differs only in its script handler. Both listed squads and the class group supply four fence references each. |
| Fence padding | The two class fields both point to the same 0.0 value entry. The defensive and offensive records use 1.0 and 3.0. Substituting either would change the values. |

The code explains the existence of class-prefixed fields. It leaves the acronym's expansion, the live record table, caller handling of an empty result and the behavior of any active mission unverified. EDGEdb preserves the record gap and the successful field lookup as separate facts.

## Recheck locally

```powershell
python.exe -B tools/re_record_lookup.py --check
```

The verifier is pinned to the inspected image. A different executable requires a new inspection. It never changes executable bytes, starts the game or attaches to a process.
