"""Playoff and last-place brackets: round labelling, assembly, and HTML rendering."""

from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd

BRACKETS_FILE = Path("yahoo") / "playoff_brackets.parquet"
CROSS_LEAGUE_FILE = Path("context") / "cross_league_games.csv"

GAME_COLUMNS = [
    "season", "league_id", "draft_type", "bracket", "week", "round",
    "a_id", "a_owner", "a_team", "a_seed", "a_score",
    "b_id", "b_owner", "b_team", "b_seed", "b_score",
    "winner_id", "source",
]
CHAMPIONSHIP, PLACEMENT, LAST_PLACE = "championship", "placement", "last_place"
ROUND_NAMES = {1: ["Final"], 2: ["Semifinal", "Final"], 3: ["Quarterfinal", "Semifinal", "Final"]}


def ordinal(number: int) -> str:
    suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def label_rounds(games: list[dict], field: int, first_week: int, ranks: dict[int, int] | None = None) -> list[dict]:
    """Split one league's postseason games into title-path and placement games.

    A game is on the title path while both teams are playoff teams that have not
    lost. ``ranks`` (final placements) names the placement games once a season ends.
    """
    names = ROUND_NAMES[2 if field == 4 else 3]
    last_week = first_week + len(names) - 1
    lost: dict[int, int] = {}
    for week in sorted({game["week"] for game in games}):
        weekly = [game for game in games if game["week"] == week]
        for game in weekly:
            a, b = game["a_id"], game["b_id"]
            in_field = not game.get("is_consolation", False)
            if in_field and a not in lost and b not in lost:
                game["bracket"], game["round"] = CHAMPIONSHIP, names[week - first_week]
            else:
                game["bracket"] = PLACEMENT
                semifinal_losers = lost.get(a) == lost.get(b) == last_week - 1
                if in_field and week == last_week and semifinal_losers:
                    game["round"] = "3rd place"
                elif ranks and {ranks[a] + 1, ranks[a] - 1} & {ranks[b]} and (
                    week == last_week or (field == 6 and in_field)
                ):
                    game["round"] = f"{ordinal(min(ranks[a], ranks[b]))} place"
                else:
                    game["round"] = "Consolation"
        for game in weekly:
            if game["bracket"] == CHAMPIONSHIP and game["winner_id"] is not None:
                loser = game["b_id"] if game["winner_id"] == game["a_id"] else game["a_id"]
                lost[loser] = week
    return games


def last_place_games(leagues: list[dict], first_week: int, make_game) -> list[dict]:
    """Loser-moves-on bracket: 9v12 and 10v11, then the losers, then across leagues.

    Each league is ``{"id": league_id, "seeds": {9: team_id, ..., 12: team_id}}``.
    ``make_game(week, round, (league_id, team_id), (league_id, team_id))`` scores a game.
    """
    def loser(game: dict) -> tuple[int, int]:
        sides = [(game["league_id"], game["a_id"]), (game["b_league_id"], game["b_id"])]
        return sides[0] if game["a_score"] < game["b_score"] else sides[1]

    games, survivors = [], []
    for league in leagues:
        team = {seed: (league["id"], team_id) for seed, team_id in league["seeds"].items()}
        opening = [
            make_game(first_week, "Round 1", team[9], team[12]),
            make_game(first_week, "Round 1", team[10], team[11]),
        ]
        league_final = make_game(first_week + 1, "League loser", *map(loser, opening))
        games += [*opening, league_final]
        survivors.append(loser(league_final))
    games.append(make_game(first_week + 2, "Biggest loser", *survivors))
    return games


def live_games(matchups: pd.DataFrame, standings: pd.DataFrame, team_map: pd.DataFrame) -> pd.DataFrame:
    """Build in-progress brackets from the nightly Yahoo cache."""
    if matchups.empty:
        return pd.DataFrame(columns=GAME_COLUMNS)
    playoff = matchups.loc[matchups["is_playoffs"].astype(str).isin(["1", "True"])]
    rows: list[dict] = []
    for league_id, group in playoff.groupby(playoff["league_id"].astype(int)):
        table = standings.loc[standings["league_id"].astype(int).eq(league_id)]
        teams = team_map.loc[team_map["league_id"].astype(int).eq(league_id)].set_index("yahoo_team_id")
        # Yahoo's live rank equals the seed until the playoffs finish; the explicit
        # seed is only missing from caches written before it was collected.
        seed_values = table["playoff_seed"] if "playoff_seed" in table else pd.Series(pd.NA, index=table.index)
        seeds = dict(zip(table["team_id"].astype(int), pd.to_numeric(seed_values.fillna(table["rank"]))))
        games = []
        for row in group.itertuples(index=False):
            sides = []
            for key, points in ((row.team_1_key, row.team_1_points), (row.team_2_key, row.team_2_points)):
                team_id = int(str(key).rsplit(".", 1)[-1])
                sides.append((int(seeds[team_id]), team_id, points))
            sides.sort()
            game = {
                "season": 2026, "league_id": league_id, "draft_type": row.draft_type,
                "week": int(row.week), "source": "Yahoo",
                "is_consolation": str(row.is_consolation) in {"1", "True"},
                "winner_id": None,
            }
            for side, (seed, team_id, points) in zip("ab", sides):
                game |= {
                    f"{side}_id": team_id, f"{side}_owner": teams.loc[team_id, "owner"],
                    f"{side}_team": teams.loc[team_id, "yahoo_team_name"],
                    f"{side}_seed": str(seed), f"{side}_score": points,
                }
            if row.status == "postevent" and pd.notna(row.winner_team_key):
                game["winner_id"] = int(str(row.winner_team_key).rsplit(".", 1)[-1])
            games.append(game)
        field = 6 if len(table) == 10 else 8
        rows += label_rounds(games, field, min(game["week"] for game in games))
    return pd.DataFrame(rows).reindex(columns=GAME_COLUMNS)


def load_brackets(processed_dir: Path, live: dict[str, pd.DataFrame]) -> pd.DataFrame:
    stored = pd.read_parquet(processed_dir / BRACKETS_FILE)
    current = live_games(live["matchups"], live["standings"], live["team_map"])
    return stored if current.empty else pd.concat([stored, current], ignore_index=True)


def load_cross_league_games(data_dir: Path) -> pd.DataFrame:
    """Hand-tracked games between the two leagues that Yahoo has no record of."""
    return pd.read_csv(data_dir / CROSS_LEAGUE_FILE)


# ---------------------------------------------------------------- rendering

BRACKET_CSS = """
<style>
.bk-wrap { overflow-x:auto; padding-bottom:.6rem; }
.bk { display:flex; gap:34px; min-width:760px; }
.bk-col { flex:1 1 0; min-width:215px; display:flex; flex-direction:column; }
.bk-head { color:#9DA9B7; text-transform:uppercase; letter-spacing:.1em; font-size:.76rem; font-weight:700;
  border-bottom:1px solid var(--line); padding-bottom:.35rem; }
.bk-slots { flex:1; display:flex; flex-direction:column; }
.bk-slot { flex:1; display:flex; align-items:center; position:relative; padding:7px 0; }
.bk-slot > .bk-game { width:100%; }
.bk-col:not(:last-child) .bk-slot:after { content:""; position:absolute; right:-18px; width:17px; height:50%;
  border-right:1px solid #3C536B; }
.bk-col:not(:last-child) .bk-slot:nth-child(odd):after { top:50%; border-top:1px solid #3C536B; }
.bk-col:not(:last-child) .bk-slot:nth-child(even):after { bottom:50%; border-bottom:1px solid #3C536B; }
.bk-col:not(:first-child) .bk-slot:before { content:""; position:absolute; left:-17px; width:16px; top:50%;
  border-top:1px solid #3C536B; }
.bk-game { background:#171D25; border:1px solid var(--line); border-radius:9px; overflow:hidden; }
.bk-tag { padding:.22rem .65rem; font-size:.76rem; font-weight:600; color:#9DA9B7; background:#12171E; }
.bk-row { display:flex; align-items:center; gap:.5rem; padding:.34rem .65rem; color:#8D99A6; }
.bk-row + .bk-row { border-top:1px solid rgba(111,177,252,.12); }
.bk-seed { width:1.5rem; flex:none; font-size:.78rem; color:#7E8A96; text-align:right; }
.bk-name { flex:1; min-width:0; line-height:1.12; }
.bk-name small { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:.75rem; color:#7E8A96; }
.bk-score { font-variant-numeric:tabular-nums; }
.bk-on { color:#F0F6FC; font-weight:700; background:rgba(62,146,204,.16); }
.bk-low .bk-on { background:rgba(204,140,74,.2); }
.bk-end { border-color:#E0B44C; }
.bk-low .bk-end { border-color:#CC8C4A; }
.bk-bye { padding:.6rem .65rem; color:#7E8A96; }
.bk-place { display:grid; grid-template-columns:repeat(auto-fill,minmax(225px,1fr)); gap:12px; }
</style>
"""


def _row(game: dict, side: str, highlighted: bool) -> str:
    seed = game.get(f"{side}_seed")
    score = game[f"{side}_score"]
    return (
        f'<div class="bk-row{" bk-on" if highlighted else ""}">'
        f'<span class="bk-seed">{escape(str(seed)) if pd.notna(seed) else ""}</span>'
        f'<span class="bk-name">{escape(str(game[f"{side}_owner"]))}'
        f'<small>{escape(str(game[f"{side}_team"]))}</small></span>'
        f'<span class="bk-score">{"" if pd.isna(score) else f"{score:.2f}"}</span></div>'
    )


def game_html(game: dict, tag: str = "", loser_advances: bool = False, end: bool = False) -> str:
    decided = pd.notna(game["winner_id"])
    a_won = decided and game["winner_id"] == game["a_id"]
    # Team ids repeat across leagues, so a cross-league game is settled on score.
    if decided and game.get("cross_league"):
        a_won = game["a_score"] > game["b_score"]
    a_on = decided and (a_won != loser_advances)
    b_on = decided and not a_on
    header = f'<div class="bk-tag">{escape(tag)}</div>' if tag else ""
    return (
        f'<div class="bk-game{" bk-end" if end else ""}">{header}'
        f'{_row(game, "a", a_on)}{_row(game, "b", b_on)}</div>'
    )


def _bracket_html(columns: list[tuple[str, list[str]]], low: bool = False) -> str:
    body = "".join(
        f'<div class="bk-col"><div class="bk-head">{escape(head)}</div><div class="bk-slots">'
        + "".join(f'<div class="bk-slot">{card}</div>' for card in cards)
        + "</div></div>"
        for head, cards in columns
    )
    return f'<div class="bk-wrap"><div class="bk{" bk-low" if low else ""}">{body}</div></div>'


def championship_html(games: pd.DataFrame) -> str:
    """Draw the title path so that each game sits beside the two games feeding it."""
    records = games.loc[games["bracket"].eq(CHAMPIONSHIP)].to_dict("records")
    weeks = sorted({game["week"] for game in records}, reverse=True)
    by_team = {(game["week"], game[f"{side}_id"]): game for game in records for side in "ab"}
    columns: list[tuple[str, list[str]]] = []
    slots: list[dict] = [game for game in records if game["week"] == weeks[0]]
    for index, week in enumerate(weeks):
        cards = []
        for slot in slots:
            if "bye" in slot:
                seed, owner = slot["bye"]
                cards.append(f'<div class="bk-game bk-bye">{escape(owner)} (seed {escape(seed)}) had a bye</div>')
            else:
                cards.append(game_html(slot, end=slot["round"] == "Final"))
        name = next(game["round"] for game in records if game["week"] == week)
        columns.insert(0, (f"{name} · Week {week}", cards))
        if index + 1 < len(weeks):
            slots = [
                by_team.get((weeks[index + 1], slot[f"{side}_id"]))
                or {"bye": (str(slot[f"{side}_seed"]), str(slot[f"{side}_owner"]))}
                for slot in slots for side in "ab"
            ]
    return _bracket_html(columns)


def last_place_html(games: pd.DataFrame) -> str:
    records = games.to_dict("records")
    weeks = sorted({game["week"] for game in records})
    columns = []
    for week in weeks:
        weekly = [game for game in records if game["week"] == week]
        cards = []
        for game in weekly:
            final = week == weeks[-1]
            game["cross_league"] = final
            tag = "Snake vs Auction" if final else str(game["draft_type"]).title()
            cards.append(game_html(game, tag, loser_advances=True, end=final))
        columns.append((f'{weekly[0]["round"]} · Week {week}', cards))
    return _bracket_html(columns, low=True)


def cross_league_html(games: pd.DataFrame) -> str:
    cards = []
    for row in games.to_dict("records"):
        played = pd.notna(row["snake_score"]) and pd.notna(row["auction_score"])
        game = {"cross_league": True, "winner_id": "decided" if played else None, "a_id": "snake"}
        for side, league in (("a", "snake"), ("b", "auction")):
            game |= {
                f"{side}_owner": row[f"{league}_owner"], f"{side}_team": f"{league.title()} league",
                f"{side}_score": row[f"{league}_score"],
            }
        cards.append(game_html(game, f'{row["label"]} · Week {row["week"]}', end=True))
    return f'<div class="bk-place">{"".join(cards)}</div>'


def placement_html(games: pd.DataFrame) -> str:
    placement = games.loc[games["bracket"].eq(PLACEMENT)].copy()
    placement["order"] = pd.to_numeric(placement["round"].str.extract(r"^(\d+)")[0]).fillna(99)
    placement = placement.sort_values(["order", "week"])
    cards = "".join(
        game_html(game, f'{game["round"]} · Week {game["week"]}') for game in placement.to_dict("records")
    )
    return f'<div class="bk-place">{cards}</div>' if cards else ""
