"""Read every feat's prose prerequisite into a typed requirement tree.

    C:\\Python310\\python.exe Backend/scripts/build/build_requirements.py
    C:\\Python310\\python.exe Backend/scripts/build/build_requirements.py --worklist 60
    C:\\Python310\\python.exe Backend/scripts/build/build_requirements.py --check

Also writes `docs/classes_not_in_generator.md` (GENERATED): every class a requirement asks for
levels in, and every class feature it names, that the generator has no data for -- with the feats
each would unlock. It is a list to DECIDE from, not a to-do list: leaving a class out is a valid
answer (ruled 2026-11-18).

Writes `Backend/json/requirements/feats.json` -- GENERATED, never hand-edited:

    {"<feat name, lower-cased>": {"source": "feats.csv" | "Metzofitz_Feats.csv",
                                  "type": "<the row's type>",
                                  "text": "<the prerequisite prose>",
                                  "req":  <tree>}}

The tree's shape and its leaf kinds are `utils/class_func/requirements.py`'s; this file is the only
thing that turns prose into them.

HOW IT READS A PREREQUISITE
---------------------------
1. Split on the commas and semicolons that are not inside parentheses.
2. Read each fragment as ONE leaf if a pattern below matches it exactly.
3. Otherwise split it on " or " and read each branch; if every branch is a leaf the fragment is
   an `any`.
4. "elf, half-elf, or gnome" arrives from step 1 as three fragments, the last starting with "or":
   it and the same-kind fragments before it are folded back into one `any`. The text matcher
   never did this -- it demanded all three, which no character can be.
5. A fragment nothing reads becomes `{"kind": "unparsed", "text": ...}`. That is not a failure of
   this script; it is the worklist. `--worklist N` prints the N most common, because one unread
   phrase ("able to initiate maneuvers") is usually shared by dozens of feats.

HAND-AUTHORED READINGS go in `Backend/json/requirements/requirement_overrides.json`:

    {"fragments": {"<fragment text, lower-cased>": <tree>},     one reading, every feat that says it
     "patterns":  [{"match": "<regex>", "leaf": <tree>, "why": "..."}],   a FAMILY of phrases
     "races":     ["<race name>", ...],                          races the data files do not list
     "classes":   ["<class name>", ...],                         classes the generator cannot make
     "archetype_levels": ["<archetype name>", ...],              "<archetype> level N" phrases
     "feats":     {"<feat name, lower-cased>": <tree>},          a whole feat's requirement
     "families":  {"<tag>": {"gate": <tree>, "why": "...", "except": [...]}},   see below
     "unread":    {"<fragment>": {"category": ..., "note": ...}}}   looked at, and NOT read: why

An exact fragment wins over everything. A pattern is tried last, on a fragment (or one "or"
branch of it) nothing else read; in its leaf, "{fragment}" is the matched text and "{1}", "{2}"
its regex groups. A feat override is for a prerequisite whose commas do not mean "and".

Every reading ends in one of three outcomes (ruled 2026-11-18): a TYPED requirement; a `story`
requirement, which never blocks and whose text goes to the character's biography; or
`outside_model`, something the generator does not build, which is never met and says why.
`docs/requirements_review.md` (GENERATED here) lists every hand-authored reading with the phrases
it caught, the judgement calls first, so they can be checked.

A FAMILY GATE is a requirement the rules put on a whole kind of feat and no row repeats: a
[Psionic] feat is for a psionic character, whatever else it asks. `families` names the tag (one of
the row's `tags`), the tree every row carrying it must ALSO meet, and the feats excepted from it.
It is added in front of the row's own requirement, so the table shows it and every reader of the
table (the checker, chain buying, the prover) sees one tree.

`--check` regenerates in memory and exits 1 if the file on disk differs (the staleness test
`gates/validate_requirements.py` runs).
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, REPO                                                   # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import names                                                   # noqa: E402
from utils.class_func.requirements import ABILITIES, LEAVES, SIZES, leaves, slug     # noqa: E402

OUT = BACKEND / 'json' / 'requirements' / 'feats.json'
MISSING_DOC = REPO / 'docs' / 'classes_not_in_generator.md'
_COUNT_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5}
REVIEW_DOC = REPO / 'docs' / 'requirements_review.md'
# Rules text that leaked into the prerequisite column of the homebrew file: "Special You can take
# this feat multiple times", "Benefit You gain ...". Everything from there on is not a requirement.
_LEAKED_TEXT = re.compile(r'\b(?:benefits?|special|normal)[:,]? (?:you|your|this|these|if|each|once|a character|'
                          r'the following|she|he|when|whenever)\b')
# The same, from the column's FIRST word: then there is no prerequisite in the column at all. The
# feat's real prerequisite was lost when the file was made; nothing here can recover it.
_LOST_PREREQUISITE = re.compile(r'(?:benefits?|normal|effect)\b[:,]? \S|special\b[:,]? (?!attack\b)\S')
# Source-book marks glued to the end of a name by the scrape: "Snap ShotUC", "Eldritch ClawsAPG".
_BOOK_MARK = re.compile(r'(?<=[a-z])(?:uc|apg|um|acg|arg|iswg|isg|isc|uw|ui|oa|mc)$')
# Class features that are bonded creatures: "held" when the character really has the creature
# (animal_companions.BOND_PREREQS), whichever class gave it, so no class "has" them in the data.
_BOND_FEATURES = ('animal companion', 'familiar', 'mount')
# Words that end a phrase shaped like "<something> level 5th" without <something> being a class.
_NOT_A_CLASS = re.compile(r'rank|bonus|caster|character|manifester|initiator|veilweav|spell|\+|maneuver|'
                          r'feat|domain|score|pool|only|higher|^level$|^ml$| or ')
OVERRIDES = BACKEND / 'json' / 'requirements' / 'requirement_overrides.json'
SOURCES = (('data/feats.csv', 'feats.csv'), ('data/Metzofitz_Feats.csv', 'Metzofitz_Feats.csv'))

_ABILITY_WORDS = {'strength': 'str', 'dexterity': 'dex', 'constitution': 'con',
                  'intelligence': 'int', 'wisdom': 'wis', 'charisma': 'cha', **{a: a for a in ABILITIES}}
_ORDINAL = r'(\d+)(?:st|nd|rd|th)?'
_ALIGNMENT_AXIS = {
    'lawful': ('lg', 'ln', 'le'), 'chaotic': ('cg', 'cn', 'ce'),
    'good': ('lg', 'ng', 'cg'), 'evil': ('le', 'ne', 'ce'),
    'neutral': ('ng', 'ln', 'n', 'cn', 'ne'),
}
_ALL_ALIGNMENTS = ('lg', 'ng', 'cg', 'ln', 'n', 'cn', 'le', 'ne', 'ce')
_ALIGNMENT_EXACT = {
    'lawful good': 'lg', 'neutral good': 'ng', 'chaotic good': 'cg', 'lawful neutral': 'ln',
    'true neutral': 'n', 'chaotic neutral': 'cn', 'lawful evil': 'le', 'neutral evil': 'ne',
    'chaotic evil': 'ce',
}
# Class features a prerequisite names as an ABILITY ("ability to channel energy") rather than with
# the words "class feature". Listed, not guessed: "ability to" precedes spellcasting far more often.
_ABILITY_TO_FEATURE = {
    'channel energy': 'channel energy', 'rage': 'rage', 'wild shape': 'wild shape',
    'smite evil': 'smite evil', 'lay on hands': 'lay on hands',
}


def load_json(rel):
    return json.loads((REPO / rel).read_text(encoding='utf-8'))


def read_rows(rel):
    """(name, type, prerequisites) per row. The csv module rather than pandas: this script must run
    under the bare interpreter the other builders use."""
    csv.field_size_limit(10 ** 9)
    with open(REPO / rel, encoding='utf-8', errors='replace', newline='') as handle:
        reader = csv.reader(handle, delimiter='|')
        head = next(reader)
        name_at, type_at, prereq_at = head.index('name'), head.index('type'), head.index('prerequisites')
        for row in reader:
            if len(row) > max(name_at, type_at, prereq_at) and row[name_at].strip():
                yield row[name_at].strip(), row[type_at].strip(), row[prereq_at].strip()


# The 0/1 columns of the feat files that say what KIND of feat a row is. With the tokens of the
# `type` column they become the row's `tags`, which is what "any two critical feats" counts.
_FLAG_COLUMNS = {'teamwork', 'critical', 'grit', 'style', 'performance', 'metaconstruction', 'convergence',
                 'psionic', 'surge', 'technique', 'item_creation', 'conduit', 'gather_power', 'metapsionic',
                 'kineticist', 'akashic', 'confluence', 'shifting', 'metamagic', 'heritage', 'projected_form'}
_TAGS = {}


def feat_tags():
    """{feat name, lower-cased: sorted tags} from both feat files."""
    if not _TAGS:
        csv.field_size_limit(10 ** 9)
        for rel, _source in SOURCES:
            with open(REPO / rel, encoding='utf-8', errors='replace', newline='') as handle:
                reader = csv.reader(handle, delimiter='|')
                head = [column.strip() for column in next(reader)]
                name_at, type_at = head.index('name'), head.index('type')
                flags = [(at, column.lower().replace('_', ' ')) for at, column in enumerate(head)
                         if column.lower() in _FLAG_COLUMNS]
                for row in reader:
                    if len(row) <= max(name_at, type_at) or not row[name_at].strip():
                        continue
                    tags = {token.strip().lower().replace('_', ' ') for token in row[type_at].split(',') if token.strip()}
                    tags |= {tag for at, tag in flags if at < len(row) and row[at].strip() == '1'}
                    _TAGS.setdefault(row[name_at].strip().lower(), sorted(tags))
    return _TAGS


def all_tags():
    return {tag for tags in feat_tags().values() for tag in tags}


def feat_race_names():
    """The race names in feats.csv's own `race_name` column ("Half-Elf, Elf, Gnome")."""
    csv.field_size_limit(10 ** 9)
    names = set()
    with open(REPO / 'data/feats.csv', encoding='utf-8', errors='replace', newline='') as handle:
        reader = csv.reader(handle, delimiter='|')
        head = next(reader)
        at = head.index('race_name')
        for row in reader:
            if len(row) > at:
                for part in re.split(r',| or ', row[at]):
                    part = part.strip().lower()
                    if part and not part.isdigit():
                        names.add(part)
    return names


class Vocabulary:
    """The names a fragment can be: feats, classes, races, deities, skills. Read from the data
    files the generator reads, so a name added there is known here without an edit."""

    def __init__(self, rows, extra_races=(), extra_classes=(), archetype_levels=()):
        self.feats = {name.lower() for name, _type, _text in rows}
        # A prerequisite spells a feat its own way ("point blank shot" for Point-Blank Shot), so
        # feats are matched on alphanumerics and the leaf carries the data's spelling.
        self.feat_spellings = {}
        for name in sorted(self.feats):
            self.feat_spellings.setdefault(slug(name), name)
        # The homebrew file writes a feat's type into its name -- "Angel Technique (Combat,
        # Technique)" -- and prerequisites name it without: index the bare name too.
        # Only a parenthetical that IS a type list: "Weapon Proficiency (packs)" must not make
        # "weapon proficiency" a name, or "Weapon Proficiency (crossbow) or ..." reads as it.
        type_words = {'combat', 'technique', 'style', 'general', 'teamwork', 'feat', 'metamagic', 'psionic',
                      'kineticist', 'akashic', 'critical', 'story'}
        for name in sorted(self.feats):
            tagged = re.fullmatch(r'(.+?)\s*\(([^)]*)\)\s*', name)
            if tagged and {word.strip() for word in tagged.group(2).split(',')} <= type_words:
                self.feat_spellings.setdefault(slug(tagged.group(1)), name)
        class_data = load_json('Backend/json/class_data.json')
        self.classes = {name.lower() for name in class_data}
        self.classes |= {name.lower().replace(' (unchained)', '') for name in class_data}
        # Classes only the homebrew feats name: hand-listed, so "entropist 5th" reads as a class
        # level no character has, and the feat is filed under "class not in the generator".
        self.classes |= {str(name).lower() for name in extra_classes}
        # Archetypes a requirement asks levels in ("dark elementalist 7th"): hand-listed, because
        # several homebrew CLASSES share a name with an archetype (warden, invoker, saboteur).
        self.archetype_levels = {' '.join(str(name).lower().split()) for name in archetype_levels}
        self.class_features = set()
        for entry in class_data.values():
            if isinstance(entry, dict):
                self.class_features |= {str(key).lower().strip() for key in entry}
        # Every race the DATA knows, not only the playable ones: "grippli" must read as a race
        # requirement (unmet by every character until a grippli can be rolled, which is a true and
        # nameable reason) rather than as unread prose. Three sources: the playable table, the
        # race descriptions, and the `race_name` column the feat file itself carries.
        playable = load_json('Backend/json/PlayableRaces.json')
        self.races = {str(name).lower() for group in playable.values() if isinstance(group, dict)
                      for name in group}
        self.races |= {str(name).lower() for name in load_json('Backend/json/races.json')}
        self.races |= feat_race_names()
        # Races only the homebrew feats name (the Cerulean Seas peoples, ...): hand-listed in the
        # overrides, so "nymphite" reads as a race requirement that no playable race meets.
        self.races |= {str(name).lower() for name in extra_races}
        self.race_spellings = {}
        for name in sorted(self.races):
            for spelling in {name, name.replace('-', ' '), name.replace(' ', '-')}:
                self.race_spellings.setdefault(spelling, name)
        self.deities = {}
        for rows_ in load_json('Backend/json/deity.json').values():
            for deity in rows_:
                names = deity.get('Name') or []
                for name in ([names] if isinstance(names, str) else names):
                    self.deities[slug(name)] = (names if isinstance(names, str) else names[0])
        from utils import data
        self.skills = {str(name).lower() for name in getattr(data, 'skills', [])}


def clean(text):
    """Lower-case, footnote marks and the closing full stop dropped, dashes made plain."""
    text = str(text or '').lower().replace('\u2013', '-').replace('\u2014', '-').replace('\u2019', "'")
    text = re.sub(r'[*\u2020\u2021]+', '', text)
    # Asides that are not part of the requirement: "(see Special)", "(see below)", and a book
    # citation with its page, "(Advanced Player's Guide 173)".
    text = re.sub(r'\((?:see [^)]*|[a-z][a-z\' .:-]* \d+)\)', '', text)
    leaked = _LEAKED_TEXT.search(text)
    if leaked:
        text = text[:leaked.start()]
    text = re.sub(r'\s+', ' ', text).strip().rstrip('.,;').strip()
    return '' if text == 'none' else text        # a column that says "None" asks for nothing


def split_top_level(text):
    """Split on , and ; outside parentheses."""
    parts, depth, current = [], 0, []
    for ch in text:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth = max(0, depth - 1)
        if ch in ',;' and depth == 0:
            parts.append(''.join(current))
            current = []
        else:
            current.append(ch)
    parts.append(''.join(current))
    return [part.strip() for part in parts if part.strip()]


# What may stand inside a "not". Each is something the checker can answer for certain, about a
# thing that exists: "not <a class feature nobody has>" would be met by everyone.
_NEGATABLE = ('feat', 'class_feature', 'class_level', 'race', 'archetype')


def _negated(rest, vocab):
    """The tree a "cannot have X or Y" phrase forbids, or None when any part of it is not a feat,
    a class, a race or a class feature the generator knows."""
    read = []
    for part in (piece.strip() for piece in re.split(r' or ', rest)):
        if part in vocab.classes:
            leaf = {'kind': 'class_level', 'class': part, 'min': 1}
        else:
            leaf = read_leaf(part, vocab)
        if not leaf or leaf.get('kind') not in _NEGATABLE:
            return None
        if leaf['kind'] == 'class_feature' and not names.feature_key(leaf['name']):
            return None
        read.append(leaf)
    return read[0] if len(read) == 1 else {'any': read} if read else None


def read_leaf(fragment, vocab):
    """One fragment as one leaf, or None. Patterns are anchored: a fragment is read whole or not
    at all, so prose that merely CONTAINS "level" or "evil" is left for a person."""
    f = fragment

    # "cannot be a druid", "you may not possess the animus class feature", "cannot have high noon
    # or sunset feat": what the character must NOT be or have. First, because the rest of this
    # ladder would read the same words as the thing itself ("...the animus class feature").
    m = (re.fullmatch(r'(?:you )?(?:may not|must not|cannot|can not) (?:possess|have|be) (?:the |an? )?(.+)', f)
         or re.fullmatch(r'(?:you have )?no levels in a class that has the (.+)', f))
    if m:
        inner = _negated(m.group(1).strip(), vocab)
        return {'kind': 'not', 'of': inner, 'text': f} if inner else None

    m = re.fullmatch(r'(' + '|'.join(_ABILITY_WORDS) + r')\.? (\d+)', f)
    if m:
        return {'kind': 'ability', 'ability': _ABILITY_WORDS[m.group(1)], 'min': int(m.group(2))}
    m = re.fullmatch(r'(?:base attack bonus|bab) \+?(\d+)', f)
    if m:
        return {'kind': 'bab', 'min': int(m.group(1))}
    m = re.fullmatch(rf'caster level {_ORDINAL}', f)
    if m:
        return {'kind': 'caster_level', 'min': int(m.group(1))}
    m = (re.fullmatch(rf'character level {_ORDINAL}', f) or re.fullmatch(rf'{_ORDINAL} character level', f)
         or re.fullmatch(rf'{_ORDINAL}[- ]level character', f))
    if m:
        return {'kind': 'character_level', 'min': int(m.group(1))}

    for pattern, name_at, level_at in (
            (rf'(.+?) level {_ORDINAL}', 1, 2), (rf'{_ORDINAL}[- ]level (.+)', 2, 1),
            (rf'{_ORDINAL} (.+?) level', 2, 1), (rf'(.+?) {_ORDINAL}', 1, 2)):
        m = re.fullmatch(pattern, f)
        if m and m.group(name_at).strip() in vocab.classes:
            return {'kind': 'class_level', 'class': m.group(name_at).strip(), 'min': int(m.group(level_at))}
        if m and names.norm(m.group(name_at)) in vocab.archetype_levels:
            # "<archetype> level N": the archetype, and N levels in the class it belongs to.
            archetype = names.norm(m.group(name_at))
            owners = sorted(set(names.archetypes().get(archetype, ())))
            levels = [{'kind': 'class_level', 'class': cls, 'min': int(m.group(level_at))} for cls in owners]
            if levels:
                return {'all': [{'kind': 'archetype', 'name': archetype},
                                levels[0] if len(levels) == 1 else {'any': levels}]}

    # A level with no class named is the character's level.
    m = (re.fullmatch(rf'(?:at )?{_ORDINAL}[- ]level(?: or higher)?', f)
         or re.fullmatch(r'level (\d+)(?: or higher)?', f))
    if m:
        return {'kind': 'character_level', 'min': int(m.group(1))}
    m = re.fullmatch(rf'{_ORDINAL} mythic tier', f) or re.fullmatch(rf'mythic tier {_ORDINAL}', f)
    if m:
        return {'kind': 'mythic_tier', 'min': int(m.group(1))}
    m = re.fullmatch(rf'initiator level {_ORDINAL}', f)
    if m:
        return {'kind': 'initiator_level', 'min': int(m.group(1))}
    # "two mithral current maneuvers known", "one steel serpent stance known", "knowledge of at
    # least one elemental flux maneuver": a count of one discipline's maneuvers or stances.
    m = re.fullmatch(r'(?:knowledge of )?(?:at least )?(' + '|'.join(_COUNT_WORDS) + r'|\d+)(?: or more)? '
                     r'(.+?) (maneuver|stance)s?(?: know[n]?)?', f)
    if m and names.discipline_key(m.group(2)) in names.disciplines():
        leaf = {'kind': 'maneuvers_known', 'discipline': names.disciplines()[names.discipline_key(m.group(2))],
                'min': _COUNT_WORDS.get(m.group(1)) or int(m.group(1))}
        if m.group(3) == 'stance':
            leaf['stance'] = True
        return leaf
    if (re.fullmatch(r'(?:ability|able) to initiate (?:a |at least one )?(?:martial )?maneuvers?', f)
            or f == 'knowledge of at least one maneuver or stance'):
        return {'kind': 'maneuvers_known', 'min': 1}
    if f == 'one stance known':
        return {'kind': 'maneuvers_known', 'min': 1, 'stance': True}
    # "arcane caster level 5th": the caster level, in a class that casts that kind of spell.
    m = re.fullmatch(rf'(arcane|divine) (?:spell)?caster level {_ORDINAL}', f)
    if m:
        return {'all': [{'kind': 'caster_level', 'min': int(m.group(2))},
                        {'kind': 'spellcasting', 'level': 1, 'tradition': m.group(1)}]}
    # "sneak attack +3d6", "channel energy 2d6": the class level at which a class that has the
    # feature reaches it.
    m = re.fullmatch(r'(.+?) \+?(\d+)d\d+', f)
    if m:
        levels = [{'kind': 'class_level', 'class': cls, 'min': level}
                  for cls, level in names.scaled_feature_levels(m.group(1), m.group(2))]
        if levels:
            return levels[0] if len(levels) == 1 else {'any': levels}

    m = (re.fullmatch(rf'(?:ability|able) to cast {_ORDINAL}[- ]level (arcane |divine )?spells', f)
         or re.fullmatch(rf'(?:ability|able) to cast {_ORDINAL}[- ]level (arcane |divine )?spells?', f))
    if m:
        leaf = {'kind': 'spellcasting', 'level': int(m.group(1))}
        if m.group(2):
            leaf['tradition'] = m.group(2).strip()
        return leaf
    m = re.fullmatch(r'(?:ability|able) to cast (arcane|divine) spells', f) or re.fullmatch(r'(arcane|divine) spellcaster', f)
    if m:
        return {'kind': 'spellcasting', 'level': 1, 'tradition': m.group(1)}
    if f in ('ability to cast spells', 'able to cast spells', 'spellcaster'):
        return {'kind': 'spellcasting', 'level': 1}

    m = re.fullmatch(r'(?:ability|able) to (.+)', f)
    if m and m.group(1) in _ABILITY_TO_FEATURE:
        return {'kind': 'class_feature', 'name': _ABILITY_TO_FEATURE[m.group(1)]}
    m = re.fullmatch(r'(.+?) class (?:feature|ability)', f)
    if m:
        # The registry's own key where it knows the name ("rage power" is the barbarian's
        # "rage powers"); the name as written where it does not, so the miss stays visible.
        # "animal companion or mount class feature" names two features, either of which will do.
        options = [part.strip() for part in m.group(1).split(' or ') if part.strip()]
        read = [{'kind': 'class_feature', 'name': names.feature_key(part) or part} for part in options]
        return read[0] if len(read) == 1 else {'any': read}
    m = re.fullmatch(r'(.+?) racial trait', f)
    if m:
        return {'kind': 'race_trait', 'name': names.norm(m.group(1))}
    m = re.fullmatch(rf'manifester level {_ORDINAL}', f)
    if m:
        return {'kind': 'manifester_level', 'min': int(m.group(1))}
    if f in names.CREATURE_TYPES:
        return {'kind': 'creature_type', 'types': [f]}

    m = re.fullmatch(r'(?:worshipp?er of|must worship|worships?) (.+)', f)
    if m and slug(m.group(1)) in vocab.deities:
        return {'kind': 'deity', 'name': vocab.deities[slug(m.group(1))]}

    if f in _ALIGNMENT_EXACT:
        return {'kind': 'alignment', 'allow': [_ALIGNMENT_EXACT[f]]}
    if f in ('lawful', 'chaotic', 'good', 'evil'):               # a bare axis: "Evil."
        return {'kind': 'alignment', 'allow': list(_ALIGNMENT_AXIS[f])}
    m = re.fullmatch(r'(?:any )?(lawful|chaotic|good|evil|neutral)(?: alignment)?', f)
    if m and (f.startswith('any ') or f.endswith(' alignment')):
        return {'kind': 'alignment', 'allow': list(_ALIGNMENT_AXIS[m.group(1)])}
    m = re.fullmatch(r'(?:any )?non-?(lawful|chaotic|good|evil)(?: alignment)?', f)
    if m:
        banned = set(_ALIGNMENT_AXIS[m.group(1)])
        return {'kind': 'alignment', 'allow': [code for code in _ALL_ALIGNMENTS if code not in banned]}

    sizes = '|'.join(SIZES)
    m = re.fullmatch(rf'(?:size )?({sizes})(?: size)?(?: or (larger|smaller))?', f)
    if m and (f.startswith('size ') or ' size' in f or m.group(2)):
        compare = {'larger': 'at_least', 'smaller': 'at_most'}.get(m.group(2), 'exact')
        return {'kind': 'size', 'size': m.group(1), 'compare': compare}

    m = (re.fullmatch(r'(.+?) (\d+) ranks?', f) or re.fullmatch(r'(\d+) ranks? in (.+)', f)
         or re.fullmatch(r'(.+?) \((\d+) ranks?\)', f))
    if m:
        first, second = m.group(1).strip(), m.group(2).strip()
        skill, ranks = (second, first) if first.isdigit() else (first, second)
        # The skill has to be one the generator RANKS, under the generator's own key: this leaf
        # used to take any words in front of "N ranks" ("acrobatics 7 ranks or fly", "base attack
        # bonus +3 or knowledge (martial)") and nothing could ever check them. Several keys mean
        # any one of them will do. A name that resolves to none is not read here: the caller
        # splits it on "or", a hand reading takes it, or it stays unread.
        keys = names.skill_keys(skill)
        rows = [{'kind': 'skill_ranks', 'skill': key, 'min': int(ranks)} for key in keys]
        if len(rows) == 1:
            return rows[0]
        if rows:
            return {'any': rows}
        both = [read_leaf(part.strip(), vocab) for part in re.split(r' and ', f)] if ' and ' in f else []
        if len(both) > 1 and all(both):
            return {'all': both}                     # "X 3 ranks and Y 3 ranks"
        return None

    m = re.fullmatch(r'base (fort|ref|will)\w* save(?: bonus)? \+?(\d+)', f)
    if m:
        return {'kind': 'base_save', 'save': m.group(1), 'min': int(m.group(2))}
    m = re.fullmatch(r'(\d+)\+ years old', f)
    if m:
        return {'kind': 'age', 'min': int(m.group(1))}
    # "speaks Draconic", "must be able to speak X and Y": only a language the generator can give.
    m = re.fullmatch(r'(?:speaks|(?:must be )?able to speak|ability to speak) (.+)', f)
    if m:
        spoken = [part.strip() for part in re.split(r' and |, ', m.group(1)) if part.strip()]
        if spoken and all(part in names.languages() for part in spoken):
            rows = [{'kind': 'language', 'name': part.title()} for part in spoken]
            return rows[0] if len(rows) == 1 else {'all': rows}
    # "able to prepare 5th-level spells", "ability to spontaneously cast divine spells": the way
    # of casting, and how high.
    m = (re.fullmatch(rf'(?:ability|able) to (prepare)(?: and cast)? (?:{_ORDINAL}[- ]level )?(arcane |divine )?spells', f)
         or re.fullmatch(rf'(?:ability|able) to (spontaneously) cast (?:{_ORDINAL}[- ]level )?(arcane |divine )?spells', f))
    if m:
        leaf = {'kind': 'spellcasting', 'level': int(m.group(2) or 1),
                'mode': 'prepared' if m.group(1) == 'prepare' else 'spontaneous'}
        if m.group(3):
            leaf['tradition'] = m.group(3).strip()
        return leaf
    # "any two critical feats", "at least three metamagic feats", "one style feat": a count of
    # the feats of one kind, where the kind is one the feat files themselves mark.
    m = re.fullmatch(r'(?:any |at least )?(?:(an?|' + '|'.join(_COUNT_WORDS) + r'|\d+) )?(?:or more )?(.+?) feats?', f)
    if m and m.group(2) in all_tags() and slug(m.group(2)) not in vocab.feat_spellings:
        count = m.group(1)
        return {'kind': 'feats_of_kind', 'tag': m.group(2),
                'min': 1 if count in (None, 'a', 'an') else _COUNT_WORDS.get(count) or int(count)}

    m = re.fullmatch(r'proficien(?:t|cy) (?:with|in) (.+)', f) or re.fullmatch(r'(.+) proficiency', f)
    # "Kinetic Proficiency" is a FEAT, and is read as one further down. The armor, shield and
    # weapon proficiency feats are the exception: a class grants those without the feat.
    if m and slug(f) in vocab.feat_spellings and not re.search(r'\b(?:armor|shield|weapon) proficiency$', f):
        m = None
    if m:
        # `text` keeps the fragment as written: until proficiencies are read off the character,
        # the caller falls back to the text matcher, which needs the original words.
        return {'kind': 'proficiency', 'with': m.group(1).strip(), 'text': f}

    if f in vocab.race_spellings:
        return {'kind': 'race', 'races': [vocab.race_spellings[f]]}

    if slug(f) in vocab.feat_spellings:
        return {'kind': 'feat', 'name': vocab.feat_spellings[slug(f)]}
    m = re.fullmatch(r'(.+?) \((.+)\)', f)
    if m and slug(m.group(1)) in vocab.feat_spellings:
        # A feat with a chosen parameter: "weapon focus (longsword)". The parameter is kept.
        return {'kind': 'feat', 'name': f'{vocab.feat_spellings[slug(m.group(1))]} ({m.group(2).strip()})'}
    m = re.fullmatch(r'(.+?) feat', f)
    if m and slug(m.group(1)) in vocab.feat_spellings:
        return {'kind': 'feat', 'name': vocab.feat_spellings[slug(m.group(1))]}
    # "delayed bomb alchemist discovery", "kinetic blade wild talent": something the character
    # chose from one of its class's lists. Only a phrase that SAYS which list (a bare name could
    # be anything), and only an option a class file really has.
    if re.search(r' (?:discovery|arcana|wild talent|infusion|rage power|blade skill|talent|ninja trick|'
                 r'combat style|warrior path|method)$', f) and names.option_key(f):
        return {'kind': 'class_option', 'name': names.option_key(f)}
    unmarked = _BOOK_MARK.sub('', f)
    if unmarked != f and slug(unmarked) in vocab.feat_spellings:
        return {'kind': 'feat', 'name': vocab.feat_spellings[slug(unmarked)]}
    # A bare name. Last, so a feat, a race or a class level of the same spelling wins: what is
    # left is asked of the name registry -- "fervor", "shifter shape", "verminous hunter".
    feature = names.feature_key(f)
    if feature:
        return {'kind': 'class_feature', 'name': feature}
    if names.norm(f) in names.archetypes():
        return {'kind': 'archetype', 'name': names.norm(f)}
    return None


def _fill(template, fragment, match):
    """A pattern's leaf with "{fragment}" and "{1}", "{2}" ... filled in from the match."""
    def fill(value):
        if isinstance(value, str):
            value = value.replace('{fragment}', fragment)
            for index, group in enumerate(match.groups(), start=1):
                value = value.replace('{%d}' % index, (group or '').strip())
            return value
        if isinstance(value, list):
            return [fill(item) for item in value]
        if isinstance(value, dict):
            return {key: fill(item) for key, item in value.items()}
        return value
    return fill(template)


def _pattern_hit(fragment, patterns):
    """(rule, filled leaf) for the first hand-authored pattern that matches; (None, None) else."""
    for rule in patterns:
        match = rule['_re'].search(fragment)
        if match:
            return rule, _fill(rule['leaf'], fragment, match)
    return None, None


def read_by_pattern(fragment, patterns):
    """The first hand-authored pattern that matches, as a filled leaf; None when none does. The
    rule remembers what it caught, for the review sheet."""
    rule, leaf = _pattern_hit(fragment, patterns)
    if rule:
        rule['_caught'].append(fragment)
    return leaf


def read_fragment(fragment, vocab, overrides, patterns=()):
    """A fragment as a tree: an exact override, one leaf, an `any` of read branches, a pattern's
    leaf, or unparsed -- in that order, so a hand-written family rule never overrides something
    the reader can already read exactly."""
    if fragment in overrides:
        return overrides[fragment]
    leaf = read_leaf(fragment, vocab)
    if leaf:
        return leaf
    branches = [branch.strip() for branch in re.split(r' or ', fragment) if branch.strip()]
    if len(branches) > 1:
        read, hits = [], []
        for branch in branches:
            leaf = overrides.get(branch) or read_leaf(branch, vocab)
            if not leaf:
                rule, leaf = _pattern_hit(branch, patterns)
                if rule:
                    hits.append((rule, branch))
            read.append(leaf)
        if all(read):
            for rule, branch in hits:          # recorded only when the split reading is the one used
                rule['_caught'].append(branch)
            return {'any': read}
    return read_by_pattern(fragment, patterns) or {'kind': 'unparsed', 'text': fragment}


def read_prerequisite(text, vocab, overrides, patterns=()):
    shown = re.sub(r'\s+', ' ', str(text or '')).strip()
    if _LOST_PREREQUISITE.match(shown.lower()):
        # Rules text where the prerequisite should be. Reading it as "no requirement" would hand
        # the feat to everyone, so it is its own outcome: not granted until the row is repaired.
        return {'kind': 'lost_in_data', 'text': shown[:120]}
    nodes = []
    for fragment in split_top_level(clean(text)):
        trailing = re.fullmatch(r'or (.+)', fragment)
        if trailing and nodes:
            # "A, B, or C": fold C and the same-kind fragments before it into one `any`.
            last = read_fragment(trailing.group(1).strip(), vocab, overrides, patterns)
            kind = last.get('kind')
            group = [last]
            while nodes and kind and kind != 'unparsed' and nodes[-1].get('kind') == kind:
                group.insert(0, nodes.pop())
            if len(group) > 1 and kind == 'race':
                nodes.append({'kind': 'race', 'races': [name for node in group for name in node['races']]})
            elif len(group) > 1:
                nodes.append({'any': group})
            else:
                nodes.append({'kind': 'unparsed', 'text': fragment})
            continue
        nodes.append(read_fragment(fragment, vocab, overrides, patterns))
    # A single-kind `any` of races reads better as one race leaf.
    for index, node in enumerate(nodes):
        if 'any' in node and all(child.get('kind') == 'race' for child in node['any']):
            nodes[index] = {'kind': 'race', 'races': [name for child in node['any'] for name in child['races']]}
    if not nodes:
        return {}
    return nodes[0] if len(nodes) == 1 else {'all': nodes}


def load_overrides():
    """The hand-authored readings, with each pattern compiled and given a list of what it caught."""
    overrides = load_json(OVERRIDES.relative_to(REPO).as_posix()) if OVERRIDES.exists() else {}
    patterns = []
    for rule in overrides.get('patterns') or []:
        patterns.append({**rule, '_re': re.compile(rule['match']), '_caught': []})
    return overrides, patterns


def with_family_gates(key, tags, tree, families):
    """`tree` with the gate of every family the feat belongs to in front of it."""
    for tag, rule in families.items():
        if tag not in tags or key in (rule.get('except') or ()):
            continue
        parts = tree['all'] if isinstance(tree, dict) and 'all' in tree else ([tree] if tree else [])
        if rule['gate'] not in parts:
            tree = {'all': [rule['gate']] + list(parts)}
    return tree


def build(with_patterns=False):
    rows = [(name, kind, text, source) for rel, source in SOURCES for name, kind, text in read_rows(rel)]
    overrides, patterns = load_overrides()
    vocab = Vocabulary([(name, kind, text) for name, kind, text, _source in rows],
                       extra_races=overrides.get('races') or (),
                       extra_classes=overrides.get('classes') or (),
                       archetype_levels=overrides.get('archetype_levels') or ())
    fragment_overrides = {clean(key): value for key, value in (overrides.get('fragments') or {}).items()}
    feat_overrides = {key.lower(): value for key, value in (overrides.get('feats') or {}).items()}
    out = {}
    for name, kind, text, source in rows:
        key = name.lower()
        if key in out:                       # feats.csv is read first and wins a name clash,
            continue                         # as it does in the generator's own pool
        tree = feat_overrides.get(key)
        if tree is None:
            tree = read_prerequisite(text, vocab, fragment_overrides, patterns)
        tags = feat_tags().get(key, [])
        tree = with_family_gates(key, tags, tree, overrides.get('families') or {})
        out[key] = {'source': source, 'type': kind, 'tags': tags, 'text': text, 'req': tree}
    table = dict(sorted(out.items()))
    return (table, overrides, patterns) if with_patterns else table


def write_review(table, overrides, patterns):
    """`docs/requirements_review.md`: every hand-authored reading with what it caught, the
    judgement calls first. Generated so the reading can be checked without reading JSON."""
    order = {'story': 0, 'outside_model': 1}

    def outcome(leaf):
        kind = leaf.get('kind', 'any' if 'any' in leaf else 'all')
        detail = {'story': 'STORY (never blocks; goes to the biography)',
                  'outside_model': f'OUTSIDE THE MODEL: {leaf.get("what", "")} (never met)'}.get(kind)
        return detail or f'typed: `{json.dumps({k: v for k, v in leaf.items()}, ensure_ascii=False)}`'

    used = Counter()
    for row in table.values():
        for leaf in leaves(row['req']):
            used[leaf.get('kind')] += 1
    lines = [
        '# Requirement readings to review',
        '',
        '**Generated** by `Backend/scripts/build/build_requirements.py` from '
        '`Backend/json/requirements/requirement_overrides.json`. Do not edit by hand: change the '
        'overrides file and re-run.',
        '',
        'Every prerequisite phrase ends in one of three outcomes: a typed requirement the generator '
        'checks, a STORY requirement (never blocks; its text is written into the character\'s '
        'biography), or OUTSIDE THE MODEL (something the generator does not build; the feat is not '
        'granted and says why). The story and outside-the-model calls are judgement and come first.',
        '',
        f'In the table today: {used.get("story", 0)} story leaves, {used.get("outside_model", 0)} '
        f'outside-the-model leaves, {used.get("unparsed", 0)} phrases still unread.',
        '',
        '## Families (pattern rules)',
        '',
    ]
    for rule in sorted(patterns, key=lambda r: (order.get(r['leaf'].get('kind'), 2), -len(r['_caught']))):
        caught = Counter(rule['_caught'])
        lines += [f'### {outcome(rule["leaf"])}', '',
                  f'Rule: `{rule["match"]}` — {rule.get("why", "")}', '',
                  f'Caught {len(caught)} distinct phrase(s), {sum(caught.values())} use(s):', '']
        lines += [f'- {text} ({count})' for text, count in caught.most_common(60)]
        if len(caught) > 60:
            lines.append(f'- … and {len(caught) - 60} more')
        lines.append('')
    races = sorted(overrides.get('races') or [])
    if races:
        lines += ['## Names read as races the generator cannot roll', '',
                  'A feat that asks for one of these is filed under "race not playable". If a name here is '
                  'not a race, remove it from `races` in the overrides file.', '', ', '.join(races), '']
    # Phrases a person looked at and deliberately did not read, by what each is waiting for.
    still_unread = Counter(leaf['text'] for row in table.values() for leaf in leaves(row['req'])
                           if leaf['kind'] == 'unparsed')
    waiting = {text: note for text, note in (overrides.get('unread') or {}).items() if text in still_unread}
    if still_unread:
        labels = {
            'spell': 'needs a named spell or power (waits for a typed "can cast" requirement)',
            'class_option': 'needs a chosen class option: a talent, discovery, wild talent, blade skill',
            'feat_type': 'needs any feat of a kind ("any item creation feat")',
            'descriptor_count': 'needs a count of abilities with a descriptor',
            'weapon_choice': 'depends on which weapon a feat was taken for, which is not recorded',
            'negative': 'must NOT have something',
            'garbled': 'not a readable prerequisite (split sentence, scrape damage, rules text)',
            'other': 'other',
        }
        by_category = {}
        for text, note in waiting.items():
            by_category.setdefault(note.get('category', 'other'), []).append((text, note.get('note', '')))
        unlooked = sorted(set(still_unread) - set(waiting))
        lines += ['## Still unread', '',
                  f'{sum(still_unread.values())} uses of {len(still_unread)} phrases keep the old text '
                  'matcher\'s answer until they are read. Looked at and left on purpose:', '']
        for category in labels:
            rows = sorted(by_category.get(category, []))
            if rows:
                lines += [f'### {labels[category]} ({len(rows)})', '']
                lines += [f'- {text} — {note}' if note else f'- {text}' for text, note in rows]
                lines.append('')
        if unlooked:
            lines += [f'### Not looked at yet ({len(unlooked)})', '']
            lines += [f'- {text}' for text in unlooked[:80]]
            if len(unlooked) > 80:
                lines.append(f'- … and {len(unlooked) - 80} more')
            lines.append('')
    fragments = overrides.get('fragments') or {}
    if fragments:
        lines += ['## Single phrases', '', '| Phrase | Read as |', '|---|---|']
        lines += [f'| {text} | {outcome(leaf)} |'
                  for text, leaf in sorted(fragments.items(), key=lambda kv: (order.get(kv[1].get('kind'), 2), kv[0]))]
        lines.append('')
    whole = overrides.get('feats') or {}
    if whole:
        def told(tree):
            parts = [outcome(leaf) for leaf in leaves(tree)]
            joiner = ' OR ' if 'any' in tree else ' AND '
            return joiner.join(parts) if len(parts) < 5 else joiner.join(parts[:4]) + f' … (+{len(parts) - 4})'
        lines += ['## Whole feats', '',
                  'A feat here has its whole prerequisite read by hand, because its commas do not mean '
                  '"and" or its phrases only make sense together. Nested and / or is flattened in this '
                  'table; the overrides file has the exact tree.', '',
                  '| Feat | Prerequisite as written | Read as |', '|---|---|---|']
        for name in sorted(whole):
            written = re.sub(r'\s+', ' ', table.get(name, {}).get('text', '')).replace('|', '/')[:150]
            lines.append(f'| {name} | {written} | {told(whole[name])} |')
        lines.append('')
    REVIEW_DOC.write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def class_like(fragment, class_names):
    """The class-shaped name in an unread "<name> level N" / "Nth-level <name>" / "<name> Nth"
    fragment, or None. A name that IS a class was read as a class level and never gets here."""
    text = re.sub(r'^or ', '', fragment)
    for pattern, at in ((rf'(.+?) level {_ORDINAL}', 1), (rf'{_ORDINAL}[- ]level (.+)', 2), (rf'(.+?) {_ORDINAL}', 1)):
        m = re.fullmatch(pattern, text)
        if m:
            name = m.group(at).strip()
            if name and name not in class_names and len(name.split()) <= 3 and not _NOT_A_CLASS.search(name):
                return name
    return None


def missing_classes(table):
    """({class-like name: feats}, {class feature nobody has: feats}) across the whole table."""
    class_data = load_json('Backend/json/class_data.json')
    class_names = {name.lower() for name in class_data} | {name.lower().replace(' (unchained)', '') for name in class_data}
    wanted_levels, wanted_features = {}, {}
    for feat, row in table.items():
        for leaf in leaves(row['req']):
            if leaf['kind'] == 'unparsed':
                name = class_like(leaf['text'], class_names)
                if name:
                    wanted_levels.setdefault(name, set()).add(feat)
            elif leaf['kind'] == 'class_level' and names.base_class(leaf['class']) not in class_names:
                wanted_levels.setdefault(leaf['class'], set()).add(feat)   # hand-listed as a class
            elif leaf['kind'] == 'class_feature':
                name = names.norm(leaf['name'])
                if not names.feature_key(name) and name not in _BOND_FEATURES:
                    wanted_features.setdefault(name, set()).add(feat)
    return wanted_levels, wanted_features


def write_missing_classes(table):
    wanted_levels, wanted_features = missing_classes(table)
    archetypes = names.archetypes()

    def what(name):
        if names.norm(name) in archetypes:
            owners = ', '.join(sorted(set(archetypes[names.norm(name)])))
            return f'an ARCHETYPE in the data ({owners}); the phrase needs reading, not a new class'
        return 'not in the data'

    def rows(found):
        return sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0]))

    feats_behind_levels = set().union(*wanted_levels.values()) if wanted_levels else set()
    feats_behind_features = set().union(*wanted_features.values()) if wanted_features else set()
    lines = [
        '# Classes and class features the generator has no data for',
        '',
        '**Generated** by `Backend/scripts/build/build_requirements.py` from the prerequisites of both '
        'feat files. Do not edit by hand.',
        '',
        'This is a list to decide from, not a to-do list. Each row is something a feat asks for that the '
        'generator cannot give any character today. Adding the class would make its feats reachable; '
        'leaving it out is a valid answer, and the feats then stay unreachable with that named reason.',
        '',
        f'- {len(wanted_levels)} class-like names are asked for by level, behind {len(feats_behind_levels)} feats.',
        f'- {len(wanted_features)} class features are named that no class or archetype in the data has, '
        f'behind {len(feats_behind_features)} feats.',
        '',
        '## Asked for by level',
        '',
        '| Name | What it is | Feats | Which |',
        '|---|---|---:|---|',
    ]
    lines += [f'| {name} | {what(name)} | {len(feats)} | {", ".join(sorted(feats)[:4])}{" ..." if len(feats) > 4 else ""} |'
              for name, feats in rows(wanted_levels)]
    lost = sorted(name for name, row in table.items()
                  if any(leaf['kind'] == 'lost_in_data' for leaf in leaves(row['req'])))
    lines += ['', '## Not classes: rows whose prerequisite was lost', '',
              f'{len(lost)} rows of the homebrew feat file hold rules text ("Benefit: you gain ...") where '
              'the prerequisite should be. The generator does not grant them until the row is repaired '
              'from the source library:', '', ', '.join(lost)]
    lines += ['', '## Class features nobody has', '',
              'A feature here belongs to a class the generator cannot make, or to a class whose data does '
              'not list it under that name. The second kind is a data fix, not a new class.',
              '', '| Class feature | Feats | Which |', '|---|---:|---|']
    lines += [f'| {name} | {len(feats)} | {", ".join(sorted(feats)[:4])}{" ..." if len(feats) > 4 else ""} |'
              for name, feats in rows(wanted_features)]
    lines.append('')
    MISSING_DOC.write_text('\n'.join(lines), encoding='utf-8', newline='\n')
    return len(wanted_levels), len(wanted_features)


def render(table):
    return json.dumps(table, indent=1, ensure_ascii=False) + '\n'


def report(table, worklist):
    kinds, unread, fully = Counter(), Counter(), 0
    with_prereq = 0
    for row in table.values():
        found = list(leaves(row['req']))
        if found:
            with_prereq += 1
        kinds.update(leaf['kind'] for leaf in found)
        misses = [leaf['text'] for leaf in found if leaf['kind'] == 'unparsed']
        unread.update(misses)
        if found and not misses:
            fully += 1
    print(f'{len(table)} feats, {with_prereq} with a prerequisite; {fully} read in full, '
          f'{with_prereq - fully} with at least one unread fragment')
    print('leaves:', ', '.join(f'{kind} {count}' for kind, count in kinds.most_common()))
    print(f'{sum(unread.values())} unread fragments, {len(unread)} distinct')
    if worklist:
        print(f'\nthe {worklist} most common unread fragments:')
        for text, count in unread.most_common(worklist):
            print(f'  {count:4}  {text}')
    stray = set(kinds) - set(LEAVES)
    if stray:
        print(f'ERROR: leaf kinds the engine does not know: {sorted(stray)}')
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--worklist', type=int, default=0, help='print the N most common unread fragments')
    parser.add_argument('--check', action='store_true', help='exit 1 if the file on disk is stale')
    args = parser.parse_args()
    table, overrides, patterns = build(with_patterns=True)
    text = render(table)
    if args.check:
        current = OUT.read_text(encoding='utf-8') if OUT.exists() else ''
        if current != text:
            print(f'{OUT.relative_to(REPO)} is stale -- re-run build_requirements.py')
            return 1
        print(f'{OUT.relative_to(REPO)} is up to date')
        return 0
    status = report(table, args.worklist)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding='utf-8', newline='\n')
    by_level, by_feature = write_missing_classes(table)
    write_review(table, overrides, patterns)
    print(f'\nwrote {OUT.relative_to(REPO)}')
    print(f'wrote {REVIEW_DOC.relative_to(REPO)}')
    print(f'wrote {MISSING_DOC.relative_to(REPO)} ({by_level} class-like names, {by_feature} class features)')
    return status


if __name__ == '__main__':
    sys.exit(main())
