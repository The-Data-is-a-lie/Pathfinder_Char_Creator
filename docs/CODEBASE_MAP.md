# Codebase map — "where do I find X?"

Read this BEFORE grepping around. Anchors are function/key names (grep those), never line
numbers. **Keep this file updated whenever files, pools, or pipelines move.**

## Pipeline (one character, end to end)

`Backend/main_test.py :: generate_random_char()` — the whole pipeline in one function, in order:
1. `CreateNewCharacter` (state object: `Backend/utils/createACharacter.py`; export via
   `export_list_dict` / `export_list_non_dict` into `character.data_dict`).
1b. **`phase_selection`** (`class_func/selection.py`) — resolves the optional `selection` request
   (a pinned build concept) onto `character.selection` before any class is picked. Absent → `None`
   and every chooser below takes its usual path; it draws nothing from the RNG either way. See
   "Where do I find selection mode?" below.
2. gender → region → race → name → `select_classes` (multiclass) → alignment → deity → body →
   mechanical flaws (`flaw_chooser`) → personality → `randomize_level`.
   **Region and race resolve client input through `util.py::slug`** (alphanumerics only, lowercased)
   onto the data files' exact key, plus `data.py::REGION_ALIASES` for the one client label that is a
   different name (`Grundykin Damplands` → `Grundy`). The **canonical spelling is the JSON key** —
   `data.py::regions`, the keys of `first_names_regions.json` / `last_names_regions.json` /
   `campaign_lore.json` — and that is what `character.region` holds and the payload emits. Never
   `.title()` it: that produced `Tal-Falko` / `Kaeru No Tochi`, which key nothing, so those NPCs drew
   names from a random other region. `validate_name_data.py` gates reachability (all ten, by name
   and by random draw) and the in-repo clients' option lists (`sheet.js`, `index.html`).
   Then **`phase_luck_stake`** (`class_func/luck.py`) — luck's INTENT only: type, buy-or-sell,
   magnitude, a seller's bonus feat slots, and the reserved E-Kat feat slots (granted to buyers AND
   sellers). It must run here, after the level and the feat economy but before any budget is
   allocated; each pool then settles its own share at its own site (`luck.settle`, called from
   `skill_rank_budget`, `total_hp_calc` and `level_up_stats`). Gated on `misc_homebrew_rules`.
   The two directions draw magnitude from different scales — buyers from
   `LUCK_MAGNITUDE_BASE + level//2`, sellers from `luck.sell_magnitude()`, which reaches the −50
   floor at any level with depth weighted by level. The optional `luck_direction` API input
   (`'buy'`/`'sell'`) forces the branch for testing.
   Beside it, **`phase_mythic_stake`** (`class_func/mythic.py`) — the mythic tier, resolved from
   the `mythic` named input before any budget (trainer slots read it): absent → never, int → that
   tier, `true` → rolled with decay (`TIER_ROLL_WEIGHTS`). The non-mythic branch draws nothing
   from the RNG. Spec §14.
3. Stats: `roll_stats` → `apply_racial_stats` → `assign_stats` → HP.
4. Spells: per class entry `caster_formula` / `spells_known_*` / `spells_per_day_*` → spellbooks.
5. Prereq pool prep: `chooseable_list*` (stats, class levels, class features, race → `character.chooseable`).
6. Class choices: `wizard_school_chooser`, archetypes, the generic choosers (see table below), then
   `resolve_bonded_creatures` → `domain_chooser` → `character.data_dict['class features']`.
   **Order matters:** the bonded-creature resolver reads the rolled archetype and sorcerer
   bloodline, and owns the druid flip that `domain_chooser` then honours.
7. Feats (`feats.py`, trainers/professions bonus feats, feat-count guarantee), PoW + Spheres
   selection (house rule guarantees), gunslinger, gear (`armor_chooser`, `item_chooser`),
   skills/professions/skill unlock, traits, backstory.
8. **`phase_luck_resolution`** — luck's final state, computed AFTER the feat tax and swap pass
   because the E-Kat feats feed luck back and a swap can remove one. Also **buys the Luck Traits**:
   the E-Kat reserve is feat-gated (no E-Kat feats ⇒ none earned) and "must be spent", so it buys
   `floor(earned ÷ 25)` from `Backend/json/feats/luck_traits.json` and carries the remainder. Luck
   Traits are NOT in `data/traits.csv` — "they may only be purchased with E-Kats". Luck also comes
   from feats OUTSIDE the E-Kat set — hero point and luck feats already in `data/feats.csv`, rostered
   in `Backend/json/feats/luck_feats.json` because no column marks them. The eight negative traits
   with real mechanics carry `changes` / `context_notes` / `death_hp_pool_bonus` in
   `luck_traits.json` and are exported as `luck.trait_changes`; formulas are LIVE and read
   `@resources.personalLuck.value`, which only resolves because the module pins that item's
   `system.tag` (`class-features.js`). **A SELLER'S PAYOUT IS DELIVERED AS pf1 CHANGES**, not added
   to the budgets: `hp_rolls` / `skill_ranks` / `stats` settle only the BUY side, and `luck.audit` +
   `luck.payout_changes` carry the sale onto `mhp` / `bonusSkillRanks` / the ability keys via the
   *Negative Luck Payout* item. The module builds actor HP from `total_rolled_hp`, so anything added
   to `Total_HP` never reaches Foundry — which is why the payout moved. Consumers that do not apply
   pf1 changes (the standalone web sheet) will not see it. `effects` stays reserved for the five backend-applied
   constants that pair with a symbol in `luck.py` — `validate_luck` pins the count at five.
   **A SELLER GAINS NO LUCK FROM FEATS AT ALL** — that suppression is what lets sellers hold E-Kat feats (and so reach the
   ten negative Luck Traits) without selling becoming a free-money loop; the two are a pair, and
   neither is safe alone. The nine-row E-Kat spend
   table (`Backend/json/feats/e_kat_exchange.json`) and any purchased Luck Traits are spliced to the
   **top of `data_dict['class features']`** at the call site — rebuilt in place, because the payload
   holds the same dict object. Exports the
   nested `luck` block (and `hero_points`, which *It Just Works* adds to). See
   `docs/feature_spec_todo.md` §13.
8b. **`phase_mythic_abilities`** (`class_func/mythic.py`) — after the feat economy settles, before
   familiars stat: the role-weighted path + tier-1 feature, one path ability per tier
   (`mythic_path_abilities.json`, universal merged; sphere users' masteries join the pool), the
   tradition (`mythic_traditions.json`; Expertise is Sieg-inverted via `missed_class_features`),
   mythic feats appended post-trim (separate allowance, `(Mythic)` display names), and the chassis
   (pool 3+2×tier, surge die, path HP into `Total_HP`, ability bumps as a dict). Schedule:
   `mythic_schedule.json` through `levels_for(schedule_attr='mythic_schedule')` — the tier is the
   axis. Exports the nested `mythic` block (spell annotations from `data/spells.csv` join at
   payload build). Gates: `validate_mythic.py` + `check_mythic`/the leak tripwire. Spec §14.
9. Foundry buff export: feat/equipment/class-feature `*_changes_dict` + `*_conditionals_dict`
   built from the `effects`/`changes` JSONs (grep `_load_buffmap`).

Flask: `Backend/app.py` (`POST /update_character_data`, `GET /selection_options` — what a
selection-mode picker may offer, `GET /license` — the OGL
text payloads point at via `license_url`, required because serving extracted 3pp mechanics is
Distribution under OGL §10 — plus `/backstory-stats` and a signpost `/`. The in-repo character
sheet and `/sheet` were deleted; the standalone sheet is the only web front end); factory
`Backend/start_py.py`. Static data loading: `Backend/utils/data.py`. Race data: `Backend/utils/race.py`.

## Class-choice buckets (talents/powers/hexes/...)

Choosers live in `Backend/utils/class_func/generic_func.py`; calls are grouped in
`generate_random_char()` (grep `generic_class_option_chooser`).

| Bucket (`data_dict['class features']` key) | Chooser | Data: `Backend/json/class_data/` |
|---|---|---|
| rage_powers | `get_data_without_prerequisites` | barbarian.json `basic`; skald.json `basic` (shared bucket) |
| rogue/ninja/slayer_talents | same | rogue/ninja/slayer.json `basic` + `advanced` |
| discoveries (+ grand) | same / `grand_discovery_chooser` | alchemist.json `basic`,`grand` |
| investigator/vigilante/social_talents | same | investigator.json `basic`; vigilante.json `basic`,`social` |
| arcana | same | magus.json `basic` |
| hexes | `generic_class_option_chooser(multiple)` | witch.json `basic/greater/grand`; shaman.json `hexes.basic` |
| exploits | same | arcanist.json `basic`,`greater` |
| bloodline / orders / blessing / inquisitions / spirits | `generic_class_option_chooser` | sorcerer, bloodrager, cavalier, samurai, warpriest, inquisitor, shaman .json |
| mysteries / curses | same | oracle.json `mysteries.<mystery>.revelations`, `curses` |
| armor_training / weapon_training | same | fighter.json `armor_train`,`weapon_train` |
| mercy / cruelty / ki_powers | `generic_multi_chooser` (level-keyed) | paladin, antipaladin, monk .json |

Canonical pool list + walker: `SECTIONS` / `dig()` / `entry_text()` / `norm_name()` in
`Backend/scripts/build/build_class_feature_changes.py`. Audit for missing descriptions:
`Backend/scripts/build/audit_class_choice_descriptions.py`.

**Gotchas**
- `character.chooseable` = satisfied-prereq name pool; `character.chooseable_talents`
  ACCUMULATES across chooser calls (feat cross-pollination in `feats.py::choosing_feats`
  depends on it). `choosing_talents` must pick only names in ITS dataset; `spheres.py` clears
  the list around sphere picks — see comments there before "fixing" either.
- Bucket metadata: `record_bucket_owner` (`class feature owners`) and `_record_choice_level`
  (`class feature levels`) drive the Foundry sheet's per-class dividers/level tags.
- Lookup keys are normalized: lowercase, `(Su)/(Ex)/(Sp)` stripped (`norm_name`).

## Data directory map

`Backend/json/` (webscraped: Archive of Nethys, d20SRD, Metzofitz):
- `class_data/<class>.json` — per-class features + choice pools. `all_class_abiltiies.json`
  (sic) = flat name→{prerequisites,benefits} reference.
- `class_data/effects/` — class_feature_effects.json (**GENERATED** by
  `build_class_feature_changes.py`) + `_overrides.json` (curated, hand-edit this one).
- `class_data/path_of_war/` — PoW classes, Martial_Disciplines.json, maneuvers-known,
  martial-training progression, stance_auras. See `path-of-war` skill.
- `class_data/spheres/` — Spheres of Power/Might pools, talent changes, traditions. See
  `spheres-of-power` skill.
- `class_data/psionics/` — **GENERATED** by `scrape_psionics.py` from the Library of Metzofitz wiki
  (+ d20pfsrd for races); gated by `validate_psionics_data.py`. `psionic_classes.json` (12 classes,
  20-row tables, derived bab/hit-die/skills/saves), `psionic_powers_known.json` (20-int arrays,
  index = level − 1 — **the same convention as the spell tables**, see the progression-table note
  below), `psionic_power_lists.json`,
  `psionic_powers.json` (660), `psionic_races.json` (10), `psionic_class_options.json` (9 classes'
  subsystem option lists), `psionic_name_map.json` (generated names → `pf1-psionics` pack names).
  `NOTICE.md` marks the whole subtree as Open Game Content. **Wired in** — `class_func/psionics.py`
  reads these; the twelve classes are in `class_data.json` and in the random pool.
  The per-class option files (`class_data/aegis.json`, `cryptic.json`, …) are **GENERATED** from
  this subtree by `build_psionic_class_data.py` and live one level up, under the class's own name,
  because `generic_class_option_chooser` looks them up that way.
- **Occult Adventures** — `class_data/{occultist,kineticist,medium,mesmerist,psychic,spiritualist}.json`
  are **GENERATED** by `build_occult_class_data.py` straight from the Foundry compendia (`pf1`'s
  `classes` + `class-abilities`, and `pf-content`'s `pf-class-abilities` — the occultist's implements
  and the spiritualist's emotional foci live only in the latter). 449 options; same
  `{dataset: {name: description}}` shape as the psionics files, same lookup-by-class-name rule.
  Gated by `validate_occult_data.py`. The pick schedules are in `class_choice_schedule.json` (see
  the next bullet), the chooser calls are
  in `main_test.py` after the psionics block, and all six are in the random pool
  (`data.occult_classes` is now empty). Spec: `docs/feature_spec_todo.md` §10.
- **Class pick schedules — one table, `Backend/json/class_choice_schedule.json`.** How many options
  each class chooses and at which of *its own* class levels. One row per rollable class (all 68), so
  a class joining the pool without a schedule is visible rather than silent. **All 68 are swept**
  (ticket 02): 41 rows carry buckets, and the other 27 are empty with a `reason` —
  `none-by-design` / `other-subsystem` / `other-effort` / `aliased` / `gap` — plus a `note` saying
  why. A bucket declares either `{start, every}` or `{levels: [...]}`, and
  **`generic_func.levels_for()` is the only reader in the generator** — the count is `len()`, the
  k-th pick's level stamp is `[k-1]`. Scripts read it through `_harness.schedule_levels()` /
  `schedule_due()` instead, a deliberately separate expansion so a check cannot confirm the
  generator against itself. It replaced **all five** pick-count conventions: `data.amount`, the
  divisor arithmetic in `get_data_without_prerequisites` and `generic_multi_chooser` (ticket 01),
  and — found by ticket 02's generate-every-class sweep — `data.formulas` + `eval()` behind
  `simple_list_chooser` and an inline `floor((level-1)/4)` in `choose_gun_func`. Buckets are keyed
  by the *rendered* bucket name (`arcana`, `rage_powers`), with the data key in each row's
  `dataset` field; `max_num` mirrors a call-site cap where one exists.
  **Both halves are gated** (ticket 05): `gates/validate_class_choices.py` checks the table against
  the roster, the call sites (parsed with `ast`) and the datasets; `check_class_choices` in
  `tests/test_house_invariants.py` checks generated characters against the table, riding the
  existing sweep at no extra generation cost.
  **Nothing caps at 20.** Class levels reach `level_and_bab.MAX_CHARACTER_LEVEL` (40) and above 20th the game is homebrew, so picks keep
  coming: only spells and maneuvers freeze, via `capped_level` (`level_and_bab.py:53`). An explicit
  list continues with `repeat` (tile it, so deliberate holes like the shaman's wandering-hex levels
  survive) or `then_every` (a plain cadence); a list with **neither** is a stated cap — the
  warpriest's two blessings, the occultist's seven implement schools. The option pools are finite,
  so above 20th a bucket can legitimately under-deliver; both choosers stop when the pool runs dry
  and `schedule_due(..., pool_size)` is what the sweeps expect.
- **The class roster — 68 rollable classes, five families.** The pool is the keys of
  `class_data.json` minus the holdback lists in `data.py` (`pow_classes_pending_foundry`,
  `psionic_classes_pending`, `occult_classes`, `classes_pending_foundry`); the families are
  `data.CLASS_GROUPS`, where `base` is *derived* as the remainder so a new Paizo class is a one-key
  change. Do not read `base_classes` as a category — `spells.py` overloads it as the spellcasting
  gate. `util.py::_group_pool` turns the dropdown's `random-<token>` into a one-family pool.
  The FoundryVTT module's single roster is `scripts/class-roster.js` (`CLASS_GROUPS` for display,
  `CLASS_ITEM_ORDER` for `collectItems()` boundaries); `validate_class_roster.py` gates both against
  this repo. The five NPC classes are **GENERATED** by `build_npc_class_data.py` and the omdura /
  vampire hunter by `build_collab_class_data.py`, both straight off the pf1 and `pf-collab-content`
  class Items. Spec: §12.
- `feats/` — feat_changes.json, feat_conditionals.json (Foundry buffs). `items/` —
  item_changes.json (**GENERATED** by `build_item_changes.py`) + `_overrides.json`,
  quality_effects.json. `spells/` — spell_changes.json, spell_riders.json. `flaws/` —
  flaw_effects.json. `backstory_examples/` — few-shot examples for the backstory API.
- **Bonded creatures** — `animal_companion.json` (`companion` = the level chassis, rows `"1"`–`"40"`
  keyed by *effective* level, carrying that row's own `feats` count; `denied_feats` /
  `hands_required` / `language_required` = the hand-authored half of the feat exclusions, the
  derived pool's residue (the old 29-name `feats` allowlist is gone — spec §8 D15 as amended);
  `tax_children` = the 23 feat-tax children a creature may be granted free) and
  `animal_choices.json` (`normal` 157 / `plant` 14 / `vermin` 23 / `magical_beast` 2 species →
  `starting statistics` plus one or more `"<N>th-level advancement"` delta blocks, keys lowercase and
  comma-inverted: `"ant, giant"`). Read by `class_func/animal_companions.py` (every grantor since
  #30 — see `companion_grantors.json` below) and then by `class_func/companion_stats.py`, which owns
  the advancement merge and every derived number (#31, landed 2026-08-03).
  - **`companion_stats.py` is the only place a companion's numbers exist.** `SIZE_GEOMETRY` and the
    merge rules live there; `SKILL_ABILITY` (skill → keying ability) is in `data.py` beside
    `SKILL_IDS`. `scripts/gates/validate_companion_stats.py` imports all of them — never restate one.
    The size ruling it enforces is spec §8 **D11**: the published deltas already contain the size
    package, so they apply verbatim and only the *geometry* (AC / attack / CMB / CMD / Stealth /
    space) is added, keyed off the creature's **final** size. `stats.size_change` is provenance for
    numbers already totalled in — **never re-apply it in a renderer**.
  - **The feat economy is `class_func/companion_feats.py`,** not `animal_companions.py` (which keeps
    a shim) and not `companion_stats.py`. It owns the prerequisite gate (`legal_for_companion`, which
    fails CLOSED on any prerequisite it cannot read), the chassis-dated slot levels behind
    `feat_labels`, feat tax via a four-attribute adapter over `feat_tax_func`, and the animal flaw
    roll. Spec §8 **D15/D16**. Gated by `scripts/gates/validate_companion_feats.py`.
    - **`creature_feat_pool(has_hands, can_speak)` is where the pool comes from, for BOTH creature
      kinds** — there is no allowlist any more. It carves `data/feats.csv` down by
      `CREATURE_FEAT_TYPES`, the `teamwork` and `racial` columns, `denied_feats`, and then the
      per-body `hands_required` / `language_required`. `creature_exclusions()` is the one owner of
      those three lists and the gate imports it rather than re-reading the file. The gate's
      **census** fails on any creature-type row that neither a rule nor a list classifies, which is
      what keeps an open-by-default pool honest.
    - **Read `data/feats.csv` through `_feat_rows()`, not pandas.** `on_bad_lines='skip'` drops the
      five rows whose `prerequisite_feats` encodes "either of these" with a `|` — the same character
      that delimits the columns. `_feat_rows()` re-joins the split cell, which also un-shifts the
      `teamwork` and `racial` values on those rows.
  - **Two feat-effect files, and mixing them is a PC bug.** `feats/companion_feat_changes.json` is
    the companion's; `feats/feat_changes.json` is the PC's. The pf1 compendium already automates 20
    of the pool's feats and a PC *keeps* its compendium item's changes, so a companion effect added
    to the shared file double-applies on every PC sheet. `validate_companion_feats.py` fails on any
    pool feat carrying numeric `changes` in both — and, since the pool became derived, on any pool
    feat the **compendium** automates that has no companion entry. A pool feat the compendium does
    not automate needs none; most of the ~850 are text.
  - **`companion_stats.apply_modifiers` folds feats and flaws into `stats` (§8 D14),** last, on top
    of the chassis numbers, and records `stats.applied_changes` / `stats.context_notes`; anything it
    cannot place joins `stats.unapplied`. `MODIFIER_TARGETS`, `SKILL_TARGET_PREFIX` and
    `eval_formula`'s mini-language (`@str`…`@hd`, `max(a, b)`) live there and are imported by both
    `validate_companion_feats.py` and `validate_flaw_effects.py` — never restated.
  - **Flaws: two catalogues, one validator.** `flaws/flaw_effects.json` (PC) and
    `flaws/animal_flaw_effects.json` (bonded creatures, 12 minor / 10 major). `flaws.pick_flaws`
    takes the filename and an RNG; `flaw_chooser` is the PC wrapper. `validate_flaw_effects.py`
    sweeps both, and additionally requires every animal change to be one `apply_modifiers` can place.
  - **`magical_beast` is not in the random roll.** `animal_chooser` reads only `normal` / `plant` /
    `vermin`, which is what keeps griffon and hippogriff reachable solely through a curated archetype
    species pool — their RAW availability.
  - **Ability values are typed by block:** `starting statistics` holds bare ints (absolute scores),
    advancement blocks hold signed strings (deltas). A bare int in an advancement block means a sign
    was lost — the defect `scripts/repair_animal_choices.py` fixed and
    `scripts/gates/validate_companion_data.py` gates.
  - **The size package is NOT a constant.** PF1e's size-change table scales with the transition
    (Small→Medium Str +4/Con +2; Medium→Large Str +8/Con +4; Large→Huge natural armor +3), and 97 of
    153 published size-ups disagree with even that. The per-species entry is the authority; the
    validator reports the deviation as WARN and fails only on the impossible (positive Dex on a size
    increase, unsigned delta, malformed `ac`). `SIZE_CHANGE_TABLE` lives in the validator.
  - **The `outcome` / `effect` / `flags` closed vocabulary (D8, #38) is owned by
    `validate_companion_data.py`** as module constants — import from there, never restate. It
    validates `companion_grantors.json` / `companion_archetypes.json` against them once they exist.
  - `companion_species_aliases.json` maps the spellings archetype `species_pool` entries use
    (`"giant weasel"`, `"dire bat"`) onto this file's keys (`"weasel, giant"`, `"bat, dire"`), and
    records species PF1e has no companion stat block for (giant eagle). **Resolve through it before
    reporting a species as missing.**
  - Scripts: `scripts/repair_animal_choices.py` (idempotent scrape repair) ·
    `scripts/scrape_companion_species.py` (adds species from d20pfsrd).
  - `companion_archetypes.json` is **GENERATED** by `scripts/build_companion_archetypes.py` from
    archetype prose (206 archetypes across the ten grantor classes);
    `companion_archetypes_overrides.json` is hand-authored and **wins**;
    `scripts/gates/validate_companion_archetypes.py` gates the pair. Sign-off worksheet:
    `docs/companion_archetype_signoff.md` (regenerate with `--review`; never hand-edit it).
    - Entries carry **`effects`, a list**, as well as the single-valued `effect` primary. 33
      archetypes genuinely have two (Devolutionist forces a species *and* suppresses the size step),
      which #38's one-effect vocabulary cannot express.
  - `pf_content_companions.json` is **GENERATED** by `scripts/dump_pf_content_actors.py` (Foundry
    must be closed — LevelDB is single-writer). `scripts/gates/validate_companion_names.py` diffs our
    species against it; a miss is a WARN, because degrading to a bare `npc` is legitimate (D3) but
    a *silent* miss is not.
  - `companion_grantors.json` is the **declarative grantor table** (D6) — read its `_readme` before
    changing resolver behaviour. `animal_companions.py::resolve_bonded_creatures` is the **single
    path** to a bonded creature; the old druid-only check is gone.
  - **Identity and gear (D9)** live on the entry: a creature with a species gets a `name` (via
    `util.py::first_name_for`, the master's region pool) plus a rolled `sex`, `gear: []` and the
    `GEAR_SOURCE_V1` note — all owned by `animal_companions.py`, never restated. An entry with no
    species gets `name`/`sex` of `None` and **no gear key**. `species` stays the sole `pf-content`
    match key. Gated by `scripts/gates/validate_companion_identity.py`, which the payload cannot yet cover
    (`bonded_creatures` ships with #32).
    - **The resolver owns the druid's companion-vs-domain flip**, and `domain_inquisition.py` reads
      its `character.bond_outcomes` rather than comparing `domain_chance` itself. Rolling the
      question in both places would give ~9% of druids both and ~9% neither.
    - **It must run after the archetype pick and the sorcerer bloodline**, which is why the whole
      domain/companion block sits below the bloodline choosers in `main_test.py` rather than where
      `animal_chooser` used to be. Moving it back breaks archetype effects and Arcane-bloodline
      familiars. It must also run **after `chooseable_list()`** and before feat selection, which it
      does — the registration below writes into a set that `chooseable_list` would otherwise reset.
    - **A granted creature registers its own feat prerequisites.** `BOND_PREREQS` maps the entry
      `type` to the phrases it puts in `character.chooseable` (mount takes the animal-companion
      phrases, eidolon takes none, an absence entry takes none), which is what makes Boon Companion
      reachable. A class-feature key cannot do this job: `nature bond` is present whether the druid
      took the companion or the domain. Gated by `scripts/gates/validate_bond_prereqs.py`;
      `build/sweep_disjunctive_prereqs.py` measures the wider prerequisite population.
    - The `summoner` row's `species_note` says its pool is `eidolon_base_forms.json` rather than an
      `animal_choices` tier, because the eidolon section below reads it directly.
  - **Familiars (2026-08-13)**: `familiar_choices.json` (the ten Core Rulebook species, shaped like
    `animal_choices.json`) + `familiar_master_bonus.json` (the 20-row master table, species perks,
    ability notes). Resolved by the same grantor path via `_species_buckets`, but a familiar entry
    carries **no chassis** — every number keys off the master, computed by
    `class_func/familiars.py::stat_familiars`, a **late pass** called in `main_test.py` after luck
    resolution (the master's HP/skills are not final where `stat_bonded_creatures` runs). Gated by
    `gates/validate_familiar_data.py`; the `witch` golden pins the output.
  - **Eidolons (2026-08-17, spec §8 "Eidolon (v1.1)")**: three files — `eidolon_base_forms.json`
    (six chained forms + the Small package), `eidolon_table.json` (the 20-level class table: EP
    pool, Max Attacks, HD/BAB/saves/skills/feats), `eidolon_evolutions.json` (81 curated
    evolutions). Built by `scripts/build/scrape_eidolon.py` → `eidolon_evolutions.draft.json` →
    `scripts/build/curate_eidolon_evolutions.py` (re-runnable; `CURATION` holds only corrections,
    and the attack damage / primary-secondary lines are PARSED from the prose). Gated by
    `gates/validate_eidolon_data.py`.
    - The EP spender is the delimited **eidolon section at the foot of `animal_companions.py`**, and
      it runs **after `_stack`** — the pool is read at the creature's final effective level, so
      `_stack`'s chassis re-read skips eidolons the way it already skips familiars.
    - The stat block is `companion_stats.eidolon_stats` (its own function, not a branch: different
      chassis columns, per-form saves, bought attacks); the feats are
      `companion_feats.eidolon_feats` (`Eidolon N:` labels, no flaws and an empty tax allowlist by
      ruling). Its pool is `creature_feat_pool` like every other creature's, and the ONLY axis on
      which it is wider than an animal's is the body: an eidolon that bought or was born with
      `Limbs (Arms)` may hold a weapon (`_has_hands`), and Int 7 clears the language gate.
    - Pinned by the `summoner` golden and the invariant sweep's eidolon branch.
- Loose files: races (races.json, PlayableRaces.json, racial_stat_changes.json), deity.json,
  archetypes.json, cleric/druid_domains.json, wizard_schools.json, bloodlines.json,
  witch_patrons.json (**no reader** — a witch's patron is a real 1st-level pick nothing makes;
  class-choices ticket 02 logged it as a gap), items.json/items_best.json, weapons_data.json,
  armor/weapon_qualities.json, feat_tax.json, profession_*.json, campaign_lore.json,
  foundry_item_names.json, spells_known/per_day.json.
- **Gear legality** (plan `docs/plan_gear_legality.md`, rulings 2026-08-17) — three files, all
  gated by `gates/validate_gear_legality.py`:
  - `armor_proficiency.json` — **GENERATED** by `build/build_armor_proficiency.py` from
    `class_data.json`'s own `weapon and armor proficiency` prose. Per class: the armour band
    (`H`/`M`/`L`/null), the shield ladder (`tower` > `shield` > `buckler` > null), `asf_sensitive`
    + `asf_exempt`, and the druid/shifter taboos. **This is the authority on what a class may
    wear** — `data.armor_type_mapping` is gone (its tuple keys never matched a string lookup, so
    every character took the `'H'` default for the life of the repo).
  - `two_hand_enablers.json` — curated. Everything that one-hands a two-hander, oversizes a weapon,
    or reduces the penalty, with the **exact pool spelling** (`Pikemans Training`, no apostrophe;
    `Titan Grip (Combat)`, parenthetical inside the name). The gate resolves every in-pool row
    against the file it names AND proves the two absent rows are still absent.
  - `weapon_size_damage.json` — the **house** damage ladder, transcribed from
    `Foundry_VTT_Pf_1e_Handy_Macros/Base_Weapon_Damage_Dice.JS` (resource `sizefordamage`, two
    ladder positions per size category), with CRB Table 6-5 kept as a `raw_reference` recording
    the deliberate divergence. The backend never scales dice — it emits a marker; see below.
- **Special materials + durability** — `item_materials.json` (curated; its `_readme` explains
  every block) and `class_func/item_materials.py`, gated by `gates/validate_item_materials.py`.
  Two things with **different gates**, on purpose:
  - **Materials are printed PF1e and roll for every random-mode character** —
    `item_materials.buy_material`, called per slot from `plan_enhancements`, pays for the
    material out of that slot's own share *before* the +N tier is priced. The three tuning
    constants (`MATERIAL_CHANCE_*`, `MATERIAL_MAX_SHARE_FRACTION`) live there and nowhere else.
    **Optimized builds never reach it** (`role is None` guard in `plan_enhancements`): no draw,
    no purchase, and the `optimized_*` goldens are the proof.
  - **The durability breakdown is a Sieg's Guide house rule** — `durability_block` returns `{}`
    unless `item_materials.homebrew_enabled` says so. That wrapper is the single line the
    planned master `homebrew` key changes.
  - **Every weapon needs a group.** `weapons_data.json` cannot say what a weapon is made of or
    which hardness-table row it is, so `item_materials.json::weapons` is a hand-curated map and
    the gate fails on any rollable weapon, armor or shield that is in no group. Adding a weapon
    to `weapons_data.json` means adding it there too.
  - **Material ids are the pf1 system's own** (`pf1.registry.materials`: `coldIron`,
    `alchemicalSilver`, …), so the module writes them into `system.material` unmapped.
  - **A material rewrites `armor_dict` / `shield_dict` with a COPY** of the row
    (`material_effects`) — never the row, which is the dataset's own dict. Armor bonus never
    moves. Adamantine DR and silver's damage penalty are not armor.json fields, so they travel
    as `armor_material_dr` / `weapon_material_damage`.
  - **Which abilities count toward the effective bonus is `bonus_equivalent`'s call**, read off
    the quality's `price` cell — the `enhancement` int exists for *every* ability because the
    budget needs a cost, including gold-priced ones like weapon Impervious, which must count 0.
  - The block is built at **payload time**, not in the gear phase: it multiplies hit points by
    the weapon's size, and `weapon_size_marker` is the first thing to know that.
    Foundry items stay `size: med`; size is a line in the breakdown, never a field.
- **Item names must resolve to `foundry_item_names.json`'s own spelling** —
  `item_and_price.ItemNameResolver` (exact case-insensitive → parenthesised variant, both
  directions → Title-Case as a deliberate miss). Title-Casing alone stranded every `" of "` name —
  a third of the catalogue, the whole big six — and the retry loop hid it for years.
  `gates/validate_item_names.py` holds the floor (~17% of the pool is genuinely absent from the
  Foundry list, warned with names, ticketed); `Character._load_jsons` shuffles list-shaped JSONs
  per character, which is why the resolver sorts before dedup.

`data/` — CSVs: feats.csv / feats_new.csv (main feat data; **`feats_new.csv` has NO runtime reader** — only `compile_feats_new.py` writes it, which is why its `type="E-Kat"` rows were unreachable and now live curated in `Backend/json/feats/e_kat_feats.json`), Metzofitz_Feats.csv (homebrew),
spells.csv, traits.csv, class_ability.csv.

## `Backend/utils/class_func/` module index (grep the function, not the file)

feats.py (feat selection + `bonus_searcher`, `no_prereq_loop` consumers) · generic_func.py
(all generic choosers; **`prereq_part_satisfied` is the one owner of "is this prerequisite
fragment met"** — `no_prereq_loop` and `feat_tax._resolve_chain` both call it, and an `A or B`
fragment passes on any branch. `FILTER_WORDS` beside it is the auto-satisfied list, module-level so
the analysis scripts gate on the same words the runtime does) · class_abilities.py (fixed per-level abilities + descriptions) ·
spells.py / adding_bonus_spells.py · stats.py · hp_rolls.py · level_and_bab.py ·
skill_ranks.py / skill_unlocks.py · armor_and_weapon_chooser.py (**gear legality lives here**:
`armor_chooser` / `_legal_band` / `armor_allowlist` — heaviest band, multiclass union of bands and
intersection of taboos, capped so a rolled arcane caster is not broken; `shield_chooser` /
`shield_band` / `shield_allowlist` / `shield_flag_func` — the ~20% roll, curated ten, tower by
proficiency; `two_hand_shield_enabler` — the D7 ladder; `weapon_size_marker` — the oversize marker,
called at the END of the pipeline because three of its five sources are feats) /
armor_and_enhancements.py / item_materials.py (special materials: the per-slot purchase, the
stat effects, and the house durability breakdown — see the data-directory entry) /
item_and_price.py · path_of_war.py / path_of_war_funcs.py · psionics.py (power selection, power
points, manifester level, the `manifesters` payload block, soulknife mind blade) · spheres.py ·
wizard_school.py ·
domain_inquisition.py · gunslinger.py · animal_companions.py (the grantor resolver — every grantor,
stacking, archetype bonds, D9 identity) · companion_feats.py (the companion feat economy — gated
picks, dated slots, feat tax, animal flaws) · companion_stats.py (the advancement merge, the whole
stat block, and the D14 fold of feats/flaws; runs after `companion_feats`, writes `entry['stats']`
and nothing else) · familiars.py (the familiar stat block — master-derived numbers over a species
body, the late pass; reuses `companion_stats`' parsers) ·
versatile_performance.py ·
traits.py · flaws.py / randomize_flaw.py · feat_tax.py ·
feat_level_assignment.py (`assign_feats_to_levels` reorders normal + class-bonus feats onto
prerequisite-legal slots; `normal_feat_slot_levels` owns the normal-feat slot SCHEDULE — the odd
ladder capped at the character's level, surplus bonus/negative-luck feats seated at 1) ·
trainers.py / profession_chooser.py /
profession_abilities.py · backstory.py / build_archetype.py (Ollama build→archetype classifier,
heuristic fallback) / personality.py / appearance.py / family_func.py ·
alignment_and_deity.py · race_func.py · favored_class.py · language.py · chooseable.py /
feats_to_chooseable.py / flag_assign.py ·
**luck.py** (the inherent-luck subsystem — caps, the mod and its rounding, all six exchange rates,
propensity/type/currency weights, per-pool ceilings, the Vault, the E-Kat reserve formula; it owns
EVERY luck number, nothing else in the tree holds one) ·
**power_role.py** (the optimizer's plan object: `phase_power_role` picks the role after the
classes; owns the role-table vocabularies and `stat_order`; `character.role` None = random mode
untouched) ·
**mythic.py** (the whole mythic subsystem — tier resolver + `TIER_ROLL_WEIGHTS`, role→path
weights, ability/feat/tradition choosers with their curation constants, the chassis table and
surge steps; `luck_and_mythic.py` is deleted, both halves) · hero_point_generator.py ·
class_specific_feats.py / extra_combat_feats.py / extra_magic_feats.py · grand_discovery.py

## `Backend/scripts/` index

**Split, and enforced.** All four buckets exist and `gates/validate_scripts_layout.py` fails if the
shape drifts. Layout:

```
Backend/scripts/
  _harness.py                      shared scaffolding: Report, read_json, path constants
  damage_types.py  conditional_clauses.py  talent_conditional_match.py    imported, never run
  power_metric.py                  imported, never run -- the CR-benchmark scorer (spec 15)
  validate_all.py  test_all.py     the two things you RUN
  gates/     validate_*.py   (28)  <- run by validate_all.py, and CI
  tests/     test_*.py       (12)  <- run by test_all.py, and CI
  build/     38  <- anything you run to PRODUCE or MAINTAIN generated/curated data,
                   plus the _pow_generator/ and _spheres_generator/ sub-toolkits
  attic/      9  <- one-off fixits and migrations. Kept for the record, NOT maintained.
  golden/    7 payload fixtures    <- did not move; _harness.GOLDEN_DIR owns the path
```

| bucket | role | run by | count |
| --- | --- | --- | --- |
| `gates/validate_*.py` | **gate** — checks data at rest, or a resolver over stubs. Fails the build. | `validate_all.py`, and CI | 21 |
| `tests/test_*.py` | **regression test** — generates characters, so it is deliberately outside the validator glob | `test_all.py`, and CI | 11 |
| `build/` | **produces or maintains data** — `build_*` `scrape_*` `compile_*` `extract_*` `dump_*` write an artefact; the `promote_*` / `prune_*` / `enrich_*` / `merge_spell_riders` chain curates the conditional data; `audit_*` / `report_*` / `sweep_*` measure it. Never hand-edit generated output; edit the `*_overrides.json` and rerun. | by hand, plus one CI staleness check | 34 |
| `attic/` | **one-off fixit or migration** — `fix_*`, `repair_*`, `normalize_*`, the smoke harnesses. Several say "one-time" or "THROWAWAY" in their own docstring, and **nobody has verified which still run**. | by hand, rarely | 9 |
| `_harness.py`, `validate_all.py`, `test_all.py` | **infrastructure** | — | 3 |
| `damage_types.py`, `conditional_clauses.py`, `talent_conditional_match.py`, `power_metric.py` | **shared library, not a script** — no `main()`, never run, imported by other scripts. `power_metric` scores a payload against the CR benchmarks; it is imported by `gates/validate_power_metric.py`, `tests/test_house_invariants.py` and three `build/report_*` scripts. | — | 4 |

### Where do I find the power metric? (spec §15)

| what | where |
| --- | --- |
| the scorer (AC/save fold, DPR model, per-axis profile) | `Backend/scripts/power_metric.py` |
| CR benchmark rows (1/2–30 published, 31–39 extrapolated + flagged) | `Backend/json/cr_benchmarks.json` |
| the bar-raising lever (per-axis benchmark multipliers, all 1.0 until ruled otherwise) | `cr_benchmarks.json::_target_multipliers`, applied in `power_metric.profile_for`, gated by `validate_power_metric.check_target_multipliers` |
| the two round-shapes (`dpr_raw`/`dpr_expected` = sustained round with persistent buffs, stance dice and talent changes; `burst_raw`/`burst_expected` = the fully-juiced nova — the better of the full attack and the vital-strike alpha, with combat buffs, haste/ki extra attacks, size steps, strike dice once) | `power_metric.offence`, tables in `power_adders.json::nova` / `::spell_buffs` |
| PoW bonus-dice parsing (`additional NdM` from held prose; KEEP the two regexes in sync) | `power_metric._BONUS_DICE` (scoring) ↔ `path_of_war._BONUS_DICE_RE` (choosing) |
| the curated buff list the spell chooser weights and the metric scores | `power_adders.json::spell_buffs`; reader on the generator side: `power_role.buff_spell_names` |
| buffed defense (never in the parity-locked base axes) | `profile_for` diagnostics `ac_buffed` / `saves_buffed_bonus` |
| **the `ac_combat` axis** (fight-state AC: posture + stance + class AC + styles + wild shape + buffs; benchmarked vs the same CR `ac` column) and the raw `cmd` axis | `power_metric._combat_defense`; tables in `power_adders.json::posture` / `::stance_ac` / `::ac_class` / `::wild_shape` |
| the half-purse ladder cap (OPTIMIZED-ONLY) | `item_and_price.ladder_purchases` |
| the `dr` axis (raw-only, no CR column; curated class DR + held-text harvest — never `class_ability_desc`, which is not level-gated) | `power_metric.damage_reduction`, table in `power_adders.json::dr` |
| feat allowlist, structural rules, nova/dr tables, assumptions, blind list | `Backend/json/power_adders.json` |
| config gate (names/vocabularies/table resolve) | `Backend/scripts/gates/validate_power_metric.py` |
| behaviour gate (no axis silently zero for a class) | `check_power_metric` in `tests/test_house_invariants.py` |
| collecting profiles | `tests/test_house_invariants.py --score` (off by default; writes `_power_baseline.json`) |
| sweep gold per level (= production's blank-gold table) | `data.wealth_by_level` in `Backend/utils/data.py` — L2–20 published, L1 = 150, L21–40 linear +195k/level, extrapolated by ruling |
| the baseline report | `build/report_power_baseline.py` |
| multiclass vs single-class (ticket 07's number) | `build/report_multiclass_delta.py` |
| the A/B report (side B = the optimizer; `--mode chassis` keeps the substream demo) | `build/report_ab_delta.py` |
| **the optimizer's role table** (7 roles, class→roles map, floors, measured margins, gear ladders, feat spines, dips) | `Backend/json/power_roles.json`; vocabularies owned by `utils/class_func/power_role.py` (`GEAR_LADDER_TOKENS`/`STAT_TOKENS`/`WEAPON_POLICIES`), gated by `gates/validate_power_roles.py` |
| the `optimize` input (named key, like `seed`) → the role phase | `app.py` pop → `main_test.generate_random_char(optimize=…)` → `phase_power_role` right after `phase_bootstrap_identity` |
| the `house_rules` input (V4 wall pass) → `role['_house']`, the single switch every house-kicker chooser branches on | same pop/thread as `optimize`; kickers: `feat_spine_house` (SoaW/TWF/TWD, `power_role.role_feat_spine`), `traits.HOUSE_WALL_TRAIT`, the defensive-sphere grant in `spheres.py` (`DEFENSIVE_SPHERES`/`_house_wall`), the forced `one_handed_shield` shield in `main_test`'s gear phase; scored via `power_adders.json` `posture`/`sphere_defense` rows keyed to what the sheet carries |
| the optimized-path choosers (ladder, stats, weapon/armor, feat spine, dip split) | `item_and_price.ladder_purchases` · `stats.py` (placement/bumps/inherents) · `armor_and_weapon_chooser.optimized_*_pick` · `feats._spine_pick` (+ spine injection in `build_selector`) · `util.select_classes` + `level_and_bab.randomize_level` — every branch gated on `character.role`, so random mode makes zero extra RNG draws |
| the optimizer's behaviour gate (floors, beat-the-twin, margins; sabotage-proven) | `tests/test_optimized_builds.py` |
| **QC cards** — one glanceable block per optimized character, machine-verdicted PASS/FLAG, exit 1 on flags | `build/qc_optimized.py` (`--flags-only` for triage; a card's printed seed replays it via `--seed`) |
| ambient house-waived feats the metric folds (Power Attack et al.) | `power_metric.ambient_feats`, reading `feat_tax.json::tax_primary_blocklist` — ambient Dodge deliberately NOT folded (derive.js parity) |
| parity vs the web sheet's `derive.js` (**local only**, needs Node + the sheet repo) | `build/check_derive_parity.mjs --sheet-root <path>` |
| per-phase RNG substreams (off by default) | `pipeline.enable_phase_streams()` in `utils/class_func/pipeline.py` |
| **the `mythic` input** (named key: absent/int 1–10/`true`) → tier → the mythic build | `app.py` pop → `generate_random_char(mythic_request=…)` → `phase_mythic_stake` (tier, beside luck's stake) → `phase_mythic_abilities` (path/abilities/traditions/feats/chassis, after the feat economy); all choosers + constants in `utils/class_func/mythic.py`, spec §14 |
| the mythic schedule (TIER-keyed parallel table) and its data | `Backend/json/mythic_schedule.json` (via `levels_for(schedule_attr='mythic_schedule')`) · `mythic_path_abilities.json` + `mythic_traditions.json` + `mythic_sphere_masteries.json` (built by `build/build_mythic_path_abilities.py` / `build_mythic_traditions.py` — rerun after parser/override edits) |
| the mythic gates (config + behaviour, both sabotage-proven) | `gates/validate_mythic.py` · `check_mythic` + the non-mythic leak tripwire in `tests/test_house_invariants.py` (independent expansion via `_harness.mythic_schedule`) |
| mythic on the power metric (chassis only; path abilities deferred) | `power_metric` (`IMPLEMENTED_MYTHIC_MODELS`, surge EV in `profile_for`, bumps in `ability_scores`), `power_adders.json::mythic` + `_blind.mythic` |

**Where the `build/` ÷ `attic/` line actually falls.** Ticket 03 named the buckets by prefix, which
left ten scripts in neither: the conditional-curation chain and the audits are run repeatedly and
maintained, so filing them under "kept for the record, not maintained" would have been a lie about
them. `build/` was widened to *produces or maintains data*; `attic/` holds only the self-described
one-offs. The dead-vs-dormant rule still governs what eventually leaves the attic: **a script is
dead when the file it reads or writes no longer exists** — checkable, rather than remembered.

**The buckets are mutually importable, and that is deliberate.** `_harness` puts all four on
`sys.path`, because scripts here are also libraries: `validate_quality_effects` exports to three
gates, `validate_talent_conditionals.is_cost_only` to five callers, `build_item_changes` to two
builders, `reconcile_psionics_names` to four. One edge crosses into the attic —
`build/build_companion_archetypes.py` imports `attic/repair_animal_choices` — which is the concrete
reason the attic is not yet archaeology. Adding a bucket means adding it to `_harness` and nowhere
else.

Two traps this table exists to flag. **Several gates are also libraries**:
`validate_quality_effects.py` exports `PF1_CHANGE_TARGETS` / `valid_target` / `check_brackets` and
its `errors` accumulator to three other gates, and `validate_talent_conditionals.is_cost_only` is
imported by five scripts — changing those signatures ripples. And **non-code lives here too**:
`golden/` (7 fixtures), `_conditional_candidates/` and `_spheres_scratch/` at the top level, plus
the `build/_pow_generator/` and `build/_spheres_generator/` sub-toolkits and the two `.mjs` Foundry
pack dumpers in `build/`.

**Every gate routes its verdict through `_harness.Report`** (`check` / `error` / `warn` / `skip` /
`finish`), which also owns `read_json` and the path constants `REPO` / `BACKEND` / `JSON_DIR` /
`DATA_DIR` / `SCRIPTS` / `GOLDEN_DIR`. Those are resolved by searching upward for a directory with
both `CLAUDE.md` and `.git` — **not** by counting parents — so a script does not know its own depth
and does not break when it moves. Importing `_harness` also puts `Backend/`, `Backend/scripts/` and
all four buckets on `sys.path`. A new gate should open with its first rule, not with path math.

The one line where depth still legitimately appears is the bootstrap that finds `_harness` itself:
`sys.path.insert(0, str(Path(__file__).resolve().parents[1]))` — `parents[2]` from inside a
sub-toolkit. It should appear **exactly once per file**, and `validate_scripts_layout.py` now fails
on anything at the top level that computes a root any other way. That check exists because this
failure is silent: when the sub-toolkits moved one level deeper, `build_pow_template_actor`'s own
`parents[2]` quietly became `Backend/` instead of the repo root and doubled `Backend/Backend/` into
fourteen data paths. It was caught by capturing every script's path constants before and after the
move and diffing them — not by reading the diff.

- `build_*.py` → GENERATE the `*_changes.json` / effects files (item, feat, spell, class
  feature, maneuver, stance, talent). Never hand-edit generated output; edit the
  `*_overrides.json` and rerun the build script.
- `build_spell_buffs.py` → writes `spell_buffs.json` into the MODULE repo
  (`templates/character_sheet_folder/`), not `Backend/json/`. Reuses the sentence classifier
  from `build_item_changes.py` (item-style buckets: changes / contextNotes / unplaced;
  unplaced-only spells get no Buffs-tab buff), layers curated `json/spells/spell_changes.json`
  on top (curated wins per target).
- `build_spell_conditionals.py` → drafts `json/spells/spell_conditionals.draft.json` in three
  buckets: A (attack/damage buffs → curated `spell_changes.json`), B (touch-attack riders) and
  C (offensive non-touch: area/save damage, save-or-suffer, debuffs) → both curated into
  `spell_riders.json` (C uses `attack: null`; explicit save+effect riders, numbers in `[[ ]]`).
  Gate: `validate_spell_conditionals.py`. Status/curation state: `docs/feature_spec_todo.md` §7.
- `promote_spell_conditionals.py` → bulk-merges reviewed `spell_conditionals.draft.json` entries
  into curated `spell_riders.json` / `spell_changes.json` (curation wins; drops harmless-save
  misreads, `(see spell description)` C stubs, and save-less/rider-less B shells). Idempotent; run
  `validate_spell_conditionals.py` after. Grew riders 239 → 619.
- `build_spell_rider_worklist.py` + `merge_spell_riders.py` → the detailed-effect sweep tooling.
  The worklist slices `spell_riders.json` + `data/spells.csv` into per-batch files for LLM authoring
  (`has_modifier_damage` flags touch spells whose damage rolls as a modifier — checked against the
  applier's `spell_damage_index.json` — so the agent doesn't double-state it); the merge writes the
  authored `effect` back as the single rider + corrected save. Run `enrich_conditional_riders.py` +
  `validate_spell_conditionals.py` after. Samples: `docs/spell_rider_pilot_samples.md`.
- `conditional_clauses.py` + `enrich_conditional_riders.py` → the six-detail labeled-clause layer.
  `conditional_clauses.py` holds the shared idempotent builders (`Cost:`/`Activation:`/`Range:`/
  `Save:`/`Effect:`); `enrich_conditional_riders.py` appends only the *missing* clauses to the
  curated `spell_riders.json`/`spell_changes.json` (repo) + the module's `*_talent_conditionals.json`
  (CL-scaled range from the CSV `range` col, gp cost, spell save DC `[[ 10 + @slvl + @castMod ]]`,
  real talent spell-point counts). Re-runnable no-op; `build_*` reuse the helpers. See
  `docs/spheres_conditional_decision_rules.md`.
- The curated `spell_riders.json` / `spell_changes.json` are also consumed OUTSIDE this repo by the
  **`pf1-conditional-applier`** repo — a run-on-demand Foundry macro that scans an actor and, via a
  per-weapon review/edit pop-up (toggle on/off, edit clauses, persistent per-weapon overrides),
  attaches its Path of War + Spheres + spell (A/B/C) conditionals onto a chosen weapon (idempotent,
  with a gap report). It supersedes the removed **"Spell Conditionals (Rider Spells)"** LevelDB compendium
  pack (whose builder `build_spell_conditional_compendium.py` + `_compendium/` were deleted here and
  preserved in that repo's `build/`).
- `scrape_psionics.py` → GENERATES everything in `json/class_data/psionics/` from the Library of
  Metzofitz wiki + d20pfsrd. Idempotent; `--only classes|lists|powers|races`. **Access gotcha:**
  fandom's `/wiki/<Page>` URLs are behind a Cloudflare JS challenge (WebFetch → 402, curl → challenge
  page); `api.php` is not. Needs the repo venv (`.venv/Scripts/python.exe`) — `C:\Python310` has no
  `requests`. `lxml`/`html5lib` are absent, so tables are walked with bs4, not `pandas.read_html`.
- `build_psionic_class_data.py` → merges the scraped classes into `json/class_data.json` (adding the
  `manifesting_stat` key beside `main_stat`) and GENERATES the per-class option files
  `json/class_data/<class>.json` for the nine subsystem classes.
- `build_occult_class_data.py` → GENERATES the six occult per-class option files, reconciles their
  `casting level` in `class_data.json` against the pack, and writes the five casters' rows into
  `spells_known.json` / `spells_per_day.json` from pf1's own `config.casterProgression` (read out of
  `pf1.js.map`'s `sourcesContent`). **Foundry may be running** — it copies each pack to a scratch
  dir and drops the copy's `LOCK`, unlike `dump_pf_content_actors.py`, which requires Foundry closed.
  Runs on `C:\Python310`; needs node + a `classic-level` (found by `reconcile_psionics_names.py`'s
  hunt). The spell-table writes are surgical text inserts, not `json.dump`, so the diff stays small.
- `reconcile_psionics_names.py` → GENERATES `psionic_name_map.json`, mapping our scraped names onto
  the `pf1-psionics` pack names the Foundry module can actually resolve. Unmapped names fail
  `validate_psionics_data.py`. Pack contents are dumped by `dump_foundry_pack.mjs` (node).
- `build_npc_class_data.py` → GENERATES the five NPC-class entries in `class_data.json` (adept,
  aristocrat, commoner, expert, warrior) plus the adept's `spells_known`/`spells_per_day` rows.
  Chassis is read off the `pf1.classes` class Items; only prose is hand-supplied. **Refuses to write
  if `data.good_saves` disagrees with the pack.** The adept's per-day table is RAW's, not pf1's —
  see §12 for why.
- `build_collab_class_data.py` → GENERATES the `omdura` and `vampire hunter` entries, harvested from
  **`pf-content`'s `pf-collab-content`** pack (NOT `pf1.classes`, which carries neither) with
  `pf1.class-abilities` alongside it, because four of their granted features are `@UUID`s into that
  second pack. Same good-saves refusal.
- `build_every_class.mjs` (node) → splices classes the exported `everyClassPerson` actor never had
  into the **module repo's** `every_class.json` + `every_class_MODS.json`, reading the compendium
  LevelDB directly: the twelve `pf1-psionics` classes, Path of War's Stalker/Zealot (once upstream
  ships them), the five NPC classes from the pf1 *system* pack (`--system`), and the omdura/vampire
  hunter from `pf-collab-content` (whose entry uses `also:` to resolve features across two packs).
  Needs `--classic-level <dir>` (borrow the copy in `pf1-conditional-applier/node_modules/`);
  `--dry-run` first. It **patches `bab`/`hd`/`skillsPerLevel` from `class_data.json`** — upstream
  ships one placeholder progression for all twelve psionic classes — and refuses to write if a
  harvested class is missing there. Every name it prints must also be in the module's
  `CLASS_ITEM_ORDER`, in this order; `validate_class_roster.py` is what checks that.
- `build_ogl_license.py` → GENERATES root `LICENSE-OGL.txt` (verbatim OGL 1.0a copied from an
  on-disk source + a §15 curated for THIS project) and the psionics `NOTICE.md`. Never hand-edit
  either file; edit the script. It refuses to write a licence whose operative text is truncated.
- `validate_*.py` → data gates (class_feature_effects, flaw_effects, quality_effects, psionics_data,
  companion_data, companion_names, companion_archetypes, companion_identity, companion_stats,
  companion_feats, class_roster, caster_data, …).
  `caster_data` gates the four unconnected places a class declares that it casts — `class_data.json`'s
  `casting level`, `data.base_classes` (which `spells.py` uses as the spellbook gate),
  `data.caster_mod`/`divine_casters`, and its own-name row in `spells_per_day.json` — plus that every
  `class_for_spells_attr` alias resolves to a real `data/spells.csv` column. Miss one and the class
  ships with an empty spellbook or `KeyError`s only on the seeds that roll it. `--print` tabulates
  every declared caster with the column it actually reads.
  `class_roster` is the cross-repo one: it reads the FoundryVTT module's `scripts/class-roster.js`
  and fails if the dropdown, the class groups or the `collectItems()` boundary order disagree with
  this repo's rollable class list. An uninstalled module is a **SKIP**, not a failure.
  `companion_identity` and `companion_stats` are the odd ones out: they drive the **resolver** and
  the **merge** over stub characters rather than checking a file at rest. `companion_feats` is a
  third shape again: it runs every feat's declared effect through `apply_modifiers` on two probe
  stat blocks (Str-heavy and Dex-heavy, because a conditional formula lands in only one), and fails
  a feat that claims a change but moves nothing. It also proves each `tax_children` entry is
  reachable from a real chain and grantable to a real body, so the allowlist cannot accumulate
  entries that look plausible and never fire. `companion_stats` sweeps
  all 392 species-level stat blocks and is the gate on §8 **D11**'s no-double-count ruling; it also
  asserts that at least 30 published deltas still disagree with the size table, so the check cannot
  quietly become vacuous if the data ever moves.
  `validate_psionics_data.py` cross-checks every manifesting class's power-points
  column against the three progressions `pf1-psionics` hardcodes, so a scrape regression fails loudly.
- `test_psionics_sweep.py` → the **per-class** psionics gate, one table row per class per level
  (powers, free talents, ability-capped max level, points, subsystem picks, rules text, and whether
  `pf1-psionics` will keep each emitted name). Named `test_*` rather than `validate_*` on purpose:
  it generates characters, so it is deliberately outside `validate_all.py`'s glob, alongside
  `test_house_invariants.py` and `test_golden_payload.py`. Use it when the question is "is *this
  class* right", not "did anything break".
- `test_golden_payload.py` → seven seeded characters diffed against `scripts/golden/*.json`. Three
  of them (`caster`, `companion`, `manifester`) also carry a **`COVERAGE` predicate** naming the
  payload *shape* they exist to pin — a stacked bond beside an archetype-removed one, an arcane
  spellbook beside a divine one, a manifester with powers beside a points-only one. Multiclass draws
  realign whenever the class pool changes, so those shapes evaporate silently; the predicates are
  checked on `--update` too, because a re-seed is exactly when the coverage gets written away. When
  re-seeding, **sweep on the predicate, not on a class list** — the class list is only ever how the
  coverage happened to arrive last time.
  - **Two glob runners, both in CI.** `validate_all.py` runs every `validate_*.py` and
    `test_all.py` runs every `test_*.py`; a new gate of either kind is covered the moment it exists,
    with nothing to register. `.github/workflows/validate.yml` runs both on push, plus the
    generated-file staleness check. Before this, the validators were manual, and of the eleven tests
    CI ran exactly one — `test_golden_payload.py`, the gate a refactor depends on, was not among them.
  - ⚠ **The glob makes the filename load-bearing.** `check_racial_stats.py` was a real gate that had
    never once run, purely because it was not named `validate_*`; it is now
    `validate_racial_stats.py`. A gate whose name does not match a runner's pattern is invisible, and
    nothing reports its absence.
  - `test_all.py` **trims** the full-roster sweeps by default (`TRIMMED`, currently
    `test_house_invariants --levels 1,20 --seeds 1`) and prints a `NOTE:` saying so. `--full` before
    a release.
- `validate_progression_tables.py` → the **contents** of every per-level table (~423 columns across
  `spells_per_day.json`, `spells_known.json`, `psionic_powers_known.json`,
  `path_of_war_maneuvers_known.json`). `validate_caster_data.py` checks a caster *has* a row; this
  checks what is in it. Cross-checks each column's unlock level by *running* `spells.caster_formula`
  rather than restating the tier formulas.
  - **All four table families are read the same way: `table[min(capped_level, 20) - 1]`**
    (`spells.py:105`, `:372`; `psionics.py:136`, `:333`; `path_of_war.py:186`). `capped_level` is
    `min(lvl, 20)` (`level_and_bab.py:53`), so index 19 is the highest any reader can produce.
  - ⚠ **The 21-vs-20 array split is NOT a convention** — this file used to say it was. The scrapers
    emit levels 1–21; a 21st row is a level a 20-level class cannot reach, so 20-int and 21-int
    arrays behave identically everywhere. Do not "normalise" one to the other, and do not read the
    21st cell.
  - Carries two itemised exemptions (`KNOWN_MISALIGNED`, `KNOWN_INVERTED`) for live bugs it found
    that would change generated output. The gate fails if an exemption outlives its bug.
- `audit_class_choice_descriptions.py` → flags choice-pool entries with empty/trivial text.
- `fix_*.py`, `scrape_*.py`, `_smoke_*.py`, `compile_feats_new.py` — one-off converters,
  scrapers, smoke tests.

### Where do I find selection mode?

| Looking for | Where |
|---|---|
| the `selection` input (named key, an OBJECT — it must be popped before the positional list is built) | `app.py::update_character_data` pop → `process_input_values` → `main_test.generate_random_char(selection_request=…)` |
| the resolver, the request vocabulary, the report, every ruling | `utils/class_func/selection.py` (`phase_selection`, `REQUEST_KEYS`, `unmet`) — runs BEFORE `phase_bootstrap_identity`, because `select_classes` is its first reader |
| what may be pinned (the pickers' lists) | `GET /selection_options` in `app.py` → `selection.options()`; reads `class_data`, `wizard_schools`, `spells.csv`, `spheres._available_spheres`, `data.disciplines` |
| the level arithmetic (all / some / none levelled, the ceiling trim) | `selection.resolve_levels`, `selection.cap_total`; the character-side half is `level_and_bab._pinned_levels` |
| where each pin is honoured | classes → `util.select_classes` · levels + primary → `level_and_bab.randomize_level` / `_build_classes` · stat priority → `power_role.stat_order` (read by `stats.py`) · schools → `spells.spell_theme_func` / `limit_school_func` + `wizard_school.py` · Path of War → `path_of_war.randomize_path_of_war_num` / `_roll_disciplines` / `_specialize_disciplines` · Spheres → `spheres.randomize_spheres_num` / `choose_spheres_attr` |
| the feats pin (slots reserved first, prerequisite feats pulled in, the spill into class bonus slots, the score swap for an ability a feat needs, the final audit) | `feats.pinned_feat_chooser` / `pinnable_feat_index` / `pinned_feat_ability_floors` · `main_test.phase_feat_selection` (reservation) · `separate_feats_func` (heading + spill) · `stats.meet_ability_floors` · the count guarantee's trim order in `main_test.phase_feat_tax_and_swaps` · `selection.audit_feats` |
| where each general feat row comes from (`feat_labels`: Human / Level N / Martial Training N / ...; profession feats are NOT in `feats` -- see the professions table) and the monk / ranger class grants | `utils/class_func/feat_sources.py` (`general_slot_labels`, `general_feat_labels`, `class_grant_rows`); written to the payload at the end of `generate_random_char`; the grants join `class_feats` at the end of `phase_feat_tax_and_swaps`; test `tests/test_feat_sources.py`; module side `scripts/build/feats.js` (`feat_labels` -> tagged names) |
| the build pin (what is steered, and why a build is a steer and not a guarantee) | `utils/class_func/build_steer.py` -- read its module docstring first. Hooks: class → `util.chooseClass` (`fitting_classes`) · scores → `power_role.stat_order` (`stat_priority`), `stats.roll_stats` (`preferred_main_stat`), `feats.pinned_feat_ability_floors` (`gate_feats`) · weapon / armor / shield → `armor_and_weapon_chooser` (`weapon_pick`, `armor_band`, `wants_shield`) · spells → `spells.py` (`weight_spells`) · feats → `feats.pinned_feat_chooser` (`next_feat_wish`) · the measurement → `selection.audit_build` after `choose_build_archetype` in `main_test.py` |
| which builds are offered and which classes fit one | `build_steer.offered` / `ranked_classes` / `class_fit`; published as `builds` by `selection.options()` |
| the build pin's behaviour test (hit share, lift over the dice, misses reported) | `tests/test_build_steer.py` |
| the two guarantees that live in the feat-budget phase (pinned chains realized in full; a talent floor per pinned sphere) and the post-build audits | `main_test.phase_path_of_war_and_spheres` → `selection.audit_disciplines` / `selection.audit_spheres` |
| the unmet-pin report on the payload | `selection_report` in `payload.py::PAYLOAD_KEYS`, written at the end of `generate_random_char` |
| a pick made in a CLASSIC input field that names nothing (race, class, region, alignment, deity): rolled AND reported | `util._report_miss` (race / class / region) · `alignment_and_deity.choose_alignment` (`_ALIGNMENT_ALIASES`: `N` is True Neutral) · `alignment_and_deity.find_deity` + `randomize_deity`. All land in `selection_report`; the `_RANDOM_SENTINELS` and the "random <group>" tokens are not misses. Test: `tests/test_field_picks.py` |
| a class row left on Random (`selection.classes` entries `"random"` / `"random <group>"`) | resolved as an open row by `selection._resolve_classes` (`_open_class_group`), DRAWN by `selection.roll_open_classes`, which `util.select_classes` calls before it reads `pinned_classes` -- family rows first. The phase itself still draws nothing |
| what a backend can do beyond the request keys | `selection.FEATURES`, published as `features` by `selection.options()` |
| the contract gate (options round-trip as pins, level cases, a POST through Flask) | `gates/validate_selection.py` |
| the behaviour test (pins honoured, unmet pins reported, no pin no change; sabotage-proven) | `tests/test_selection.py` |
| the Foundry side (per-player named concepts, the editor, the old-backend guard) | module repo: `scripts/selection-concepts.js`, wired in `scripts/generator-launch.js`; test `tools/selection_concepts.test.mjs` |
| the Foundry dialog's class rows, and how they become the request (`planClassRows`: one unlevelled row is the classic `class` input, anything more is `selection.classes`) | module repo: `scripts/class-rows.js`; merged with the active concept in `selection-concepts.js::applySelectionToRequest`; stored under `classRows.json` (`shared/storage.js`); test `tools/class_rows.test.mjs`. The dialog generates from its own Generate button (`generator-launch.js::openGeneratorDialog`) -- no location starts a generation itself |

### Where do I find what a random character can and cannot reach?

| Looking for | Where |
|---|---|
| can the generator grant THIS feat, and on which character (feats are judged by proof: a witness is planned from the requirement tree and generated with the feat picked) | `scripts/build/prove_reachability.py` (`plan`, `attempt`, `STATES`) → `json/requirements/reachability_proof.json` + `docs/reachability_proof.md` (GENERATED); minutes to run, by hand, after any change to feat requirements or the pinned-feat chooser |
| the measured list for every OTHER catalogue: reachable / unreachable / never-checked, with the blocking requirement | `docs/reachability_census.md` (summary) and `json/requirements/reachability_census.json` (every option) -- both GENERATED, never hand-edited |
| the measurement itself (the spy on `no_prereq_loop`, the structural readers for archetypes / domains / spells, `PENDING` for what it does not read yet) | `scripts/build/census_reachability.py`; takes minutes, so it is run by hand and after any change to prerequisite handling |
| the named reasons, and the counts they cover | `json/requirements/reachability_exceptions.json` (hand-maintained reasons; counts rewritten by `--accept`) |
| the gate (proof and census both taken from today's data; counts match exactly both ways; every state and kind has a reason) | `scripts/gates/validate_reachability.py` -- feats by `PROOF_STATES`, the rest by census |
| the text-matching it measures | `generic_func.no_prereq_loop` + `FILTER_WORDS` + `prereq_part_satisfied`; the pool of satisfied words is built in `chooseable.py` |
| the TYPED requirement checker that is to replace it (three answers: `MET` / `UNMET` / `UNKNOWN`; leaf kinds in `LEAVES`; what is read off a character in `Facts`) | `utils/class_func/requirements.py`; test `tests/test_requirements.py`. In the pipeline for FEATS only (stage B1): `generic_func.no_prereq_loop(..., catalogue='feats')`, called from `feats.get_feats_without_prerequisites` / `choosing_feats`. An unread leaf falls back to `generic_func.fragment_text_matches`; what cannot change for a character is cached on it as `_requirement_standing` (`requirements.could_ever`). Talent pools, Spheres, `feats.pinned_feat_chooser` and `feat_tax._resolve_chain` are still the text matcher (`generic_func.text_matches`) |
| what a NAME in a requirement is and who has it (class features with the level that grants them, archetype features, racial traits, creature types, archetypes) -- the one registry both the reader and the checker ask | `utils/class_func/names.py` (`class_features`, `archetype_features`, `race_traits`, `race_type`, `feature_key`); read by `build_requirements.read_leaf` and `requirements.Facts.has_feature` |
| the classes and class features requirements ask for that the generator has no data for (a list to decide from) | `docs/classes_not_in_generator.md` -- GENERATED by `build_requirements.write_missing_classes` |
| a feat's SKILL-RANK requirement: is it met, can it still be met, and the ranks being put on the sheet (ranks are assigned BEFORE feats, so they are moved, not reserved) | check: `requirements.Facts.can_have_ranks` (+ `settle_floors`, `skill_floors`: what the held feats already rest on) · keep: `skill_ranks.settle_skill_commitments` (called before `specialize_skill_choice_feats` and on the final feat list in `generate_random_char`) · `skill_ranks.note_assigned` (ranks onto the character as `skill_ranks_assigned`; `skill_ranks_fixed` = skills that neither give nor take) · `hold_named_skills` · gate `tests/test_skill_commitments.py` |
| is a character PROFICIENT with a weapon, armor or shield a feat names | `proficiency.proficient` (class table + the race's Weapon Familiarity + proficiency feats; None for words it cannot place) · table `json/weapon_proficiency.json`, DERIVED from each class's proficiency prose by `scripts/build/build_weapon_proficiency.py` · armor and shields from `json/armor_proficiency.json` · gate `gates/validate_weapon_proficiency.py` (fresh, a hand-written sample, every listed weapon named in its class text) |
| what a feat FORBIDS ("cannot be a druid", "no patron deity") | a `not` LEAF wrapping a tree (`requirements._leaf`), so no walker works toward the forbidden thing · read by `build_requirements._negated` (only a feat, class, race, archetype or a class feature the registry knows) |
| "any two CRITICAL feats", "one metamagic feat" | `feats_of_kind` leaf · tags per feat = the feat files' `type` tokens and 0/1 columns (`build_requirements.feat_tags` -> `tags` in `json/requirements/feats.json`) · counted by `requirements.Facts.count_tagged` · a pinned feat works toward it in `feats.pinned_feat_chooser::take_one_of_kind` |
| a class option the character CHOSE (a discovery, an arcana, a wild talent, a combat style) as a requirement, and pinning one | leaf `class_option` · record `character.class_options_chosen` (`selection.note_class_option`, called by both choosers in `generic_func`) · names `names.class_options` / `names.option_key` over `json/class_data/<class>.json` · pin: selection key `class_options` (`selection.take_pinned_option`, `report_class_options`); backend only, no picker in the module yet · gate `tests/test_class_option_pins.py` |
| base saves, languages spoken, age, prepared vs spontaneous casting as requirements | leaves `base_save` (`character.save_bases`), `language` (`character.languages_known`, set by `language.language_chooser`), `age`, `spellcasting` with `mode` (`names.PREPARED_CASTERS` / `SPONTANEOUS_CASTERS`) |
| which HOMEBREW feats are offered, and which slot each competes for | `feats.metzofitz_feat_frame` (every row of `data/Metzofitz_Feats.csv`, behind `homebrew_feat_amount`) · `feats.metzofitz_slot` (type tokens -> Combat / Metamagic / Item Creation / General) · who may TAKE one is the requirement table's business, never the row's type · gate `tests/test_homebrew_families.py` |
| a rule that holds for a whole FAMILY of feats ("a [Psionic] feat needs a psionic character") | `families` in `json/requirements/requirement_overrides.json` (tag -> gate tree, why, exceptions) · put in front of each row's own requirement by `build_requirements.with_family_gates`, so every reader of `json/requirements/feats.json` sees it |
| the MYTHIC versions of the psionic feats | `data/Metzofitz_Mythic_Psionic_Feats.csv`: parked on 2026-11-21, when the base feats were restored in `data/Metzofitz_Feats.csv`; NO reader |
| which skill a requirement's skill NAME means ("Knowledge (arcana)", "any Perform skill", "Jump") | `names.skill_keys` over `data.skills`; `validate_requirements.py` refuses a `skill_ranks` leaf for any other name |
| the race ROSTER: which races can be rolled, and the files each one needs (a race is a key of `PlayableRaces.json`; `util.race_chooser` rolls from those keys) | `json/PlayableRaces.json` (traits, Languages, favoured-class options) · `json/racial_stat_changes.json` (ability modifiers) · `json/races.json` (age / height / weight dice, size, land speed) · `data.races` (the list, in the dialog's order); gates `validate_race_roster.py` (the four agree with each other and with the Foundry dialog's `RACE_NAMES` and race Items) + `validate_racial_stats.py`; behaviour `tests/test_race_roster.py`; module half `tools/race_roster.test.mjs` |
| optimized-build role floors a cell is KNOWN to miss, each with its measurement, waiting on a ruling (warns; fails when stale) | `tests/test_optimized_builds.py::UNDER_FLOOR_PENDING` |
| bringing a scraped race into the roster (the 23 added 2026-11-19; the scrape, the hand fixes and where each number came from) | `scripts/build/import_missing_races.py` (reads the fragments of `json/races_json_missing_data.json`, splices into the three race files; `--check`) |
| a race's creature type, and a race that counts as another (aquatic elf as elf, svirfneblin as gnome) | `names.race_type` (the entry's type trait) · `requirements.RACE_COUNTS_AS` |
| a random pick taking the feats it needs first (chain buying; off under the house feat tax) | `feats.chain_buying_on`, `chain_ends`, `chain_to`, used by `feats.choosing_feats`; gate `tests/test_feat_chains.py` |
| a hand-authored READING of a prerequisite phrase (one phrase, a family of phrases by pattern, a whole feat), and the names read as races / classes the generator cannot make | `json/requirements/requirement_overrides.json` (hand-edited; format in the docstring of `scripts/build/build_requirements.py`) |
| checking those readings without reading JSON: every pattern with the phrases it caught, story and outside-the-model calls first | `docs/requirements_review.md` -- GENERATED by `build_requirements.write_review` |
| a feat's STORY requirement reaching the sheet ("Story Hooks" in the biography) | `requirements.feat_story_hooks` / `story_hooks` -> `_bs_brief['story_hooks']` in `main_test.py` -> `backstory.structured_bio` |
| what a requirement can ask about Path of War and mythic (maneuvers / stances known per discipline, initiator level, mythic tier) | `character.martial_knowledge` (written at the end of `path_of_war`'s bundle build) and `character.mythic_rank`, read by `requirements.Facts`; discipline names from `names.disciplines` |
| class features a requirement asks for by size ("sneak attack +3d6") | `names.SCALED_FEATURES` / `scaled_feature_levels` (read as class levels) |
| feat-file rows with rules text where the prerequisite should be (never granted until repaired) | leaf kind `lost_in_data`, from `build_requirements._LOST_PREREQUISITE`; listed in `docs/classes_not_in_generator.md` |
| the requirement trees, and how prose becomes one | `json/requirements/feats.json` (GENERATED) by `scripts/build/build_requirements.py` (`read_leaf` patterns, `Vocabulary`); hand readings in `json/requirements/requirement_overrides.json` (`fragments` first, `feats` rarely); `--worklist N` for what is still unread |
| the gate on that table (current, every feat has a row, every leaf is known, the unread count is the recorded one) | `scripts/gates/validate_requirements.py` + `json/requirements/requirements_progress.json` |
| old engine vs new, decision by decision, before any cut-over | `scripts/build/shadow_requirements.py` → `docs/requirements_shadow.md` (GENERATED) |

### Where do I find professions (ranks, feats, the buff)?

| Looking for | Where |
|---|---|
| ONE GOD: whether a trait, a prose prerequisite or a warpriest blessing belongs to the character's own deity (a trait's `requirement_faith` is the deity's PORTFOLIO, not its name) | `utils/class_func/faith.py` (`serves`, `phrase`, `grants_blessing`) -- read its module docstring first. Asked by `traits.trait_selector_limits`, by `generic_func.text_matches` / `fragment_text_matches` BEFORE the filter words, and by the warpriest blessing call in `main_test.phase_class_options` (`generic_class_option_chooser(allow=...)`). Feats that name a deity outright are the typed `deity` leaf in `requirements.py`. Gate `scripts/gates/validate_one_deity.py` (the data) + ledger `json/requirements/faith_unplaced.json` (faiths no deity in `deity.json` matches); test `tests/test_one_deity.py` (generated characters) |
| pinning a domain (selection `domains`; taken only from the deity's own list) and listing bloodlines for a picker (pinned through `class_options`) | `selection.take_pinned_domains` / `report_domains` / `_resolve_domains`, read by `domain_inquisition.domain_chooser`; `selection.options` (`domains`, `bloodlines`); test `tests/test_domain_pins.py`; module side `scripts/selection-concepts.js` (`domainsFieldset`, `bloodlineFieldset`) |
| a profession's associate skills (the rank thresholds, kept when ranks are gained) and where the sheet tabulates them | `profession_chooser.ASSOCIATE_SKILL_RANKS` / `_pick_associate_skills`; module `scripts/build/buffs.js` (`fillAssociateSkillsBuff`, `fillSkillSynergiesBuff`, `PROFESSION_BUFFS`) |
| the Death HP Pool's maximum (base plus only the extenders the character has) | module `scripts/build/death-hp.js` (`deathHpFormula`, `deathHpExtenders`), applied in `build/weapon-finishing.js::addHouseFeatures`; test `tools/death_hp.test.mjs` |
| the fingerprint a generated measurement records of the data it was taken from (line endings folded) | `scripts/_harness.py::data_hash` |
| the rank pool, the caps (10 each, one at 15 with True Calling), the profession feats | `utils/class_func/profession_chooser.py` (`profession_chooser`, `PROFESSION_FEATS`, `_cap_for`) |
| pool ranks vs ordinary skill ranks on a profession (`buff_ranks` / `skill_ranks` on each `profession_ranks` row; `ranks` is their total) | `profession_chooser.profession_chooser` writes the split; `apply_always_improving_ranks` adds ordinary ranks to the True Calling profession ONLY |
| how many ordinary ranks Profession may be handed, asked BEFORE the skill walk | `profession_chooser.always_improving_room` → `skill_ranks.skill_cap` (read by `get_selectable_skills` and `assign_skill_ranks`) |
| where the profession feats go (NOT into `feats`; they still cost a general slot each) | reserved in `main_test.phase_path_of_war_and_spheres` (`_prof_feat_n`), exported as `profession_feats` / `profession_feat_desc` by `payload.py` |
| the tests | `tests/test_field_picks.py` (caps, the split, feats out of the general list; sabotage-proven) · `tests/test_skill_ranks.py::test_always_improving_gate` · `tests/test_feat_sources.py` (the general track is its sources minus the profession slots) |
| the Foundry side: ranks on the permanent Professions buff, subskills at their ordinary ranks, feats under the Professions divider | module repo: `scripts/build/professions.js` (the one reader: `professionEntries`, `professionFeats`) → `build/buffs.js::fillProfessionsBuff`, `build/skills.js`, `build/feats.js`; test `tools/professions.test.mjs` |

### Where do I find blank mode (the Blank Character Generator)?

| Looking for | Where |
|---|---|
| the `blank` input (named key, popped like `selection`) | `app.py::update_character_data` pop → `process_input_values` → `main_test.generate_random_char(blank_request=…)`; classes and levels arrive as `selection.classes` |
| how a blank sheet is made (generate, then empty by type), what is kept, what is rebuilt | `utils/class_func/blank.py` -- `apply`, `KEEP`, `NEUTRAL`; called last in `generate_random_char` |
| the slot rows and where each count comes from | `blank.slots` (its docstring names every owner); empty professions are the `professions` section (`BLANK_PROFESSIONS`), present when professions are on |
| what a blank sheet carries beyond its placeholders (the whole custom-buff set, both skill-ranks buffs, empty professions, the `Assist Check (TAG)` example) | module repo: `scripts/build/buffs.js::addCustomBuffs` (`isBlankSheet`, `teamExampleBuffs`), template `team_buffs.json`, tag from `scripts/shared/buff-tag.js`; test `tools/professions.test.mjs` |
| the `slots` payload key | `payload.py::PAYLOAD_KEYS`; `[]` on every generated character |
| the capability flag a client checks first | `blank: true` in `selection.options()` (`GET /selection_options`) |
| the contract gate / the behaviour test (two seeds, one sheet) | `gates/validate_blank.py` / `tests/test_blank.py` |
| the Foundry side (dialog, request, placeholders, the second button) | module repo: `scripts/blank-character.js`, `scripts/build/slots.js`, `scripts/button-locations.js` + `button.js`; test `tools/blank_character.test.mjs` |

## Consumers / deploys (details in auto-memory + skills)

- **The blessed table workflow is two-step**: (1) generate + inject an NPC with the
  `pf1e_random_char_generator` module, (2) run the `pf1-conditional-applier` macro on the actor to
  wire class-feature/PoW/Spheres/spell conditionals onto its weapons. There is deliberately no
  creation-time conditional consumer — the applier is idempotent and handles retargets/labels.
  User-facing walkthrough: the module repo's `README.md`.
- FoundryVTT module `pf1e_random_char_generator`: repo in `%LOCALAPPDATA%`-adjacent
  `FoundryVTT\Data\modules` (NOT Documents\GitHub); GitLab MRs; release via its `release.ps1`.
  - `scripts/button-locations.js` owns WHERE the generator button appears (floating / Token scene
    controls / sidebar tab rail / Create Actor dialog) — four `client` settings registered in
    `scripts/module.js`, hooks registered unconditionally and each reading its setting when it fires.
    The click sequence itself is `scripts/generator-launch.js::runGenerator(overrides)`; `button.js`
    is now just the floating location. ⚠ Foundry changed shapes between generations and both are
    live here: `getSceneControlButtons` gets a Record keyed `tokens` on v13 and an Array keyed
    `token` before it, and render hooks pass a native `HTMLElement` on v13 vs jQuery on v10–v12.
    `tools/button_locations.test.mjs` is the gate.
  - `scripts/createCharacter.js` builds the PC Actor; `scripts/createCompanions.js` builds one Actor
    per `bonded_creatures` entry (spec §8 D1/D2/D10 — its header owns the pf1 patching rules that
    [`tickets: feature/companion-sheets` 02](https://github.com/The-Data-is-a-lie/tickets/blob/main/tks/pathfinder-char-creator/feature/companion-sheets/02-pf1-actor-patching.md)
    settled). The bands on a bonded creature's sheet are `scripts/companion-sections.js`, which is
    PURE (no `game`, no Actor) so `tools/create_companions.test.mjs` can drive every branch headless;
    `evolutionItems()` there is the eidolon's `Evolutions` band, and `tools/create_eidolon.test.mjs`
    replays the `summoner` fixture through the same harness. Note `createCompanions.js::findSource`
    matches `entry.pf_content` BEFORE `entry.species` — an eidolon's species is its base-form slug,
    not its actor name. `scripts/skills-dict.js` holds skill name → pf1 id and must stay in lockstep with
    `utils/data.py::SKILL_IDS`; ⚠ `modify-abilities.js` still declares its own identical copy —
    the dedupe is pending, and its header says so.
- Web sheet: standalone `Pathfinder-Character-Sheet` repo in `FoundryVTT\Data` — the only web front
  end (the Flask copy at `/sheet` was deleted and will not be revived). One file per tab under
  `scripts/tabs/`, each exposing `window.SheetTab<Name>`; register a new one in the `TABS` array in
  `scripts/sheet.js` and add its `<script>` to `index.html`. A tab that returns `null` for an
  irrelevant character gets an `emptyState(...)` from its `TABS` entry (`path-of-war.js`,
  `psionics.js`).
- Backend deploy: Docker Hub image + Render, via `deploy.ps1`.

## Docs & rules

`docs/homebrew_rules.md` (house rules — source of truth) · `docs/feature_spec_todo.md` (PoW
spec) · `docs/pow_conditional_decision_rules.md` / `spheres_conditional_decision_rules.md`.

**In-flight design efforts moved out of this repo** on 2026-08-05 — they increasingly span the
backend, the Foundry module and the web sheet at once, so a tracker living inside one of the three
was the wrong home. They now live in the **`tickets` repo**
(<https://github.com/The-Data-is-a-lie/tickets>) under
`tks/pathfinder-char-creator/<problem-type>/<effort>/`, in the okf-bundles format. See
[`docs/wayfinder.md`](wayfinder.md).

Each effort is a `map.md` (destination, notes, decisions-so-far index, fog, out-of-scope) plus one
flat file per decision ticket beside it. A ticket is a *question*, not a task; the **frontier** is
every open, unclaimed ticket whose `Blocked by:` list is fully resolved.

`architecture/scripts-and-phases` is the newest, and the one that touches this file: finishing the
three mechanisms this repo built and stopped applying — `@phase` (2 of ~11 orderable blocks),
`_harness` (done, 2026-08-05) and the payload manifest (not yet). Its ticket 03 owns the
`Backend/scripts/` split described at the top of this doc.

Of the five `feature/` efforts, three are **OPEN**:

- `companion-sheets/` — every bonded creature arrives as its own usable sheet: a Foundry Actor, a
  pre-filled web-sheet Companions tab. Charted 2026-08-03, four tickets, **01, 02 and 04 resolved**;
  the frontier is 03, which gates the web-sheet slice. **Succeeds** `companions/` and does not reopen
  §8's D1–D10.
- `class-pool/` — every class the generator knows about either rolls with full support or carries a
  named blocker (→ §10). **CLOSED 2026-08-03**: all six Occult Adventures classes entered the pool
  (`data.occult_classes` is empty); only `stalker`/`zealot` are still held out, by
  `data.pow_classes_pending_foundry`, filtered at `util.py::_available_class_pool`.
- `class-choices/` — every rollable class picks the right number of class options, at the right
  levels, legally, and visibly on both sheets, with a validator to keep it true (→ §11). Charted
  2026-08-03, five tickets. **Its "class list is final at 61" gate is stale** — §12 made it 68.

**Both new maps are parked**, by decision: neither is worked until `companion-sheets/` reaches its
finish line, and `class-choices/` additionally waits on `class-pool/` so its audit covers the final
class list. Two are **CLOSED** — `companions/` (bonded creatures →
`feature_spec_todo.md` §8, closed 2026-08-01, ticket 07 deferred to v1.1) and `psionics/` (→ §9,
closed 2026-07-31). A closed map is history; the live work list is `docs/plan_1.0_finish.md`, and the
spec section is the authority.

This repo no longer carries `.claude/skills/`. The domain knowledge that lived there (path-of-war,
spheres-of-power, trainers-and-professions, foundry-conditionals, foundry-sheet-references,
multi-buff-distributor, fantasy-expert, changelog, pull-requests, commit-conventions) now lives in
the **OKF `pathfinder` bundle** — reach it via the `oks-bundles` skill (local clone:
`C:/Users/Daniel/okf-bundles`, area indexes under `oks/pathfinder/`).
