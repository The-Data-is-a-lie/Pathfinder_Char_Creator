from math import ceil, floor
import random

from utils import data
from utils.class_func.skill_ranks import misc_homebrew_enabled
from utils.class_func import selection

_BAB_MULT = {'H': 1.0, 'M': 0.75, 'L': 0.5}

# Presentation order for multiclass characters: strongest casters win level ties.
_CASTER_TIER_RANK = {'high': 0, 'mid': 1, 'low': 2}

# The hard ceiling on a character's TOTAL level, and the only one there is: a requested level above
# this is clamped, not rejected, because the caller is asking for a random character rather than a
# specific one. Named rather than left as a literal because three subsystems now reason about the
# 20-to-40 band -- class-choice schedules keep granting up there while spells and maneuvers stop at
# `capped_level` -- so "how high can a character go" is a question with more than one reader.
#
# 20 is where Paizo's tables stop; everything above it is house rules, and 40 is where the house
# stops. Enforced by test_house_invariants, not by this line alone: the clamp is silent, so a
# regression here would produce a level-60 character rather than an error.
MAX_CHARACTER_LEVEL = 40


def randomize_level(character, min_num, max_num, flaw_amount=0):
    if not isinstance(min_num, int) or min_num <= 0:
        min_num = 1
    if not isinstance(max_num, int) or max_num <= 0:
        max_num = 20
    if selection.pinned_class_levels(character) is not None:
        _pinned_levels(character, min_num, max_num, flaw_amount)
        return
    pre_level = random.randint(min_num, max(min_num, max_num))
    level = min(pre_level, MAX_CHARACTER_LEVEL)

    # select_classes stored the class names; every class needs at least 1 level, so a total level
    # below the rolled class count truncates the picks (a level-2 character caps at 2 classes).
    picks = getattr(character, '_class_picks', None) or [character.c_class]
    picks = picks[:max(1, min(len(picks), level))]
    # OPTIMIZED MODE (spec 15, ruling 8): a multiclass is a dip -- every extra class takes exactly
    # 1 level and the primary keeps the rest. Random mode keeps the uniform scatter (and its
    # draws). The role phase runs before the level phase, so `role` is authoritative here.
    if getattr(character, 'role', None) and len(picks) > 1:
        class_levels = [level - (len(picks) - 1)] + [1] * (len(picks) - 1)
    else:
        class_levels = _split_levels(level, len(picks))
    _build_classes(character, picks, class_levels)

    update_level(character, level, flaw_amount)


def _pinned_levels(character, min_num, max_num, flaw_amount):
    """SELECTION MODE (A3/A4): the level phase for a character whose classes are pinned.

    The arithmetic is selection.resolve_levels (the gate pins its three cases); this is the part
    that needs the character: the roll, the optimizer's dip shape, the ceiling, and the primary.

    * The level range is rolled ONLY when some pick is unlevelled -- a fully levelled list ignores
      the range, so it makes no draw for it.
    * A pinned class is never truncated away by a low roll; the total rises to fit instead.
    * The FIRST pinned class is the primary, whatever the levels say. Unpinned, the primary is
      the class with the most levels; a pin list is ordered precisely so the caller can say
      otherwise.
    """
    picks = list(getattr(character, '_class_picks', None) or [character.c_class])
    pins = selection.pinned_class_levels(character)
    wanted = [pins.get(name) for name in picks]
    rolled = 0
    if any(level is None for level in wanted):
        rolled = min(random.randint(min_num, max(min_num, max_num)), MAX_CHARACTER_LEVEL)

    def split(total, count):
        # OPTIMIZED MODE (ruling 8) fills what is unpinned with its own shape: an unlevelled
        # primary keeps everything and every other unlevelled class is a one-level dip.
        if getattr(character, 'role', None):
            if wanted[0] is None:
                return [total - (count - 1)] + [1] * (count - 1)
            return [1] * count
        return _split_levels(total, count)

    class_levels = selection.resolve_levels(wanted, rolled, split)
    if sum(class_levels) > MAX_CHARACTER_LEVEL:
        selection.unmet(character, f'classes: total level {sum(class_levels)}',
                        f'a character stops at level {MAX_CHARACTER_LEVEL}; '
                        f'levels were taken from the last class first')
        class_levels = selection.cap_total(class_levels, MAX_CHARACTER_LEVEL)
    _build_classes(character, picks, class_levels, primary=picks[0])
    update_level(character, sum(class_levels), flaw_amount)


def _split_levels(total, count):
    """Split total levels across count classes: everyone starts at 1, each remaining level lands
    on a uniformly random class."""
    levels = [1] * count
    for _ in range(total - count):
        levels[random.randrange(count)] += 1
    return levels


def _build_classes(character, picks, class_levels, primary=None):
    character.classes = []
    for i, (name, lvl) in enumerate(zip(picks, class_levels)):
        character.classes.append({
            'name': name,
            # Display name for the FoundryVTT class item; .title() matches every_class.json,
            # e.g. "barbarian (unchained)" -> "Barbarian (Unchained)".
            'display': name.title(),
            'level': lvl,
            'bab_type': character.class_data[name]['bab'],
            'casting_level_string': str(character.class_data[name]['casting level']).lower(),
            'roll_order': i,
            # capped levels exist for things like spells (progressions stop at 20)
            'capped_level': min(lvl, 20),
        })

    # Presentation order everywhere (payload classes/spellbooks, sheet summary, spellbook
    # slots): level desc, level ties broken by caster tier (high > mid > low), then roll order.
    character.classes.sort(key=lambda c: (
        -c['level'],
        _CASTER_TIER_RANK.get(c['casting_level_string'], 3),
        c['roll_order']))

    # primary class = most levels; ties keep the first-ROLLED class (legacy scalar semantics,
    # independent of the tier-ranked list order above)
    character.primary_class_index = min(
        range(len(character.classes)),
        key=lambda i: (-character.classes[i]['level'], character.classes[i]['roll_order']))
    # SELECTION MODE (A3): the first pinned class is the primary by the caller's say-so.
    if primary is not None:
        character.primary_class_index = next(
            (i for i, c in enumerate(character.classes) if c['name'] == primary),
            character.primary_class_index)

    _sync_legacy_class_aliases(character)


def _sync_legacy_class_aliases(character):
    """Point the legacy scalar fields at the class list: c_class* at the primary entry, c_class_2*
    at the highest-leveled secondary (Foundry-compat plumbing only — backend subsystems should
    loop character.classes, which also covers classes 3 and 4)."""
    primary = character.classes[character.primary_class_index]
    character.c_class = primary['name']
    character.c_class_display = primary['display']
    character.c_class_level = primary['level']
    character.capped_level_1 = primary['capped_level']

    secondaries = sorted(
        (c for c in character.classes if c is not primary),
        key=lambda c: (-c['level'], c['roll_order']))
    if secondaries:
        character.c_class_2 = secondaries[0]['name']
        character.c_class_2_level = secondaries[0]['level']
        character.capped_level_2 = secondaries[0]['capped_level']
    else:
        character.c_class_2 = ''
        character.c_class_2_level = 0
        character.capped_level_2 = 0


def level_feat_count(level):
    """How many feats a character has from its levels alone: PF1's one at every odd level."""
    return ceil(level / 2)


#should this be update feats, since we're updating feat amount [it 100% depends on level]
def update_level(character, level, flaw_amount=None):
    """House feat economy (oks/pathfinder/house-rules/feat-economy.md): on top of the PF1 odd-level
    feats, flaw feats DIMINISH -- the first 2 flaws grant 1 feat each, the 4th grants the 3rd
    (0->0, 1->1, 2->2, 3->2, 4->3), zero at zero flaws, and the whole grant sits behind the
    misc_homebrew_rules catch-all flag; homebrew additionally grants the story cadence
    1 + level//5 and the backstory flavor feat.

    THERE ARE NO SEPARATE "CREATION FEATS" (ruled with Daniel 2026-12-07). Sieg's Character
    Building doc lists "Two bonus Feats. (Character Creation Feats)" under "If you did everything
    above you have" -- and what is above is the minor flaw ("get a free feat") and the major flaw
    ("a second feat can be obtained"). They ARE the first two flaw feats. This function used to
    add two to the normal bucket as well, so a character with a minor and a major flaw had four
    feats where the table gives two."""
    character.level = level
    flaws = flaw_amount or 0

    character.normal_feat_amount = level_feat_count(character.level)
    character.flaw_feat_amount = (min(floor(flaws / 2 + 1), 3)
                                  if flaws and misc_homebrew_enabled(character) else 0)
    character.story_feat_amount = 0
    character.flavor_feat_amount = 0
    if character.homebrew_feat_amount not in ('N', 'n'):
        character.story_feat_amount = 1 + floor(character.level / 5)
        character.flavor_feat_amount = 1

    character.feat_amounts = character.normal_feat_amount + character.flaw_feat_amount + character.story_feat_amount + character.flavor_feat_amount


    _update_bab_total(character)
    _update_saves(character)


def update_level_ability_score(character, level):
    character.level=level
    character.extra_ability_score_levels=floor(level/4)



def _update_bab_total(character):
    """PF1 multiclass BAB: each class's progression applies to its own levels, floored per class,
    then summed (H x1, M x0.75, L x0.5). character.bab stays the primary class's tier letter."""
    if getattr(character, 'classes', None):
        character.bab = character.classes[character.primary_class_index]['bab_type']
        character.bab_total = sum(
            floor(c['level'] * _BAB_MULT.get(c['bab_type'], 1.0)) for c in character.classes)
    else:
        # legacy fallback for callers that set a level before select_classes/randomize_level ran
        character.bab = character.class_data[character.c_class]['bab']
        character.bab_total = floor(character.level * _BAB_MULT.get(character.bab, 1.0))


def _update_saves(character):
    """PF1 multiclass base saves: per class, a good save contributes 2 + level//2 and a poor save
    level//3, summed across classes (no ability mods — the sheet adds those)."""
    entries = (getattr(character, 'classes', None)
               or [{'name': character.c_class, 'level': character.level}])
    save_bases = {'fort': 0, 'ref': 0, 'will': 0}
    for entry in entries:
        goods = data.good_saves.get(entry['name'], [])
        for save in save_bases:
            save_bases[save] += (2 + entry['level'] // 2) if save in goods else entry['level'] // 3
    character.save_bases = save_bases
