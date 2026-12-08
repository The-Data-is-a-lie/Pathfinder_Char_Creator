from utils import data
from utils.class_func import luck
import random, re
from math import floor
# Start of major task: skills assignment

# House skill rules (oks/pathfinder/house-rules/skills-and-hp.md), all gated on the homebrew flag:
#   * rank floor -- any 2-ranks/level class grants 4 instead
#   * per-skill cap -- up to 3 ranks per character level in one skill (vs the usual 1/level)
#   * background ranks -- +2/level spendable only on the background skills below
# BACKGROUND_SKILLS is PF Unchained's background list intersected with data.skills (artistry/lore
# are unrenderable, see data.py) minus "profession", whose ranks live in the profession subsystem.
BACKGROUND_SKILLS = [
    "appraise", "craft", "handle animal", "knowledge engineering", "knowledge geography",
    "knowledge history", "knowledge nobility", "linguistics", "perform", "sleight of hand",
]


def homebrew_enabled(character):
    """The house-rule gate; same flag convention as level_and_bab.update_level."""
    return str(getattr(character, 'homebrew_feat_amount', 'N')) not in ('N', 'n')


def misc_homebrew_enabled(character):
    """Catch-all flag for homebrew rules too small for their own Yes/No input question (currently:
    the 2->4 skill-rank floor and the diminishing flaw-feat grant in level_and_bab.update_level).
    Absent attribute -> OFF, so bare fakes/tests stay standard PF1; the generator defaults it on
    (generate_random_char misc_homebrew_rules='Y'), and it is not exposed as an API input yet --
    see docs/homebrew_rules.md backlog."""
    return str(getattr(character, 'misc_homebrew_rules', 'N')) not in ('N', 'n')


def class_skill_points(character, name):
    """Points-per-level for a class, with the house rank floor (2 -> 4) when the misc-homebrew
    flag is on. Unknown classes fall back to the 2/level minimum (floored to 4 like any other 2)."""
    if name in character.class_data:
        points = int(character.class_data[name]["skill points at each level"])
    else:
        points = 2
        print("couldn't find this class's skills, using default scaling", points)
    if misc_homebrew_enabled(character) and points == 2:
        points = 4
    return points


def per_skill_cap(character):
    """Max ranks in one skill: 3/character level under the house rules, else the PF1 level cap."""
    return 3 * character.level if homebrew_enabled(character) else character.level


def final_ability_score(character, stat):
    """FINAL ability score for ``stat``: base roll + inherent bonuses + level-up
    bumps. ``inherents`` / ``level_up_stats`` are ``{stat: bonus}`` dicts and may
    be absent (e.g. inherents disabled), so we read them defensively."""
    inherents = getattr(character, 'inherents', {}) or {}
    level_ups = getattr(character, 'level_up_stats', {}) or {}
    inh = inherents.get(stat, 0) if isinstance(inherents, dict) else 0
    lvl = level_ups.get(stat, 0) if isinstance(level_ups, dict) else 0
    return getattr(character, stat) + inh + lvl


def final_ability_mod(character, stat):
    """Ability modifier derived from the FINAL score (see final_ability_score)."""
    return floor((final_ability_score(character, stat) - 10) / 2)


def highest_mental_mod(character):
    """Highest mental ability modifier using each stat's FINAL score
    (base roll + inherent bonuses + level-up bumps), not just the base roll.

    Bonus skill ranks scale off the best mental ability, so an Int/Wis/Cha that
    was boosted by inherents or level-up bumps now grants the extra ranks it
    should.
    """
    return max(final_ability_mod(character, s) for s in ('int', 'wis', 'cha'))

def has_always_improving(character):
    """True when the character took the homebrew 'Always Improving' profession feat, which is the ONLY
    way ordinary skill ranks may be spent in a Profession (profession_chooser.PROFESSION_FEATS).
    Requires profession_chooser to have run first -- see the ordering note in main_test.py."""
    feats = getattr(character, 'profession_feats', None) or []
    return any(str(f).startswith("Always Improving") for f in feats)


def skill_cap(character, skill, max_skill_ranks):
    """Max ranks ``skill`` can hold. Every skill takes ``max_skill_ranks`` except Profession, which
    takes only what Always Improving has room for (profession_chooser.always_improving_room)."""
    if skill == 'profession':
        from utils.class_func.profession_chooser import always_improving_room
        return min(max_skill_ranks, always_improving_room(character))
    return max_skill_ranks


def skill_rank_budget(character, skill_ranks_level):
    """TOTAL skill ranks the character is owed.

    PF1 multiclass: every class grants its own points-per-level rate for its own levels, and the
    mental mod applies per character level. The ``max(1, ...)`` is PF1's "at least 1 rank per level
    regardless of an Int penalty" floor, applied PER CLASS LEVEL -- without it a 2/level class with a
    negative mental mod budgeted ZERO ranks (and went negative at -3, leaving every skill blank).
    ``skill_ranks_level`` is the favored-class contribution.
    """
    mental_mod = highest_mental_mod(character)
    budget = 0
    for entry in character.classes:
        points = class_skill_points(character, entry['name'])
        budget += max(1, points + mental_mod) * entry['level']
    budget += skill_ranks_level
    # Luck's workhorse currency (oks/pathfinder/house-rules/luck.md): 5 ranks buy +1 luck, and a
    # seller gets "2 ... skill points for -1 luck". Applied to the BUDGET rather than to the
    # allocation, so skills_selector still spends every rank it is given and the existing
    # sum(skill_ranks) == skill_rank_budget invariant stays true -- the budget itself shrank, which
    # is exactly the property ticket 06 asserts.
    stake = luck.stake_of(character)
    _before = budget
    _spent = luck.settle(stake, luck.CURRENCY_SKILL_RANKS, budget)
    budget -= _spent
    # THE PAYOUT IS NO LONGER ADDED HERE. It rides a pf1 `bonusSkillRanks` change on the Negative
    # Luck Payout item, which lands on system.details.skills.bonus -- the sheet's own "bonus ranks"
    # pool. That leaves the ranks UNSPENT for the player to place rather than pre-scattered by
    # skills_selector, which is the honest shape for a payout the character chose to buy.
    #
    # The buy side still settles here: it shrinks a budget this function owns, and the existing
    # sum(skill_ranks) == skill_rank_budget invariant depends on that happening before allocation.
    _received = luck.payout(stake, luck.PAYOUT_SKILL_POINTS)
    luck.record_audit(character, 'skill_ranks', _before, _spent, _received, max(0, budget))
    return max(0, budget)


def skills_selector(character, skills, skill_rank_level):
    """
    randomly grabs a subset of skills then assigns skill ranks to them (up to character level for each)
    to prevent any high stats characters from breaking the function, we max them out at character level for all in game skills

    Every rank in the budget IS spent: the selectable set is topped up until it can physically hold the
    budget, and the walk only draws from skills with room left. Any shortfall is reported, never silent.

    param (skills list from the data section)
    return
    - skill ranks (Dictionary)
    """

    all_skills = getattr(data, skills)
    # max ranks in one skill: house 3/level cap under homebrew, else the PF1 character-level cap
    max_skill_ranks = per_skill_cap(character)
    skill_ranks = {}

    selectable_skills, budget, not_selectable_skills = get_selectable_skills(character, all_skills, skill_rank_level)
    assign_skill_ranks(character, selectable_skills, not_selectable_skills, budget, max_skill_ranks, skill_ranks)
    # Zero-fill BEFORE the background pass: assign_dummy_zeroes overwrites its skills with 0, and
    # background ranks may land on skills outside the main sample.
    assign_dummy_zeroes(not_selectable_skills, skill_ranks)
    background_spent = assign_background_ranks(character, skill_ranks, max_skill_ranks)

    # Record the budget so downstream code (and test_skill_ranks.py) can check the invariant without
    # recomputing it, then verify the spend was exact.
    character.skill_rank_budget = budget + background_spent
    total = sum(skill_ranks.values())
    if total != character.skill_rank_budget:
        print(f"skill_ranks: WARNING assigned {total} of {character.skill_rank_budget} ranks "
              f"({character.skill_rank_budget - total} unplaced)")

    return skill_ranks


def assign_background_ranks(character, skill_ranks, max_skill_ranks):
    """House rule: +2 background-only skill ranks per level. Runs AFTER the ordinary walk so each
    skill's remaining room already accounts for adventurer ranks (which may themselves have landed
    on background skills -- the rule allows that). Returns the ranks actually spent; a shortfall is
    only possible when every background skill is capped, and is reported, never silent."""
    if not homebrew_enabled(character):
        return 0
    budget = 2 * character.level
    before = sum(skill_ranks.values())
    assign_skill_ranks(character, list(BACKGROUND_SKILLS), [], budget, max_skill_ranks, skill_ranks)
    spent = sum(skill_ranks.values()) - before
    if spent < budget:
        print(f"skill_ranks: background skills all capped -- placed {spent} of {budget} background ranks")
    return spent


def get_selectable_skills(character,all_skills, skill_ranks_level):
    # Use the FINAL highest mental mod (base + inherents + level-ups), not the base roll.
    mental_mod = highest_mental_mod(character)
    budget = skill_rank_budget(character, skill_ranks_level)
    print("Skill rank budget:", budget)

    # Professions run on their own homebrew rank pool (profession_chooser), so ordinary ranks may only
    # be spent there with the 'Always Improving' feat.
    max_skill_ranks = per_skill_cap(character)
    pool = [s for s in all_skills
            if s != 'profession' or (has_always_improving(character)
                                     and skill_cap(character, s, max_skill_ranks) > 0)]

    # breadth of distinct skills keys off the primary class's per-level rate (house floor included)
    primary = character.classes[character.primary_class_index]
    primary_points = class_skill_points(character, primary['name'])
    scaling = primary_points + mental_mod

    skill_number = scaling + random.randint(abs(mental_mod), abs(mental_mod)+8)
    skill_number = max(1, min(skill_number, len(pool)))
    selectable_skills = random.sample(pool, k=skill_number)

    # Capacity guarantee: a narrow sample can't hold a big budget (each skill caps at per_skill_cap),
    # and the leftover used to be dropped on the floor. Widen the sample ONLY when it's actually short,
    # so focused characters stay focused.
    capacity = sum(skill_cap(character, s, max_skill_ranks) for s in selectable_skills)
    if capacity < budget:
        spare = [s for s in pool if s not in selectable_skills]
        random.shuffle(spare)
        while spare and capacity < budget:
            selectable_skills.append(spare.pop())
            capacity += skill_cap(character, selectable_skills[-1], max_skill_ranks)
        if capacity < budget:
            # Every skill in the game maxed and still short -- clamp loudly rather than silently.
            print(f"skill_ranks: budget {budget} exceeds max capacity {capacity} "
                  f"({len(selectable_skills)} skills x {max_skill_ranks} ranks); clamping to capacity")
            budget = capacity

    not_selectable_skills = []
    for skill in all_skills:
        if skill not in selectable_skills:
            not_selectable_skills.append(skill)

    return selectable_skills, budget, not_selectable_skills


def assign_skill_ranks(character, selectable_skills, not_selectable_skills, budget, max_skill_ranks, skill_ranks):
    """Spend the budget down to exactly zero, 1-3 ranks at a time (the chunking is what gives NPCs their
    uneven, lived-in skill profile). Skills are retired from the draw once full, so the walk can't spin
    on a maxed skill and can't exit with ranks still in hand."""
    remaining = budget
    open_skills = list(dict.fromkeys(selectable_skills))   # dedupe, preserve order

    # OPTIMIZED MODE (spec 15, wall pass): ac_combat-primary roles bank 3 Acrobatics ranks first
    # -- the RAW fighting-defensively +3 unlock the metric's posture model scores. Random mode
    # never has a role, and the draw below is untouched either way.
    role = getattr(character, 'role', None)
    if role and 'ac_combat' in (role.get('primaries') or []):
        banked = min(3, max_skill_ranks, remaining)
        if banked > 0:
            skill_ranks['acrobatics'] = max(skill_ranks.get('acrobatics', 0), banked)
            remaining -= banked

    while remaining > 0 and open_skills:
        skill = random.choice(open_skills)
        cap = skill_cap(character, skill, max_skill_ranks)
        room = cap - skill_ranks.get(skill, 0)
        ranks_to_assign = min(random.randint(1, 3), remaining, room)
        if ranks_to_assign <= 0:
            open_skills.remove(skill)
            continue
        skill_ranks[skill] = skill_ranks.get(skill, 0) + ranks_to_assign
        remaining -= ranks_to_assign
        if skill_ranks[skill] >= cap:
            open_skills.remove(skill)

# --------------------------------------------------------------------------- #
# Commitments: ranks a held feat needs, moved to where it needs them.
#
# The skill step runs before feats and spends its budget to zero, so "this feat needs Bluff 6
# ranks" cannot be honoured by RESERVING ranks: they are already placed. It is honoured by MOVING
# them. `requirements.Facts.can_have_ranks` answers, pick by pick, whether the move is still
# possible; `settle_skill_commitments` makes it. Nothing is created: the total is the budget
# before and after.
# --------------------------------------------------------------------------- #
def note_assigned(character, skill_ranks):
    """Put the assigned ranks where the requirement checker can read them, and name the skills
    that neither give ranks up nor take more because another step reads them as they are now."""
    character.skill_ranks_assigned = skill_ranks          # the SAME dict the payload exports
    # Linguistics: the languages are chosen from its ranks. Profession: ranks there are Always
    # Improving's, folded onto the professions already.
    character.skill_ranks_fixed = {'linguistics', 'profession'}
    character.skill_rank_floors = {}
    role = getattr(character, 'role', None)
    if role and 'ac_combat' in (role.get('primaries') or []):
        # The optimizer banked Acrobatics for the fighting-defensively unlock; it keeps them.
        character.skill_rank_floors['acrobatics'] = min(3, int(skill_ranks.get('acrobatics', 0) or 0))


def hold_named_skills(character, feat_names):
    """A feat that NAMES a skill -- "Skill Focus (Stealth)" -- was pointed at it for the ranks it
    has now (its bonus doubles at 10). Those ranks stay where they are."""
    ranks = getattr(character, 'skill_ranks_assigned', None)
    if not isinstance(ranks, dict):
        return
    from utils.class_func import names
    floors = character.skill_rank_floors
    for feat in feat_names or []:
        inner = re.search(r'\((.*)\)\s*$', str(feat))
        for piece in re.split(r',', inner.group(1)) if inner else []:
            keys = names.skill_keys(piece)
            if len(keys) == 1 and keys[0] in ranks:
                floors[keys[0]] = max(floors.get(keys[0], 0), int(ranks[keys[0]] or 0))


def settle_skill_commitments(character, feat_names):
    """Move ranks so every held feat that rests on skill ranks has them on the sheet.

    One rank at a time, from the skill with the most to spare (ties by name), so the cost is
    spread and no dice are rolled: a character that holds no such feat is untouched, RNG included.
    Returns the shortfalls `[(skill, needed, has)]` -- empty when every promise was kept, which
    is always unless a feat reached the sheet without going through the checker.
    """
    ranks = getattr(character, 'skill_ranks_assigned', None)
    if not isinstance(ranks, dict):
        return []
    from utils.class_func import requirements
    facts = requirements.Facts(character)
    # The feats NAMED, and the skills held where they are: not the whole held-names pool, which
    # also carries the feats a chain hands over free (their requirements are waived, so no ranks
    # are moved for them). The checker counted those conservatively while feats were being
    # chosen, so what is asked for here always fits in what it promised.
    floors = dict(getattr(character, 'skill_rank_floors', None) or {})
    for skill, floor in requirements.skill_floors(feat_names or [], facts).items():
        floors[skill] = max(floors.get(skill, 0), floor)
    fixed = facts.skill_fixed
    moved = character.__dict__.setdefault('skill_ranks_moved', [])
    short = []
    for skill in sorted(floors):
        while int(ranks.get(skill, 0) or 0) < floors[skill]:
            donors = [(ranks[name] - floors.get(name, 0), name) for name in ranks
                      if name != skill and name not in fixed and ranks[name] - floors.get(name, 0) > 0]
            if skill in fixed or not donors:
                short.append((skill, floors[skill], int(ranks.get(skill, 0) or 0)))
                break
            _spare, donor = max(donors)
            ranks[donor] -= 1
            ranks[skill] = int(ranks.get(skill, 0) or 0) + 1
            moved.append((donor, skill))
    return short


def assign_dummy_zeroes(not_selectable_skills, skill_ranks):
    for unassigned_skill in not_selectable_skills:
        # setdefault, not assignment: the optimized wall pre-banks Acrobatics ranks before the
        # walk, and an unconditional zero here silently erased them. Identical for random mode,
        # where no key is ever pre-set.
        skill_ranks.setdefault(unassigned_skill, 0)

    return skill_ranks

