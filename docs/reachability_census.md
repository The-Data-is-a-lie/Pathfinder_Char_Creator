# Reachability census

**Generated** by `Backend/scripts/build/census_reachability.py`. Do not edit by hand; re-run the script. The full lists are in `Backend/json/requirements/reachability_census.json`.

Population: 408 characters (68 classes x levels [1, 10, 20] x 2 seeds), 0 failed to generate.

An option is **reachable** when some character was offered it (observed catalogues) or its table key can be reached (structural ones). **Unchecked** counts options carrying a requirement the chooser never reads.

| Catalogue | Method | Options | Reachable | Unreachable | Unchecked |
|---|---|---:|---:|---:|---:|
| `class_options:alchemist:discoveries` | observed eligibility | 143 | 110 | 33 | 0 |
| `class_options:barbarian:rage_powers` | observed eligibility | 173 | 113 | 60 | 0 |
| `class_options:hunter:animal_focus` | observed eligibility | 84 | 21 | 63 | 0 |
| `class_options:investigator:investigator_talents` | observed eligibility | 43 | 38 | 5 | 1 |
| `class_options:magus:arcana` | observed eligibility | 122 | 93 | 29 | 4 |
| `class_options:ninja:ninja_talents` | observed eligibility | 207 | 178 | 29 | 2 |
| `class_options:rogue:rogue_talents` | observed eligibility | 161 | 144 | 17 | 2 |
| `class_options:shifter:shifter_aspects` | observed eligibility | 27 | 25 | 2 | 0 |
| `class_options:skald:rage_powers` | observed eligibility | 174 | 55 | 119 | 0 |
| `class_options:slayer:slayer_talents` | observed eligibility | 194 | 162 | 32 | 2 |
| `class_options:vigilante:social_talents` | observed eligibility | 46 | 42 | 4 | 0 |
| `class_options:vigilante:vigilante_talents` | observed eligibility | 82 | 82 | 0 | 0 |
| `feats` | observed eligibility | 3016 | 1590 | 1426 | 504 |
| `sphere_talents` | observed eligibility | 2462 | 2169 | 293 | 316 |
| `archetypes` | structure | 1303 | 1272 | 31 |  |
| `cleric_domains` | structure | 37 | 35 | 2 |  |
| `cleric_subdomains` | structure | 1 | 0 | 1 |  |
| `druid_domains` | structure | 26 | 26 | 0 |  |
| `spells` | structure | 2825 | 2817 | 8 |  |

## What blocks the unreachable options

### `class_options:alchemist:discoveries`

| Blocker | Options |
|---|---:|
| another option by name (feat / talent) | 21 |
| prose / other | 6 |
| race | 5 |
| no single character met every requirement | 2 |
| class level | 1 |

Examples:

- **alter simulacrum** — `alchemist 10, alchemical simulacrum`
- **blackstar bomb** — `drow, void bomb`
- **boneshard bomb** — `alchemical zombie`
- **change alignment** — `alchemist 12, infusion`
- **directed bomb** — `point blank shot, precise shot`
- **elixir of the thundering heavens** — `alchemist 8, touch injection`

### `class_options:barbarian:rage_powers`

| Blocker | Options |
|---|---:|
| another option by name (feat / talent) | 43 |
| prose / other | 19 |
| race | 2 |
| class feature | 1 |
| class level | 1 |

Examples:

- **ancestor totem, greater** — `barbarian 10, ancestor totem`
- **battle roar** — `barbarian 6, intimidating glare`
- **beast totem, greater** — `barbarian 10, beast totem`
- **bestial climber** — `barbarian 6, raging climber`
- **bloody bite** — `half-orc, animal fury`
- **brawler, greater** — `brawler`

### `class_options:hunter:animal_focus`

| Blocker | Options |
|---|---:|
| prose / other | 63 |

Examples:

- **aboleth** — `pelagic hunter`
- **ant** — `verminous hunter`
- **beaver** — `courtly hunter`
- **bee** — `scarab stalker`
- **beetle** — `verminous hunter`
- **cat** — `scarab stalker`

### `class_options:investigator:investigator_talents`

| Blocker | Options |
|---|---:|
| prose / other | 4 |
| class level | 2 |

Examples:

- **confusing strike* (ex)** — `investigator 19`
- **greater combat inspiration (ex)** — `investigator 19th level, combat inspiration`
- **numerical alchemy, greater (su)** — `investigator 11, numerical alchemy`
- **numerical strike, greater* (ex)** — `investigator 13, numerical strike`
- **numerical strike, masterful* (ex)** — `investigator 17, numerical strike, greater numerical strike`

### `class_options:magus:arcana`

| Blocker | Options |
|---|---:|
| prose / other | 12 |
| class level | 8 |
| race | 5 |
| spellcasting | 4 |
| another option by name (feat / talent) | 2 |
| size | 1 |

Examples:

- **arcane redoubt, greater** — `magus 12, arcane redoubt`
- **bane blade** — `magus 15`
- **black blade riposte** — `magus 9, black blade class ability`
- **born to the black blade** — `black blade class ability`
- **distant spellstrike** — `magus 12, ranged spellstrike`
- **doublefire wand** — `magus 15, wand wielder arcana`

### `class_options:ninja:ninja_talents`

| Blocker | Options |
|---|---:|
| another option by name (feat / talent) | 18 |
| prose / other | 10 |
| level (unspecified class) | 1 |
| class level | 1 |
| alignment | 1 |

Examples:

- **aligned disguise** — `disguise self`
- **blinding bomb** — `choking bomb`
- **blinding strike** — `obscuring blow, 15th level`
- **bombers discovery** — `bomber`
- **choking bomb** — `poison bomb trick`
- **confounding blades** — `slow reactions`

### `class_options:rogue:rogue_talents`

| Blocker | Options |
|---|---:|
| another option by name (feat / talent) | 11 |
| prose / other | 5 |
| level (unspecified class) | 1 |
| alignment | 1 |

Examples:

- **aligned disguise** — `disguise self`
- **blinding strike** — `obscuring blow, 15th level`
- **bombers discovery** — `bomber`
- **confounding blades** — `slow reactions`
- **deadly sneak** — `powerful sneak`
- **demon lantern** — `int 11, minor magic`

### `class_options:shifter:shifter_aspects`

| Blocker | Options |
|---|---:|
| prose / other | 2 |

Examples:

- **dragon** — `dragonblood shifter`
- **fey** — `feyform shifter`

### `class_options:skald:rage_powers`

| Blocker | Options |
|---|---:|
| class level | 108 |
| another option by name (feat / talent) | 65 |
| prose / other | 21 |
| race | 2 |
| alignment | 1 |
| class feature | 1 |
| level (unspecified class) | 1 |
| spellcasting | 1 |

Examples:

- **ancestor totem** — `barbarian 6, lesser ancestor totem`
- **ancestor totem, greater** — `barbarian 10, ancestor totem`
- **atavism totem** — `barbarian 6`
- **atavism totem, greater** — `barbarian 10`
- **battle roar** — `barbarian 6, intimidating glare`
- **beast totem** — `barbarian 6, lesser beast totem`

### `class_options:slayer:slayer_talents`

| Blocker | Options |
|---|---:|
| another option by name (feat / talent) | 15 |
| prose / other | 14 |
| class level | 2 |
| level (unspecified class) | 1 |
| race | 1 |
| alignment | 1 |

Examples:

- **aligned disguise** — `disguise self`
- **blinding strike** — `obscuring blow, 15th level`
- **bombers discovery** — `bomber`
- **catfolk slayer** — `catfolk, varies`
- **confounding blades** — `slow reactions`
- **deadly range** — `slayer 4th level`

### `class_options:vigilante:social_talents`

| Blocker | Options |
|---|---:|
| prose / other | 4 |
| class level | 2 |
| race | 1 |
| level (unspecified class) | 1 |
| spellcasting | 1 |

Examples:

- **guise of life (su)** — `must be a corporeal undead creature to select this talent humanoid vigilantes with the negative energy affinity racial trait can also select this talent, gaining a human social identity`
- **guise of unlife (su)** — `must be a living creature to select this talent`
- **renown (ex)** — `must be within a number of miles equal to his vigilante level  a vigilante can hold renown in a limited number of communities (normally one, with other social talents allowing two) if he gains renown in a new community, he must decide which one of his previous communities to lose these effects are subject to gm approval for example, the gm might rule that an npc or monster has not heard any tales about the vigilante or, a foe may have a starting attitude toward him that's one category worse, rather than one category better`
- **safe house (ex)** — `must be an area no larger in volume than a cube that is a number of feet per side equal to 10 feet per vigilante level the safe house can be arranged any way he likes and it can be part of a larger building, like a secret room or an underground cave objects within this safe house can't be located by any effect that is less powerful than a discern location spell at 7th level, this protection from being located also applies to creatures in the safe house at 13th level, the entire area is protected from scrying effects (though not mundane snooping) like a mage's private sanctum`

### `feats`

| Blocker | Options |
|---|---:|
| prose / other | 526 |
| another option by name (feat / talent) | 374 |
| no single character met every requirement | 230 |
| race | 228 |
| class feature | 173 |
| class level | 63 |
| level (unspecified class) | 10 |
| spellcasting | 7 |
| bonded creature | 3 |
| alignment | 3 |
| size | 2 |
| ability score | 2 |
| deity | 2 |
| proficiency | 1 |
| character level | 1 |

Examples:

- **a candle beneath the night sky** — `soul candle class feature, two sagitta stellaris maneuvers known`
- **abacinite miner** — `pragian, 1st level`
- **aberrant form** — `cha 15, passion class feature`
- **aberrant form (akashic)** — `veilweaving modifier +3, passion class feature`
- **absolute focus** — `autohypnosis 3 ranks, focus powers class feature`
- **absorb violent energies** — `kineticist 1st, cannot possess cold blast`

### `sphere_talents`

| Blocker | Options |
|---|---:|
| prose / other | 247 |
| another option by name (feat / talent) | 43 |
| spellcasting | 11 |
| no single character met every requirement | 6 |
| bonded creature | 5 |
| size | 4 |
| base attack bonus | 3 |
| alignment | 2 |
| level (unspecified class) | 1 |

Examples:

- **adaptation** — `protection sphere (energy resistance (aegis, ward)), caster level 10th`
- **advanced cohorts** — `leadership sphere, (cohort) package, diplomacy 5 ranks`
- **affix** — `telekinesis sphere (effortless telekinesis (advanced), idle concentration), caster level 10th`
- **air travel** — `leadership sphere, (followers) package, diplomacy 10 ranks`
- **alchemical dragon** — `alchemy sphere, barroom sphere`
- **all part of the plan** — `craft (traps) 5 ranks, trap sphere (rapid placement)`

### `cleric_domains`

| Blocker | Options |
|---|---:|
| no deity grants it | 2 |

Examples:

- **Erosion** — ``
- **Vermin** — ``

### `spells`

| Blocker | Options |
|---|---:|
| on no rollable class list at a castable level | 8 |

## Requirements that are never checked

### `class_options:investigator:investigator_talents`

| Waved through | Options |
|---|---:|
| skill ranks | 1 |

### `class_options:magus:arcana`

| Waved through | Options |
|---|---:|
| spellcasting ("cast", "ability to") | 2 |
| craft / profession | 2 |

### `class_options:ninja:ninja_talents`

| Waved through | Options |
|---|---:|
| spellcasting ("cast", "ability to") | 1 |
| craft / profession | 1 |

### `class_options:rogue:rogue_talents`

| Waved through | Options |
|---|---:|
| spellcasting ("cast", "ability to") | 1 |
| craft / profession | 1 |

### `class_options:slayer:slayer_talents`

| Waved through | Options |
|---|---:|
| spellcasting ("cast", "ability to") | 1 |
| craft / profession | 1 |

### `feats`

| Waved through | Options |
|---|---:|
| skill ranks (possible at this level; not yet committed) | 365 |
| spellcasting ("cast", "ability to") | 79 |
| proficiency | 40 |
| skill ranks | 35 |
| deity | 5 |
| craft / profession | 2 |

### `sphere_talents`

| Waved through | Options |
|---|---:|
| caster level | 226 |
| skill ranks | 86 |
| spellcasting ("cast", "ability to") | 3 |
| craft / profession | 2 |
| proficiency | 2 |

### Class-option buckets rolled uniformly

| Bucket | Options | With a prerequisite | Prerequisite read |
|---|---:|---:|---|
| `arcana` | 122 | 68 | yes |
| `armor_training` | 12 | 0 | no |
| `cruelty` | 4 | 0 | no |
| `curses` | 41 | 0 | no |
| `discoveries` | 150 | 102 | yes |
| `exploits` | 79 | 0 | no |
| `hexes` | 169 | 0 | no |
| `investigator_talents` | 43 | 26 | yes |
| `ki_powers` | 9 | 0 | no |
| `mercy` | 4 | 0 | no |
| `mysteries` | 331 | 0 | no |
| `ninja_talents` | 207 | 35 | yes |
| `rage_powers` | 173 | 121 | yes |
| `rogue_talents` | 161 | 25 | yes |
| `slayer_talents` | 196 | 41 | yes |
| `social_talents` | 46 | 23 | yes |
| `vigilante_talents` | 82 | 9 | yes |
| `weapon_training` | 21 | 0 | no |

## Tables nothing reaches

- `archetypes` / **Monk (Unchained)**: 14 options — no rollable class resolves to this key (e.g. Black Asp, Brazen Disciple, Disciple of Wholeness, Elemental Monk)
- `archetypes` / **Summoner (Unchained)**: 9 options — no rollable class resolves to this key (e.g. Construct Caller, Devil Binder, Devil Impostor, Fey Caller)
- `archetypes` / **Stalker**: 5 options — no rollable class resolves to this key (e.g. Brutal_Slayer, Bushi, Privateer, Soul_Hunter)
- `archetypes` / **Zealot**: 3 options — no rollable class resolves to this key (e.g. Discordant_Crusader, Excruciator, Void_Prophet)
- `cleric_subdomains` / **subdomains**: 1 options — no chooser reads cleric_domains.json["subdomains"] (e.g. Ice subdomain)

## Feat rows the chooser is never handed

| File: type | Rows | Examples |
|---|---:|---|
| feats.csv: Mythic | 15 | Drink Is Life, Dual Path, Extra Mythic Power, Extra Path Ability |
| feats.csv: Monster | 9 | Ability Focus, Empower Spell-Like Ability, Flyby Attack, Hover |
| feats.csv: Monster, Combat | 2 | Awesome Blow, Multiattack |
| feats.csv: General | 2 | False Focus, Theurgy |
| feats.csv: Armor | 2 | Strength of a Warrior (Con), Strength of a Warrior (Str) |
| feats.csv: Grit | 1 | Deft Shootist Deed |
| Metzofitz_Feats.csv: General, Metaconstruction | 1 | Saboteur |
| Metzofitz_Feats.csv: General | 1 | Pale Theologian |

## Not yet censused

- **path_of_war** — maneuvers and stances: legality is code in path_of_war._maneuver_pool / _prereq_count, including the "prereq bootstrap" relaxation
- **mythic** — mythic feats and path abilities: mythic._namesakes_held and _ability_prereq_ok, which is fail-open for anything it cannot read
- **psionics** — powers known per manifester class
- **companions** — companion and familiar feats: companion_feats.legal_for_companion (already fail-closed)
- **traits_and_flaws** — traits and mechanical flaws
