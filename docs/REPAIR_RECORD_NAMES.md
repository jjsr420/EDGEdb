# Record-name repairs (offline, evidence-backed)

- Version `repair-record-names-1`, generation `499bcbf92092...`; `runtimeClaimsMade = false`.
- The stock study tables are not mutated: repairs live in the repair layer (s_repair_record_names) so a stock re-import keeps them.

## 1. Applied names (163 rows over 72 records)

Every cache that contains a record gets the same name. Evidence classes:

| ID | Kind | Name | Basis | Editions applied |
| --- | --- | --- | --- | --- |
| `108939230060` | Item | `Items.BoarCarverWeaponMod` | member keys verified | stock251/ep1 |
| `139981608560` | GameplayLogicPackage | `Items.BoarCarverWeaponModAbility` | member keys verified | stock251/ep1 |
| `148100334904` | RPGDataPackage | `Items.Preset_Sword_Witcher_inline5` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `155460560817` | HitPrereqCondition | `BaseStatusEffect.CombatFood3_inline6` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `155779389223` | StatusEffectUIData | `BaseStatusEffect.CombatFood3_inline7` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `163835592514` | HitPrereqCondition | `NewPerks.DualWieldingHitPrereq_inline4` | member keys verified | stock251/base, stock251/ep1 |
| `164590489556` | HitPrereqCondition | `NewPerks.DualWieldingHitPrereq_inline5` | member keys verified | stock251/base, stock251/ep1 |
| `164638378957` | HitPrereqCondition | `NewPerks.DualWieldingHitPrereq_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `166635444855` | HitPrereqCondition | `NewPerks.DualWieldingHitPrereq_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `171817872718` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline4` | member keys verified | stock251/base, stock251/ep1 |
| `171942535525` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline8` | member keys verified | stock251/base, stock251/ep1 |
| `172315103235` | HitPrereqCondition | `Items.SihilSwordWeaponModAbility_inline9` | member keys verified | stock251/base, stock251/ep1 |
| `173572939925` | HitPrereqCondition | `Items.SihilSwordWeaponModAbility_inline8` | member keys verified | stock251/base, stock251/ep1 |
| `173699652033` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `173780737496` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline5` | member keys verified | stock251/base, stock251/ep1 |
| `174188973458` | HitPrereq | `Items.SihilSwordWeaponModAbility_inline6` | member keys verified | stock251/base, stock251/ep1 |
| `174351842548` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline7` | member keys verified | stock251/base, stock251/ep1 |
| `175695661179` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `175984606468` | HitPrereqCondition | `Items.SihilSwordWeaponModAbility_inline7` | member keys verified | stock251/base, stock251/ep1 |
| `176463997804` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline18` | member keys verified | stock251/base, stock251/ep1 |
| `176624543559` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline14` | member keys verified | stock251/base, stock251/ep1 |
| `176964251805` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline20` | member keys verified | stock251/base, stock251/ep1 |
| `177249386507` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline21` | member keys verified | stock251/base, stock251/ep1 |
| `177835187911` | StatusEffect | `BaseStatusEffect.ValentinosFrenzyCooldown` | compiled literal | stock251/base, stock251/ep1 |
| `177849210833` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline15` | member keys verified | stock251/base, stock251/ep1 |
| `177969451976` | HitPrereq | `Items.BoarCarverWeaponModAbility_inline11` | member keys verified | stock251/base, stock251/ep1 |
| `178270515940` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline13` | member keys verified | stock251/base, stock251/ep1 |
| `178353207037` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline17` | member keys verified | stock251/base, stock251/ep1 |
| `179249388650` | GameplayLogicPackage | `NewPerks.Cool_Central_Milestone_2_inline8` | member keys verified | stock251/base, stock251/ep1 |
| `180148160107` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline16` | member keys verified | stock251/base, stock251/ep1 |
| `180233896562` | HitPrereqCondition | `Items.BoarCarverWeaponModAbility_inline12` | member keys verified | stock251/base, stock251/ep1 |
| `185014549248` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_Healing_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `186358370191` | Effector | `BaseStatusEffect.BoarCarver_Healing_inline7` | member keys verified | stock251/base, stock251/ep1 |
| `187965324288` | ApplyStatGroupEffector | `BaseStatusEffect.ValentinosFrenzySE_inline7` | member keys verified | stock251/base, stock251/ep1 |
| `188767539742` | IPrereq | `BaseStatusEffect.BoarCarver_Healing_inline8` | member keys verified | stock251/base, stock251/ep1 |
| `189474167529` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_Crippled_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `193329873683` | ConstantStatModifier | `BaseStatusEffect.Triple_Tequila_Stack_inline9` | family hash + named neighbours | stock251/base, stock251/ep1 |
| `193378212964` | ApplyStatGroupEffector | `BaseStatusEffect.BoarCarver_Crippled_inline20` | member keys verified | stock251/base, stock251/ep1 |
| `194226442322` | HitPrereqCondition | `NewPerks.DualWieldingRangedKillPrereq_inline4` | member keys verified | stock251/base, stock251/ep1 |
| `194341082187` | HitPrereq | `NewPerks.DualWieldingRangedKillPrereq_inline0` | member keys verified | stock251/base, stock251/ep1 |
| `194492409053` | HitPrereqCondition | `NewPerks.DualWieldingRangedKillPrereq_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `194612256964` | HitPrereqCondition | `NewPerks.DualWieldingRangedKillPrereq_inline5` | member keys verified | stock251/base, stock251/ep1 |
| `195894797873` | Vehicle | `Vehicle.vehicle.q304_spaceport_ow_vehicle_001` | dictionary hash + family/member keys verified | stock25/ep1, stock251/ep1 |
| `196069606897` | HitPrereq | `NewPerks.DualWieldingRangedKillPrereq_inline3` | member keys verified | stock251/base, stock251/ep1 |
| `196791498087` | HitPrereqCondition | `NewPerks.DualWieldingRangedKillPrereq_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `199882054124` | Effector | `BaseStatusEffect.BoarCarver_Hemorrhage_inline5` | member keys verified | stock251/base, stock251/ep1 |
| `201755258211` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_Hemorrhage_inline0` | member keys verified | stock251/base, stock251/ep1 |
| `204281491200` | WeaponSafeModeBound | `Vehicle.v_sport2_quadra_type66_avenger_inline19` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `204529959477` | VehicleBurnOut | `Vehicle.v_sport2_quadra_type66_sampson_inline50` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `211474328681` | GameplayLogicPackageUIData | `EquipmentGLP.SubsequentHacksStartsTracing_inline0` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `220202831858` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_CrippledLegLeft_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `221506381814` | Character | `Character.mq062_arr_ncpd_police_ranged2_saratoga_ma` | member keys verified | stock251/base, stock251/ep1 |
| `221913476830` | Effector | `BaseStatusEffect.BoarCarver_CrippledLegLeft_inline3` | member keys verified | stock251/base, stock251/ep1 |
| `222735752776` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_CrippledLegLeft_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `224059793468` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_CrippledLegRight_inline1` | member keys verified | stock251/base, stock251/ep1 |
| `226325197190` | GameplayLogicPackage | `BaseStatusEffect.BoarCarver_CrippledLegRight_inline2` | member keys verified | stock251/base, stock251/ep1 |
| `226354090046` | Character | `Character.mq062_cpz_ncpd_police_ranged2_lexington_ma` | member keys verified | stock251/base, stock251/ep1 |
| `226644410640` | Effector | `BaseStatusEffect.BoarCarver_CrippledLegRight_inline3` | member keys verified | stock251/base, stock251/ep1 |
| `227524172149` | Character | `Character.mq062_arr_ncpd_police_ranged2_lexington_ma` | member keys verified | stock251/base, stock251/ep1 |
| `228709083084` | SeatState | `Vehicle.vehicle.q304_spaceport_ow_vehicle_001_inline2` | dictionary hash + family/member keys verified | stock25/ep1, stock251/ep1 |
| `229174101673` | Character | `Character.mq062_arr_ncpd_hwp_gunner2_defender_mb_rare` | member keys verified | stock251/base, stock251/ep1 |
| `230553667296` | VehicleDefaultState | `Vehicle.vehicle.q304_spaceport_ow_vehicle_001_inline0` | dictionary hash + family/member keys verified | stock25/ep1, stock251/ep1 |
| `231275427446` | SeatState | `Vehicle.vehicle.q304_spaceport_ow_vehicle_001_inline1` | dictionary hash + family/member keys verified | stock25/ep1, stock251/ep1 |
| `231620499762` | Character | `Character.mq062_gle_ncpd_police_ranged2_copperhead_wa` | member keys verified | stock251/base, stock251/ep1 |
| `231891914839` | Character | `Character.mq062_arr_ncpd_police_ranged2_copperhead_ma` | member keys verified | stock251/base, stock251/ep1 |
| `238494384710` | Character | `Character.mq062_arr_ncpd_inspector_ranged1_lexington_ma` | member keys verified | stock251/base, stock251/ep1 |
| `240042415683` | BuildProficiency | `ProgressionBuilds.VHard_50_DualWield_SemiAuto_inline110` | family hash + named neighbours | stock251/ep1 |
| `254170342299` | GameplayLogicPackageUIData | `EquipmentGLP.SubsequentHacksWillNotBumpTheRevealBar_inline0` | dictionary hash + family/member keys verified | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `317398111592` | GOGReward | `CPGOGRewards.twitch_drops_patch2400_unique_paintjobs_quadra_turbo_rebecca` | compiled literal | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `322844813388` | GOGReward | `CPGOGRewards.twitch_drops_patch2400_unique_paintjobs_quadra_turbo_entropism` | compiled literal | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `324773892911` | GOGReward | `CPGOGRewards.twitch_drops_patch2400_unique_paintjobs_quadra_turbo_neokitsch` | compiled literal | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |
| `342180602549` | GOGReward | `CPGOGRewards.twitch_drops_patch2400_unique_paintjobs_quadra_turbo_neomilitarism` | compiled literal | stock25/base, stock25/ep1, stock251/base, stock251/ep1 |

- **compiled literal**: the name occurs verbatim as a compiled script literal (symbol + offset pinned in planning/p4-spellings.json).
- **dictionary hash + family/member keys verified**: the compiled-script dictionary holds a string whose TweakDBID hash equals the record ID; the record is hash-proven as `base_inlineN` of a named base, the neighbouring inlines exist as named records with the continuing kinds, every stored member flat hashes to `name.field`, and all editions listing the ID propose the same name with no competitor.
- **member keys verified** / **family hash + named neighbours**: an inferred-tier proposal (weapon sibling, inline ordinal, quest prefix, ...) that independently passes the same hash checks. The proposal origin rule is pinned in the row evidence. 56 of the 146 inferred proposals passed; 90 remain proposals, 0 failed, 0 competed.
- **named in another stock cache**: the ID is already named in another edition of the stock caches (observed, not inferred).

## 2. Synthesized record row

- `91068214685` -> `RTDB.NewPerkLevelData` — the compiled-script dictionary holds exactly this ID -> name entry (at 7400599).
- No cache owns the record; the row is synthesized in the repair layer only.
- The four NewPerks.Tech_Central_Perk_3_3.levels[0] flats (one per cache, flat 162038506851, offsets pinned) now resolve to this row.
- The five associated unassigned flats stay in the labeling study; this repair does not relabel them.

## Limits

- The stock study tables s_p4_records.* are not mutated; repairs live in the repair layer.
- No runtime behavior is claimed: a name or record row does not prove playback, dispatch or effects.
- The remaining unnamed 2.51 EP1 definitions keep their proposal states: of the 146 inferred proposals, 90 did not verify and stay proposals. No proposal ever failed a check or competed with another.
- The five associated unassigned flats of the synthesized record stay unassigned in the labeling study.
