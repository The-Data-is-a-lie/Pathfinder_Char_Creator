"""One god: what a character worships, and whether a pick belongs to that god.

THE RULE (ruled with Daniel 2026-12-07, from the playtest notes: "assume only one god can ever be
expressed"). A character has one deity, ``character.deity_choice``. Nothing it is given may name
another: not a feat, not a trait, not a warpriest's blessing, not any other pick whose prerequisite
says who must be worshipped. The report that prompted it was a character who picked one deity and
came out with feats and abilities for three or four.

Feats that name a deity outright were already held to it by the typed requirement checker
(``requirements`` leaf ``deity``). What still got through, and why this module exists:

  * TRAITS. ``data/traits.csv`` has a ``requirement_faith`` column the selector never read (the
    condition was commented out), so about a hundred faith traits were dealt to anybody. The column
    does not hold the god's name: it holds the god's PORTFOLIO as Archive of Nethys prints it --
    "Sun, redemption, honesty, healing" is Sarenrae -- so a trait is matched to a deity by
    comparing that list to ``deity.json``'s ``Portfolio``, or to the name where the column does
    give one ("Asmodeus").
  * PROSE PREREQUISITES. "Must worship a demon lord", "worshiper of a good deity", "worshiper of
    the Fire God": phrases the requirement builder could not type. An unread phrase falls back to
    the old text matcher, whose filter word "worship" waved every one of them through.
  * BLESSINGS. A warpriest's blessings were drawn from all 42, whoever it served. They come from
    the deity's domains, as a cleric's domains always have.

ONE GATE, three questions, all answered from the same record of the character's god:

    serves(character, faith)        a trait's ``requirement_faith``
    phrase(character, fragment)     one fragment of a prose prerequisite
    grants_blessing(character, n)   a warpriest blessing by name

``gates/validate_one_deity.py`` sweeps generated characters and fails on a second god anywhere.

WHAT THIS DOES NOT DECIDE. A philosophy is not a god: "follower of the Green Faith" and "must
worship nature" stay story requirements (``phrase`` answers None, "not mine"). A kind of god the
deity table cannot vouch for -- an empyreal lord, a demon lord -- is answered False: the table has
no such column, and a pick that cannot be shown to be the character's own god is a second god.

Pure but for reading ``character.deity_choice`` and ``character.deity`` (the deity table, keyed by
alignment, which is the only place a deity's alignment is written down).
"""
import re

_ALIGNMENT_CODES = {
    'lawful good': 'lg', 'neutral good': 'ng', 'chaotic good': 'cg',
    'lawful neutral': 'ln', 'true neutral': 'n', 'neutral': 'n', 'chaotic neutral': 'cn',
    'lawful evil': 'le', 'neutral evil': 'ne', 'chaotic evil': 'ce',
}


def key(value):
    """Alphanumerics only, lower-cased: the match key ``util.slug`` and ``requirements.slug`` give."""
    return re.sub(r'[^a-z0-9]+', '', str(value or '').lower())


def _listed(value):
    return [value] if isinstance(value, str) else list(value or [])


def own_deity(character):
    """The character's deity row (``Name``, ``Portfolio``, ``Domains``, ...), or None."""
    chosen = getattr(character, 'deity_choice', None)
    return chosen if isinstance(chosen, dict) else None


def names(character):
    """Every spelling of the character's deity, as match keys. Empty when it has none."""
    deity = own_deity(character)
    return {key(name) for name in _listed(deity.get('Name'))} - {''} if deity else set()


def portfolio(character):
    """The deity's areas of concern, as match keys."""
    deity = own_deity(character)
    return frozenset(key(part) for part in _listed(deity.get('Portfolio'))) - {''} if deity else frozenset()


def domains(character):
    """The deity's domains, as match keys."""
    deity = own_deity(character)
    return {key(name) for name in _listed(deity.get('Domains'))} - {''} if deity else set()


def alignment(character):
    """The DEITY's alignment code ('lg' ... 'ce'), or '' when the table does not say.

    Read off the deity table's alignment keys, not off the character: a named deity is kept even
    when the character's alignment does not fit it (``alignment_and_deity.randomize_deity``).
    """
    mine = names(character)
    table = getattr(character, 'deity', None)
    if not mine or table is None:
        return ''
    try:
        groups = list(table.items())
    except AttributeError:
        return ''
    for group, rows in groups:
        code = _ALIGNMENT_CODES.get(str(group).lower().strip())
        if not code:
            continue                         # the table's "All" list repeats rows from the others
        for row in rows or []:
            if mine & {key(name) for name in _listed(row.get('Name'))}:
                return code
    return ''


def serves(character, faith):
    """Whether a trait's ``requirement_faith`` is the character's own deity.

    The column is either the deity's name or its portfolio list. Anything else -- another god, a
    kind of god ("Any elven deity", "Demon Lords"), a faith the table does not hold -- is not.
    """
    tokens = frozenset(key(part) for part in str(faith or '').split(',')) - {''}
    if not tokens:
        return True
    if tokens == portfolio(character):
        return True
    return key(faith) in names(character)


# "Worshiper of Calistria", "must worship a demon lord", "patron deity Zon-Kuthon". The longer
# spellings first, so "worshiper of" is not read as "worship" + "er of ...".
_WORSHIP = re.compile(
    r"(?:worshipp?ers? of|must worship|worships?|devotee of|follower of|patron deity(?: is| of)?)\s+(.+)")
# "a good deity", "an evil god": a kind of god the table CAN vouch for, through its alignment keys.
_ALIGNED = re.compile(r"(?:a|an|any)\s+(good|evil|lawful|chaotic|neutral)(?:[- ]aligned)?\s+(?:deity|god|goddess)")
_ANY_DEITY = frozenset({'a deity', 'any deity', 'a patron deity', 'a god', 'a god or goddess'})
# Philosophies, not gods: these stay story requirements (see the module docstring).
_NOT_A_GOD = frozenset({'nature', 'the green faith'})

_AXIS = {
    'good': lambda code: code.endswith('g'),
    'evil': lambda code: code.endswith('e'),
    'lawful': lambda code: code.startswith('l'),
    'chaotic': lambda code: code.startswith('c'),
    'neutral': lambda code: 'n' in code,
}


def reads(fragment):
    """Whether ``phrase`` has an answer for this fragment at all -- True or False, not None.

    What ``gates/validate_one_deity.py`` asks of every unread worship prerequisite: one this does
    not read falls back to the text matcher's filter word and is granted to everybody.
    """
    found = _WORSHIP.search(str(fragment or '').lower().strip().rstrip('.'))
    return bool(found) and found.group(1).strip() not in _NOT_A_GOD


def phrase(character, fragment):
    """One fragment of a prose prerequisite, asked "is this the character's own god?".

    Returns None when the fragment is not about who is worshipped (the caller carries on as it
    did), True when it is and the character's deity satisfies it, False when it names anyone or
    anything else.
    """
    found = _WORSHIP.search(str(fragment or '').lower().strip().rstrip('.'))
    if not found:
        return None
    target = found.group(1).strip()
    if target in _NOT_A_GOD:
        return None
    if target in _ANY_DEITY:
        return bool(names(character))
    aligned = _ALIGNED.fullmatch(target)
    if aligned:
        code = alignment(character)
        return bool(code) and _AXIS[aligned.group(1)](code)
    return key(target) in names(character)


def grants_blessing(character, blessing):
    """Whether a warpriest blessing ("Fire Blessing") is one of the deity's domains."""
    return key(re.sub(r'\bblessing\b', '', str(blessing or ''), flags=re.I)) in domains(character)
