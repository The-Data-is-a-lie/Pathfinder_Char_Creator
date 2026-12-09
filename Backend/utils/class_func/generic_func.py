from utils import data
from utils.class_func import faith, selection
import random, re
from math import floor, ceil
import pandas as pd

# NOTE: nothing in THIS module still uses `data`, `floor` or `ceil` -- the pick arithmetic they
# served moved into class_choice_schedule.json (class-choices ticket 01). They stay because
# `feats.py` does `from generic_func import *` and then uses a bare `data` (feats.py:360), so the
# names are load-bearing by leak. Removing them belongs to the wildcard-import cleanup, which the
# scripts map keeps deliberately separate; deleting them here fails three tests.


def levels_for(character, class_name, bucket, class_level, schedule_attr='class_choice_schedule'):
    """The class levels at which `class_name` gains a pick in `bucket`, up to `class_level`.

    The one seam over Backend/json/class_choice_schedule.json (class-choices ticket 01). A bucket
    declares EITHER a compact rule {start, every} OR an explicit {levels: []}; both expand to the
    same thing here, so no caller needs to know which form it got. The count is len(...) and the
    k-th pick's level stamp is [k-1], which is why the three choosers below no longer carry any
    arithmetic of their own -- a wrong count used to mean a wrong stamp, because they were derived
    twice from the same formula.

    NOTHING IS CAPPED AT 20. Class levels reach 40 (level_and_bab.py:19), and above 20th the game
    is homebrew: a level-30 character goes on gaining talents and rage powers at their class's own
    cadence. That is this codebase's existing model rather than a new rule -- spells and maneuvers
    read `capped_level` (min(level, 20)) because there is no 10th-level spell, while class choices
    read the uncapped class level. An explicit list continues via `repeat` (tile the whole list
    every N levels, so deliberate holes survive) or `then_every` (keep going at a cadence); a list
    with neither is the whole story, like the warpriest's two 1st-level blessings.

    Returns [] for a bucket with no row. That is a mistake rather than a state, and the thing that
    catches it is validate_class_choices.py (ticket 05), not a guard here.

    `schedule_attr` (mythic map, ticket 03): the mythic path-ability schedule is a PARALLEL table
    with this same schema, keyed by TIER where a class schedule is keyed by level -- a second axis
    file, not a sixth convention. Mythic calls pass schedule_attr='mythic_schedule' and the tier
    where the class level would go; every other call site omits it and reads exactly the table it
    always read. Its gate is validate_mythic.py, not validate_class_choices.py.
    """
    table = (getattr(character, schedule_attr, None) or {}).get('classes', {})
    row = (table.get(class_name) or {}).get('buckets', {}).get(bucket)
    if not row:
        return []
    if 'levels' in row:
        listed = list(row['levels'])
        out = [lvl for lvl in listed if lvl <= class_level]
        period = row.get('repeat')
        if period:
            shift = period
            while listed[0] + shift <= class_level:
                out += [lvl + shift for lvl in listed if lvl + shift <= class_level]
                shift += period
            out.sort()   # stamps are levels[k-1]; an unsorted tile would mis-date every pick
        elif row.get('then_every'):
            nxt = listed[-1] + row['then_every']
            while nxt <= class_level:
                out.append(nxt)
                nxt += row['then_every']
        return out
    return list(range(row['start'], class_level + 1, row['every']))


def _record_choice_level(character, dict_name, choice, level):
    """Record the CLASS level at which a class choice (hex, talent, …) was picked, keyed exactly
    like class features (bucket -> choice -> level), for export.

    Class level, not character level: the schedules are per-class, which is what lets a rogue 4 /
    magus 6 draw on each class's own level. So a rogue talent on a 10th-level character can stamp
    2, and that is correct. Ticket 01 ruling 3 -- this docstring used to say "character level",
    which no writer has ever passed."""
    levels = character.data_dict.setdefault('class feature levels', {})
    levels.setdefault(dict_name, {})[choice] = level


def record_bucket_owner(character, dict_name, class_name):
    """Record which class granted a class-feature bucket (bucket -> class name), for the
    Foundry module's per-class Class Features dividers. First writer wins when two classes
    share a bucket (barbarian + skald both feed rage_powers)."""
    owners = character.data_dict.setdefault('class feature owners', {})
    owners.setdefault(dict_name, class_name)


def class_entry_for(character, class_1):
    """The character's class entry for class_1 (any slot), or None. Multiclass-aware replacement
    for the old `character.c_class == class_1` gates: a chooser fires for whichever class grants
    it, scaled by THAT class's own level."""
    classes = getattr(character, 'classes', [])
    for entry in classes:
        if entry['name'] == class_1:
            return entry
    # archetype_data() strips " (unchained)" from character.c_class mid-pipeline (data lookups),
    # so late gates keyed on the stripped form must still resolve the unchained entry. Exact
    # matches above always win (a roll can contain both monk and monk (unchained)).
    for entry in classes:
        if entry['name'].replace(' (unchained)', '') == class_1:
            return entry
    return None


# Start of Generic class options chooser
def generic_class_option_chooser(character, class_1,  dataset_name, dataset_name_2 = None, dataset_name_3 = None, multiple = None, level=None, level_2 = None, alternate_dataset = False, dict_name="Talents", allow=None) :
    """Pick `class_1`'s option(s) from `dataset_name` and file them under `dict_name`.

    `allow(name) -> bool`, when given, narrows a MULTIPLE pick to the options it accepts before
    anything is drawn or pinned. It is how a warpriest's blessings are held to its deity's domains
    (`faith.grants_blessing`): an option outside it is not in the pool, so neither a random draw
    nor a pin can take it, and a pin it refuses is reported as unmet like any other.
    """
    class_entry = class_entry_for(character, class_1)
    if class_entry is not None:
        class_level = class_entry['level']
        dataset = getattr(character, class_1, {}).get(dataset_name, {}).keys()
        from utils.class_func.feats import bonus_searcher

        if not multiple:
            # A pinned class option (selection `class_options`) is taken when this list offers it;
            # with no pin the draw is exactly what it was.
            choice = selection.take_pinned_option(character, list(dataset)) or random.choice(list(dataset))
            selection.note_class_option(character, choice)
            description = getattr(character, class_1, {None}).get(dataset_name, {None}).get(choice,{None})


            # merge into the existing buckets — a straight assignment would clobber the picks of
            # every earlier single-pick chooser (bloodline vs order vs curse across classes)
            if character.data_dict['class features'] in ([], {}):
                character.data_dict['class features'] = {dict_name: {choice: description}}
            else:
                character.data_dict['class features'].setdefault(dict_name, {})[choice] = description
            # Single-pick class features (bloodline, order, mystery, curse) are gained at 1st
            # level -- and that 1 used to be hardcoded right here, which made every single-pick
            # bucket invisible to the schedule table and therefore to ticket 05's gate. The rows
            # now exist (`levels: [1]`) and this reads them, so "a call site with no row" is a
            # detectable state rather than a silently correct one. The fallback keeps a missing
            # row from changing a stamp; catching it is validate_class_choices.py's job.
            single = levels_for(character, class_1, dict_name, class_level)
            _record_choice_level(character, dict_name, choice, single[0] if single else 1)
            record_bucket_owner(character, dict_name, class_entry['name'])

            chosen_desc = {choice: description}
            character.bonus_feats = bonus_searcher(character, choice, chosen_desc, 'feats')
            character.bonus_spells = bonus_searcher(character, choice, chosen_desc, 'spells')
            return chosen_desc
        
        else:
            # The schedule, already truncated to this class's level (ticket 01). Was
            # data.amount[class][dataset], filtered inline by the loop condition below.
            levels = levels_for(character, class_1, dict_name, class_level)

            # Start with base dataset
            dataset = getattr(character, class_1, {}).get(dataset_name, {})
            # If alternate_dataset is True, determine depth
            if alternate_dataset:
                if dataset_name_2 is None and dataset_name_3 is None:
                    print("1")
                elif dataset_name_2 and not dataset_name_3:
                    dataset = dataset.get(dataset_name_2, {})
                    print("2")
                elif dataset_name_3:
                    dataset = dataset.get(dataset_name_2, {}).get(dataset_name_3, {})
                    print("3")
                

            dataset_list = list(dataset.keys())
            if allow is not None:
                dataset_list = [name for name in dataset_list if allow(name)]
            chosen_set = set()
            i = 0

            dataset_2 = getattr(character, class_1, {}).get(dataset_name_2, {})
            dataset_2_list = list(dataset_2.keys())

            while i < len(levels):
                if dataset_name_2 != None and class_level >= level and alternate_dataset == False:
                    dataset_list.extend(dataset_2_list)
                    dataset.update(dataset_2)

                # The pool can run dry before the schedule does, and this loop only advances on a
                # DISTINCT pick (`i = len(chosen_set)`) -- so without this it spins forever rather
                # than under-delivering. Its sibling choosing_talents has always had the equivalent
                # break; this one did not, and the bug was unreachable only because every schedule
                # stopped at 20. It stopped being unreachable the moment picks continued past 20:
                # an occultist 40 is owed 12 implements and only 8 schools exist.
                if len(chosen_set) >= len(set(dataset_list)):
                    break

                # A pinned class option this list offers is taken first; with no pin the draw is
                # exactly what it was.
                chosen = (selection.take_pinned_option(character, [o for o in dataset_list if o not in chosen_set])
                          or random.choice(dataset_list))
                if chosen not in chosen_set:
                    # The k-th distinct pick is gated on levels[k-1]; that IS its level.
                    idx = min(len(chosen_set), len(levels) - 1)
                    _record_choice_level(character, dict_name, chosen, levels[idx])
                    chosen_set.add(chosen)
                    selection.note_class_option(character, chosen)
                i = len(chosen_set)

            if len(chosen_set) <= 0:
                return []

            chosen_dict = chosen_set_append(character, dataset, chosen_set, chosen, dict_name)
            # character.data_dict['class features'] = chosen_dict
            # Adding to the base class features
            if character.data_dict['class features'] == [] or character.data_dict['class features']== {}:
                character.data_dict['class features'] = chosen_dict
            else:
                character.data_dict['class features'].update(chosen_dict)
            record_bucket_owner(character, dict_name, class_entry['name'])
            return chosen_dict






        

      

# End of Generic Class Option Chooser


def get_data_without_prerequisites(character, class_1, dataset_name, level= None, dataset_name_2 = None, dict_name="Talents"):
    class_entry = class_entry_for(character, class_1)
    if class_entry is None:
        return None
    class_level = class_entry['level']

    dataset_no_prereq   = []

    # The schedule owns both the count and the stamp (ticket 01). This used to be
    # floor/ceil(class_level / divisor) here and a SECOND, independent k*divisor in
    # choosing_talents -- which is why a wrong divisor produced a wrong count and a wrong
    # "gained at" level together. The `divisor`/`odd` parameters are GONE rather than ignored:
    # a dead knob that a caller can still turn is how a schedule change silently does nothing.
    levels = levels_for(character, class_1, dict_name, class_level)
    amount = len(levels)

    if amount == 0:
        return None

    # Pulling in normal talents into dataset
    dataset = getattr(character, class_1, {}).get(dataset_name, {})

    # Allowing for special talents to be added (e.g. rogue advanced talents)
    if level != None and class_level >= level:
        dataset.update( getattr(character, class_1, {}).get(dataset_name_2,{}) )

    # Need to loop through choosing talents (which loops through no_prereq_loop -> to properly select class talents)
    chosen_dict = choosing_talents(character, amount, dataset, dict_name, levels, class_name=class_1)
    if chosen_dict is not None:  # None when amount is 0/None or the talent pool was empty
        update_class_features(character, chosen_dict, class_name=class_entry['name'])

    return

def choosing_talents(character, amount, dataset, dict_name = "Talents", levels = None, class_name = None):
    # Choose from a list of talents that are selectable (decied by no_prereq_loop)
    if amount == None or amount == 0:
        return None
    
    character.chooseable_talents = no_prereq_loop(character, dataset)
    # chooseable_talents ACCUMULATES across chooser calls (the feat cross-pollination in
    # feats.py relies on that), so on a multiclass character it still holds other classes'
    # unpicked talents — a rage-power slot must never draw a lingering ninja trick (the
    # description lookup against THIS dataset would miss -> name-only item on the sheet).
    # Restrict picks to this pool's own names; leave the shared list itself untouched.
    dataset_keys = {k.lower() for k in dataset}
    chosen_set = set()
    chosen_dict = None  # stays None if the pool is empty -> caller skips update_class_features

    while len(chosen_set) < amount:
        # The pool can run dry before `amount` is reached at high level (more talent slots
        # than distinct talents). Stop instead of calling random.choice([]) (IndexError) or
        # spinning on duplicates.
        candidates = [t for t in character.chooseable_talents if t in dataset_keys]
        if not candidates:
            break

        # A pinned class option is taken first, as soon as the character qualifies for it.
        chosen = (selection.take_pinned_option(character, [t for t in candidates if t not in chosen_set])
                  or random.choice(candidates))
        if chosen in chosen_set:
            character.chooseable_talents.remove(chosen)  # make progress; never spin
            continue

        # prereq keys like "rogue 2" must name the class GRANTING the talent, not the primary
        prereq_class = class_name if class_name is not None else character.c_class
        even = f"{prereq_class} {2 * (len(chosen_set) + 1)}"
        odd = f"{prereq_class} {2 * len(chosen_set) + 1}"
        character.chooseable.update([even, odd, chosen])

        chosen_set.add(chosen)
        selection.note_class_option(character, chosen)
        # The k-th talent (1-based) is gained at the schedule's k-th level. One source for the
        # count and the stamp, so they cannot disagree (ticket 01 ruling 3).
        k = len(chosen_set)
        _record_choice_level(character, dict_name, chosen, (levels or [])[k - 1])
        # Adjusting the dataset we choose from (+ adding prereqs to character.chooseable)
        character.chooseable.add(chosen.lower())
        character.chooseable_talents.remove(chosen)

        # Adding descriptions to class features name -> turning into dict
        chosen_dict = chosen_set_append(character, dataset, chosen_set, chosen, dict_name)

        # re-run no_prereq_loop everytime a talent is chosen
        character.chooseable_talents = no_prereq_loop(character, dataset)

    return chosen_dict

 
def prereq_part_satisfied(part, satisfied, normalize=None):
    """True if `part` -- one comma-separated prerequisite fragment -- is met by `satisfied`.

    PF1e writes alternatives inline: "half-orc or orc", "base attack bonus +6 or monk level 6th",
    "animal companion or familiar class feature". Splitting prerequisites on commas alone leaves the
    whole phrase as one opaque token, and nothing ever puts that literal string into
    character.chooseable -- so a single disjunctive fragment made the entire feat permanently
    unselectable. Split on " or " and pass when ANY branch is satisfied, which is the semantics the
    rules actually intend.

    A fragment with no " or " yields a single branch, so non-disjunctive gating is unchanged.

    " or " also occurs INSIDE a single requirement -- "a curse that can be lifted only by a quest
    or similar great effort". Splitting those yields two branches that are both nonsense, which is
    harmless: neither matches, so the feat stays unreachable exactly as it was. Detecting the
    difference is not worth the false positives.

    The whole fragment is still tested verbatim first, so a caller that registers a complete
    disjunctive phrase into chooseable -- animal_companions.BOND_PREREQS does exactly that -- keeps
    working without knowing this function exists.

    `normalize` is applied per branch when the caller compares on a canonical key rather than the
    raw string (feat_tax._norm).
    """
    candidates = [part] + part.split(" or ")
    candidates = [c.strip() for c in candidates if c.strip()]
    if normalize is not None:
        candidates = [normalize(c) for c in candidates]
    return any(candidate in satisfied for candidate in candidates)


def text_matches(character, info):
    """The TEXT MATCHER's answer for one option: every comma-separated fragment of its prose
    prerequisite is either waved through by a filter word or present in character.chooseable.

    This is the generator's first prerequisite engine, kept as one function because two things
    still need its answer exactly: the catalogues that have not moved onto typed requirements
    (talent pools, sphere talents), and the shadow comparison that measures the move.
    """
    prerequisites_clean = determine_prerequisite_name(info)

    # Split by comma and strip each part. filter_pattern runs BEFORE the disjunction split in
    # prereq_part_satisfied, so a fragment already treated as auto-satisfied is dropped whole
    # rather than resurrected as two branches.
    parts = [part.strip() for part in prerequisites_clean.split(",") if part.strip()]

    # ONE GOD. A fragment about who is worshipped is answered by the character's own deity BEFORE
    # the filter words are consulted: "worship" is one of them, and it waved "must worship a demon
    # lord" through for everybody. `faith.phrase` is None for every other fragment.
    worship = [faith.phrase(character, part) for part in parts]
    if any(verdict is False for verdict in worship):
        return False

    prereq_parts = [
        part for part, verdict in zip(parts, worship)
        if verdict is None and not character.filter_pattern.search(part)
    ]

    # Every part must be met, but a part with alternatives needs only one of them. This ran in
    # OPTIMIZED MODE ONLY until 2026-09-08, on the reasoning that widening random mode would
    # move the goldens. It does, and it was worth it: measured over data/feats.csv, 163 of the
    # 1,254 prerequisite-bearing rows carry an "A or B" fragment, and every one of them was
    # unreachable for every randomly generated character -- silently, since the data is present
    # and the pool builds without error.
    return not prereq_parts or all(prereq_part_satisfied(part, character.chooseable)
                                   for part in prereq_parts)


def fragment_text_matches(character, fragment):
    """The text matcher's answer for ONE fragment: waved through by a filter word, or present in
    the pool. What an unread leaf of a typed requirement falls back to (see no_prereq_loop)."""
    fragment = str(fragment).lower().strip()
    if not fragment:
        return True
    worship = faith.phrase(character, fragment)      # one god: asked before the filter words
    if worship is not None:
        return worship
    if character.filter_pattern.search(fragment):
        return True
    return prereq_part_satisfied(fragment, character.chooseable)


def no_prereq_loop(character, dataset, catalogue=None):
    """Add to character.chooseable_talents every option of `dataset` the character qualifies for.

    `catalogue='feats'` decides through the TYPED requirement checker
    (utils/class_func/requirements.py) and its generated table: a race, a deity, a class level, an
    alignment, a caster level or a feat is read as what it is, where the text matcher either had
    no word for it (and refused the feat to everyone) or carried a filter word (and granted it to
    everyone). A fragment the table has not read yet keeps the text matcher's answer, fragment by
    fragment, so nothing unread changes. A feat the table has no row for, or whose prose here is
    not the prose the table was read from, is decided by the text matcher whole.

    Every other catalogue is the text matcher, unchanged.
    """
    # Dedupe in a single O(n) pass via a `seen` set seeded from the already-accumulated list,
    # instead of calling remove_duplicates_list on every iteration (which made this O(n^2) and
    # was the main reason generation crawled above level 20). Same append order, same prereq
    # gating, same cross-call accumulation of character.chooseable_talents.
    seen = set(character.chooseable_talents)

    table = facts = unread = standing = None
    if catalogue == 'feats':
        from . import requirements
        table = requirements.feat_table()
        facts = requirements.Facts(character)
        unread = lambda leaf: fragment_text_matches(character, requirements.unread_text(leaf))   # noqa: E731
        # What does not change between one pick and the next, kept on the character: whether the
        # table's row may be used for this feat at all, and whether the character could EVER meet
        # it. A chooser calls this loop again after every pick; without this each call re-read
        # ~1,700 requirement trees and generation took nearly twice as long.
        standing = character.__dict__.setdefault('_requirement_standing', {})

    for name, info in dataset.items():
        name_lower = name.lower()
        if name_lower in character.chooseable or name_lower in seen:
            continue

        if table is None:
            satisfied = text_matches(character, info)
        else:
            state = standing.get(name_lower)
            if state is None:
                row = table.get(name_lower)
                # The table's reading is used only when it was read from THIS prose: a pool may
                # carry a feat of the same name with a prerequisite of its own.
                usable = row is not None and (
                    determine_prerequisite_name({'prerequisites': row.get('text', '')})
                    == determine_prerequisite_name(info))
                state = standing[name_lower] = (
                    'text' if not usable else
                    'typed' if requirements.could_ever(row['req'], facts) else 'never')
            if state == 'never':
                continue
            if state == 'text':
                satisfied = text_matches(character, info)
            else:
                satisfied = requirements.check(table[name_lower]['req'], facts, unread)[0] is requirements.MET
        if satisfied:
            character.chooseable_talents.append(name_lower)
            seen.add(name_lower)

    return character.chooseable_talents

def determine_prerequisite_name(info):
    prerequisites_raw = info.get("prerequisites", "").lower().strip()
    if not prerequisites_raw:
        prerequisites_raw = info.get("prerequisite", "").lower().strip()

    return re.sub(r'\.', '', prerequisites_raw)

def chosen_set_append(character, dataset, chosen_set, chosen, dict_name):
    # chosen names arrive lowercased (no_prereq_loop); dataset keys may not be — a casing
    # mismatch must degrade to the case-insensitive hit, never to a silent empty description
    lower_map = {k.lower(): v for k, v in dataset.items()}
    chosen_dict = {dict_name: {}}
    for chosen in chosen_set:
        chosen_desc = dataset.get(chosen, lower_map.get(str(chosen).lower(), {}))
        chosen_dict[dict_name][chosen] = chosen_desc

    return chosen_dict

def update_class_features(character, chosen_dict, class_name=None):
    if character.data_dict['class features'] == [] or character.data_dict['class features']== {}:
        character.data_dict['class features'] = chosen_dict
    else:
        character.data_dict['class features'].update(chosen_dict)
    if class_name:
        for bucket in chosen_dict:
            record_bucket_owner(character, bucket, class_name)
    return

def generic_class_talent_chooser(character, class_1, dataset_name, dataset_name_2 = None):
    if class_entry_for(character, class_1) is not None:
        dataset = getattr(character, class_1, {}).get(dataset_name, {}).keys()
        choice = random.choice(list(dataset)).get(dataset_name,{})
        description = getattr(character, class_1, {None}).get(dataset_name, {None}).get(choice,{None})
        return choice, description     


def remove_duplicates_list(character, input_list):
    seen = set()
    result = []
    for item in input_list:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result

def generic_multi_chooser(character, class_1, dataset_name):
    class_entry = class_entry_for(character, class_1)
    if class_entry is None:
        return None

    dataset = getattr(character, class_1, {}).get(dataset_name, {})
    dataset_list = []
    level = class_entry['level']

    # The schedule (ticket 01). This chooser's levels do double duty -- they count the picks AND
    # key into the level-banded pool -- so both now come off the same list, and `n2`/`start_level`
    # are gone rather than ignored. NOTE: unlike the other two choosers, this one records no level
    # stamp at all, so mercies, cruelties and ki powers reach the sheet with no "gained at".
    # Left as-is here; it is ticket 04's to rule on.
    levels = levels_for(character, class_1, dataset_name, level)
    chosen_set = set()

    i = 0
    while (i-1) < len(levels):
        if i >= len(levels):
            break
        effective_level = levels[i]

        dataset_list += dataset.get(str(effective_level), [])
        # create weights to pick higher level abilities more:
        list_size = len(dataset_list)
        # exponentially increase weights [1,4,9,16,25 ...]
        weights = [(i + 1) ** 2 for i in range(list_size)]
        chosen = random.choices(dataset_list, weights=weights, k=1)[0]
        chosen_set.add(chosen)

        for condition, item in [('fatigued', 'exhausted'), ('shaken', 'frightened'),
                                ('sickened', 'nauseated'), ('enfeebled', 'restorative'),
                                ('injured', 'amputated')]:
            if condition not in chosen_set:
                chosen_set.discard(item)

        i = len(chosen_set)

    # changing to a list, allows for it to be json serializable -> can export to foundryVTT
    # But, we want descriptions as well -> not just a list/set
    chosen_list = list(chosen_set)
    # for item in chosen_list:
    #     description = dataset.get(item, {}).get('description', '')
    #     print(f"Item: {item}, Description: {description}")
    chosen_dict = chosen_set_muilt_append(character, dataset, chosen_set, chosen_list, dataset_name)

    # chosen_dict = {dataset_name: list(chosen_set)}
    if character.data_dict['class features'] == [] or character.data_dict['class features']== {}:
        character.data_dict['class features'] = chosen_dict
    else:
        character.data_dict['class features'].update(chosen_dict)
    record_bucket_owner(character, dataset_name, class_entry['name'])
    return chosen_dict


def chosen_set_muilt_append(character, dataset, chosen_set, chosen, dataset_name):
    chosen_dict = {dataset_name: {}}
    for chosen in chosen_set:
        chosen_desc = get_description(character, chosen, dataset)
        # Store with benefit -> allows to act as an object in foundryVTT
        chosen_dict[dataset_name][chosen] = {"benefit": chosen_desc}

    return chosen_dict  

def get_description(character, key, dataset):
    for level_data in dataset.values():
        if key in level_data:
            return level_data[key]
    return None 



# Prerequisite fragments the generator does not model and therefore treats as auto-satisfied.
# Module-level so the analysis scripts gate on the same list the runtime does instead of copying it.
FILTER_WORDS = ["ranks", "worship", "craft", "profession", "rank",
                "ability to", "skill", "cast", "proficiency", "member",
                "combat expertise", "power attack", "piranha strike",
                "attuned"]


def no_prereq_prep(character):
        # Compile regex pattern once
    character.filter_pattern = re.compile(r'|'.join(map(re.escape, FILTER_WORDS)))
    return []