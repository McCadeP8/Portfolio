"""Conference tournament formats for the 2027 season.

Each format lists, from the first round on, how many seeds enter in that round (`tiers`, lowest seeds
first). So the SEC's [8, 4, 4] means seeds 9-16 play the first round, 5-8 enter the second round
and 1-4 enter the quarterfinals. A stepladder like the Sun Belt's is just a longer list.

Pairing in every round is best slot vs worst slot. In a fixed bracket a winner keeps the better slot
of its game (so 1 meets the 8/9 winner), which reproduces the printed brackets. With `reseed` the
actual seeds left are re-paired each round, best vs worst.

`campus` = how many opening rounds are on the higher seed's floor (home edge); the rest are neutral.

Sources: each conference's 2026 tournament (Wikipedia pages for the 2026 tournaments, March 2026),
moved onto the 2027 membership. `est` marks a conference whose 2027 format has not been announced or
whose membership changed enough that the 2026 bracket can't be reused as is; those follow the
conference's 2026 shape scaled to its new size.
"""

from __future__ import annotations

FORMATS: dict[str, dict] = {
    "A-10":         {"tiers": [4, 6, 4], "site": "PPG Paints Arena, Pittsburgh"},
    "ACC":          {"tiers": [6, 5, 4], "site": "Spectrum Center, Charlotte", "note": "Top 15 of 18 qualify"},
    "America East": {"tiers": [8], "campus": 3, "reseed": True, "site": "Campus sites (higher seed hosts)", "note": "Top 8 of 9 qualify"},
    "American":     {"tiers": [4, 2, 2, 2], "site": "Legacy Arena, Birmingham", "note": "Top 10 qualify; stepladder byes"},
    "ASUN":         {"tiers": [8], "site": "VyStar Veterans Memorial Arena, Jacksonville", "est": True},
    "Big 12":       {"tiers": [8, 4, 4], "site": "T-Mobile Center, Kansas City"},
    "Big East":     {"tiers": [6, 5], "site": "Madison Square Garden, New York"},
    "Big Sky":      {"tiers": [6, 5], "site": "Idaho Central Arena, Boise", "est": True},
    "Big South":    {"tiers": [2, 7], "site": "Freedom Hall, Johnson City"},
    "Big Ten":      {"tiers": [4, 6, 4, 4], "site": "United Center, Chicago"},
    "Big West":     {"tiers": [4, 2, 2], "site": "Lee's Family Forum, Henderson", "note": "Top 8 qualify; 1-2 skip to the semis"},
    "C-USA":        {"tiers": [4, 6], "site": "Von Braun Center, Huntsville"},
    "CAA":          {"tiers": [2, 7, 4], "site": "CareFirst Arena, Washington"},
    "Horizon":      {"tiers": [8, 4], "campus": 2, "reseed": True, "site": "Campus early rounds, then Indianapolis", "est": True},
    "Ivy":          {"tiers": [4], "site": "Ivy Madness", "note": "Top 4 qualify"},
    "MAC":          {"tiers": [8], "site": "Rocket Arena, Cleveland", "note": "Top 8 qualify"},
    "MEAC":         {"tiers": [8], "site": "Norfolk Scope, Norfolk"},
    "MVC":          {"tiers": [6, 5], "site": "Enterprise Center, St. Louis"},
    "Metro":        {"tiers": [4, 6], "site": "Boardwalk Hall, Atlantic City", "note": "Top 10 qualify"},
    "Mountain West": {"tiers": [4, 6], "site": "Thomas & Mack Center, Las Vegas", "est": True},
    "NEC":          {"tiers": [8], "campus": 3, "reseed": True, "site": "Campus sites (higher seed hosts)", "note": "Top 8 qualify"},
    "OVC":          {"tiers": [4, 2, 2], "site": "Ford Center, Evansville", "note": "Top 8 qualify; 1-2 skip to the semis"},
    "Pac-12":       {"tiers": [2, 7], "site": "Not yet announced", "est": True},
    "Patriot":      {"tiers": [4, 6], "campus": 4, "site": "Campus sites (higher seed hosts), every round"},
    "SEC":          {"tiers": [8, 4, 4], "site": "Bridgestone Arena, Nashville"},
    "SoCon":        {"tiers": [6, 5], "site": "Harrah's Cherokee Center, Asheville", "est": True},
    "Southland":    {"tiers": [4, 2, 2], "site": "Townsley Law Arena, Lake Charles", "note": "Top 8 qualify; 1-2 skip to the semis"},
    "SWAC":         {"tiers": [8, 4], "site": "Gateway Center Arena, College Park", "est": True},
    "Summit":       {"tiers": [8], "site": "Denny Sanford Premier Center, Sioux Falls"},
    "Sun Belt":     {"tiers": [4, 2, 2, 2, 2, 2], "site": "Pensacola Bay Center, Pensacola", "note": "Six-round stepladder"},
    "UAC":          {"tiers": [2, 3, 2, 2], "site": "Not yet announced", "est": True},
    "WCC":          {"tiers": [4, 2, 2, 2], "site": "Orleans Arena, Las Vegas", "note": "Stepladder byes", "est": True},
}


def fmt(conf: str, n_teams: int) -> dict:
    """Format for a conference, falling back to a plain top-8 bracket for anything unknown."""
    f = dict(FORMATS.get(conf) or {"tiers": [min(8, n_teams)], "site": "", "est": True})
    f.setdefault("campus", 0)
    f.setdefault("reseed", False)
    f["n"] = sum(f["tiers"])
    if f["n"] > n_teams:
        raise ValueError(f"{conf}: format takes {f['n']} teams, conference has {n_teams}")
    return f


def rounds(tiers: list[int]) -> list[dict]:
    """Chalk structure: per round, the entering seeds and the slot pairings (slot = best seed that can be there)."""
    n = sum(tiers)
    hi = n
    alive: list[int] = []
    out = []
    i = 0
    while i < len(tiers) or len(alive) > 1:
        ent = list(range(hi - tiers[i] + 1, hi + 1)) if i < len(tiers) else []
        if i < len(tiers):
            hi -= tiers[i]
        slots = sorted(alive + ent)
        m = len(slots)
        if m % 2:
            raise ValueError(f"odd round in {tiers}")
        games = [(slots[j], slots[m - 1 - j]) for j in range(m // 2)]
        out.append({"enter": ent, "games": games})
        alive = [a for a, _ in games]
        i += 1
    return out


if __name__ == "__main__":
    for c, f in FORMATS.items():
        rs = rounds(f["tiers"])
        print(f"{c:14s} n={sum(f['tiers']):2d} rounds={len(rs)}  first={rs[0]['games']}")
