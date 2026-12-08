# Requirement checker: shadow comparison

**Generated** by `Backend/scripts/build/shadow_requirements.py`. Do not edit by hand.

204 characters (68 classes x levels [1, 10, 20] x 1 seed(s)), 0 failed to generate. 4,962,494 (character, feat) decisions compared: the text matcher on its own against the typed checker with no fallback.

| Outcome | Decisions | Share | Distinct feats |
|---|---:|---:|---:|
| both yes | 701,408 | 14.1% | 607 |
| both no | 3,205,193 | 64.6% | 1,244 |
| waved through | 65,026 | 1.3% | 156 |
| freed | 49,553 | 1.0% | 172 |
| unknown, offered today | 131,714 | 2.7% | 85 |
| unknown, refused today | 809,600 | 16.3% | 392 |

## Waved through

Offered today, UNMET under the checker. The leaf kinds that fail:

| Leaf kind | Decisions |
|---|---:|
| feat | 21,216 |
| skill_ranks | 17,606 |
| deity | 14,312 |
| race | 7,130 |
| unparsed | 5,597 |
| caster_level | 4,220 |
| class_feature | 2,004 |
| spellcasting | 662 |
| proficiency | 406 |
| class_level | 77 |
| character_level | 26 |
| bab | 11 |

Examples:

- **agile tongue** — needs to be grippli
- **airy step** — needs to be sylph
- **alignment channel** — needs the channel energy class feature
- **allied spellcaster** — needs caster level 1 (has -2)
- **ancestral scorn** — needs 5 ranks in intimidate (at most 3 possible); needs to be tiefling
- **aquatic ancestry** — needs to be undine
- **arcane armor training** — not read yet: light armor proficiency; needs caster level 3 (has 1)
- **arcane blast** — needs caster level 10 (has 1)

## Freed

Refused today, MET under the checker. The leaf kinds these feats carry:

| Leaf kind | Decisions |
|---|---:|
| ability | 16,399 |
| character_level | 15,382 |
| race | 12,964 |
| skill_ranks | 7,528 |
| feat | 5,255 |
| size | 3,968 |
| class_level | 3,543 |
| alignment | 3,247 |
| bab | 3,128 |
| caster_level | 1,216 |
| spellcasting | 531 |
| class_feature | 351 |
| deity | 23 |

Examples:

- **airy step** — Sylph.
- **ancestral scorn** — Intimidate 5 ranks, tiefling.
- **angel wings** — Angelic Blood, aasimar, character level 10th.
- **angelic blood** — Con 13, aasimar.
- **angelic flesh** — Angelic Blood, aasimar.
- **arcane talent** — Cha 10; elf, Half-Elf, or gnome.
- **arcane veil** — spell focus (illusion), arcane spellcaster, caster level 9th
- **armor of the pit** — Tiefling.

## Unknown, offered today

Offered today; the checker cannot say, because a fragment is unread:

| Leaf kind | Decisions |
|---|---:|
| unparsed | 101,752 |
| proficiency | 29,962 |

Examples:

- **accursed critical** — not read yet: ability to cast bestow curse or major curse
- **arcane armor training** — not read yet: light armor proficiency
- **arcane trap suppressor** — not read yet: ability to cast dispel magic or greater dispel magic as a spell or spell-like ability
- **biomech pilot** — not read yet: bonded mech/vessel or ability to craft a mech
- **blade of terror** — not read yet: ability to generate a mind blade; not read yet: knowledge of one blade skill and one terror
- **blowout shot deed** — not read yet: grit class feature or amateur gunslingeruc feat
- **bolstered resilience** — not read yet: damage reduction
- **bounding hammer** — not read yet: proficiency with hammer

## Unknown, refused today

Refused today; the checker cannot say, because a fragment is unread:

| Leaf kind | Decisions |
|---|---:|
| unparsed | 791,593 |
| proficiency | 24,002 |
| class_level | 139 |
| feat | 74 |
| class_feature | 26 |

Examples:

- **accursed** — not read yet: you must carry a curse that can be lifted only by a quest or similar great undertaking; not read yet: or have the cursed birth background
- **adamantine ore** — not read yet: mossling; not read yet: stone body trait; not read yet: 1st level only
- **adaptive counterstrike** — not read yet: weapon training class feature with a melee weapon
- **adept channel** — not read yet: summon familiar class ability
- **advanced defensive combat training** — not read yet: bellf lower network 10 tpa
- **advanced study** — not read yet: benefit choose one martial disciple class you have at least 4 levels of. you add two maneuvers or one stance from that class available disciplines to that class maneuvers or stances known. alternatively; not read yet: you can instead choose a single maneuver or stance to learn from disciplines that are not available to you from that class. you must meet the for maneuvers and stances gained with this feat as normal
- **ammo drop** — not read yet: proficient with sling
- **ancient draconic** — not read yet: arcane caster level 5th; not read yet: speaks draconic
