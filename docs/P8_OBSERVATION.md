# P8.3 observation of RTDB.SquadFenceBase

The historical 2.51 session `p8-live-7f332395ec94` tested `p8-tdb-squad-fence-base` on build `3.0.5832351`. The observer read the live record map and both padding floats. The first attempt had used on-disk float bytes and was superseded by this session.

| Record | In live map | Inner | Outer |
| --- | --- | ---: | ---: |
| `Squads.OffensiveFence` | yes | 3.0 | 3.0 |
| `Squads.DefensiveFence` | yes | 1.0 | 1.0 |
| `RTDB.SquadFenceBase` | no | 0.0 | 0.0 |

The probe mirrored the typed lookup by reading the map. It did not invoke the engine getter or observe each consumer. The result supports the scoped record and value observation only. The public evidence omits process addresses, timestamps and personal machine data. [Report and reproduction](P8_REPRODUCTION.md).
