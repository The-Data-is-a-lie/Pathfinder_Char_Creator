import random
from utils import data

# Spellings a client sends that are not the table's own key. Both in-repo clients offer True
# Neutral as "N" (the code every Pathfinder book prints); `data.alignments` keys it "TN". Without
# this the one alignment a user could not pick was Neutral: it rolled a random one, silently.
_ALIGNMENT_ALIASES = {'N': 'TN'}


def choose_alignment(self, alignments, alignment_input):
    """Resolve a requested alignment code, or roll one. A code that names no alignment is rolled
    AND reported (``selection.unmet``); the literal "random" sentinels are not a miss."""
    from utils.util import slug, _RANDOM_SENTINELS
    from utils.class_func.selection import unmet

    alignment_data = getattr(data,alignments)
    code = str(alignment_input if alignment_input is not None else '').strip().upper()
    code = _ALIGNMENT_ALIASES.get(code, code)
    self.alignment = alignment_data.get(code, None)
    print()

    if self.alignment is None:
        if slug(alignment_input) not in _RANDOM_SENTINELS:
            unmet(self, f'alignment: {alignment_input}',
                  'not an alignment code (CG CN CE NG N NE LG LN LE); one was rolled')
        random_alignment_code = random.choice(list(alignment_data.keys()))
        self.alignment = alignment_data[random_alignment_code].lower()
        mini_alignment = random_alignment_code.lower()
    else:
        self.alignment = self.alignment.lower()
        mini_alignment = code.lower()

    return self.alignment, mini_alignment.lower()

def _region_affinity_deity(deity_pool, region):
    """Pick a region-appropriate deity from `deity_pool` (the alignment-valid list) when the
    character's homeland has a documented faith affinity (data.region_deity_affinity), else None.
    Biases ~70% toward canon so setting flavor shows through without making every NPC predictable;
    returns None (so the caller's normal random choice runs) when the region has no affinity or none
    of its faiths are valid for the rolled alignment."""
    region_key = str(region or "").strip().lower()
    faiths = getattr(data, "region_deity_affinity", {}).get(region_key)
    if not faiths:
        return None
    wanted = {f.strip().lower() for f in faiths}
    matches = [d for d in deity_pool
               if any(str(n).strip().lower() in wanted for n in d.get("Name", []))]
    if matches and random.random() < 0.70:
        return random.choice(matches)
    return None


def find_deity(table, wanted):
    """The deity row a client's spelling names, across every alignment, or None.

    Matched on ``util.slug`` (alphanumerics, lower-cased) against every alias in the row's ``Name``
    list -- the same forgiving key races and regions resolve through. The match used to be exact
    list membership, so "cayden cailean", "Zon Kuthon" or any spelling that was not byte-for-byte
    the data's own fell through to a random deity with nothing said.
    """
    from utils.util import slug
    key = slug(wanted) if isinstance(wanted, str) else ''
    if not key:
        return None
    for deity_list in table.values():
        for deity in deity_list:
            names = deity.get("Name", [])
            if isinstance(names, str):
                names = [names]
            if any(slug(name) == key for name in names):
                return deity
    return None


def randomize_deity(self, random_flag=True, deity_choice=None):
    """Set and return ``self.deity_choice``: the requested deity when one is named, else a roll.

    A NAMED DEITY IS KEPT EVEN WHEN THE ALIGNMENT DOES NOT FIT -- a pick is a pick. A name that
    matches no deity is rolled for the alignment (region-biased, as an unpicked deity is) AND
    reported through ``selection.unmet``, so the client can say which pick was not honoured.

    The draw order is unchanged on purpose (the seeded goldens depend on it): ``random_flag`` draws
    once up front, and the unmatched branch then draws the region-biased result that is kept.
    """
    from utils.util import slug, _RANDOM_SENTINELS
    from utils.class_func.selection import unmet

    if random_flag:
        self.deity_choice = random.choice(self.deity[self.alignment])

    found = find_deity(self.deity, deity_choice)
    if found is None:
        if isinstance(deity_choice, str) and slug(deity_choice) not in _RANDOM_SENTINELS:
            unmet(self, f'deity: {deity_choice}',
                  'no deity by that name; one was rolled for the alignment')
        pool = self.deity[self.alignment]
        self.deity_choice = (_region_affinity_deity(pool, getattr(self, "region", None))
                             or random.choice(pool))
    else:
        self.deity_choice = found

    return self.deity_choice
