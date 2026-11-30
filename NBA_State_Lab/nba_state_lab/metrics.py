from __future__ import annotations

from collections import deque

import numpy as np
import pandas as pd

from .config import BASELINE_GAMES, PROCESSED_DIR, REGULAR, REGULATION_MINUTES

M = REGULATION_MINUTES
REGULAR_ROLE_MINUTES = 15.0  # a DNP above this baseline has an unknown cause
SCHEMES = ("lev", "hard", "raw")


def scheme_weights(leverage: np.ndarray) -> dict[str, np.ndarray]:
    """Soft leverage (primary), hard garbage-time cutoff, and no adjustment."""
    return {"lev": leverage, "hard": (leverage >= 0.10).astype(float), "raw": np.ones(M)}


def parse_vector(text: str) -> np.ndarray:
    return np.array([float(v) for v in text.split(",")])


def baseline(history: list[dict], player: str, scheme: str) -> tuple[np.ndarray, int]:
    """Weighted on-floor rate by minute across recent games the player was available."""
    entries = [g["players"][player] for g in history if player in g["players"]]
    if not entries:
        return np.zeros(M), 0
    weights = np.array([g["weights"][scheme] for g in history if player in g["players"]])
    masks = np.array([e["mask"] for e in entries])
    cells = np.array([e["cells"] for e in entries])
    total = (weights * masks).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        expected = (weights * masks * cells).sum(axis=0) / total
    return np.nan_to_num(expected), len(entries)


def score_team_season(games: list[dict]) -> list[dict]:
    """Score each game against the team's own rolling template. `games` are date-ordered."""
    history: deque[dict] = deque(maxlen=BASELINE_GAMES)
    last_seen: dict[str, int] = {}
    returned_at: dict[str, int] = {}
    previous_starters: set[str] | None = None
    previous_closers: set[str] | None = None
    previous_date = None
    rows = []
    for number, game in enumerate(games, start=1):
        leverage = game["leverage"]
        weights = scheme_weights(leverage)
        window = list(history)
        played = game["played"]
        counted: dict[str, dict] = {}
        new_players = returners = unclear = early_exits = minute_swings = 0
        excused_minutes = 0.0
        for player, info in played.items():
            expected, seen = baseline(window, player, "lev")
            base_minutes = float(expected.sum())
            mask = np.ones(M)
            off = info["cells"] < 0.5
            mask[off & info["trouble"]] = 0
            exit_minute = info["last_on_min"]
            early = (
                exit_minute >= 0
                and exit_minute < 36
                and leverage[exit_minute:].mean() >= 0.25
                and base_minutes >= REGULAR_ROLE_MINUTES
                and info["cells"].sum() < 0.6 * base_minutes
            ) or info["ejected"]
            if early and exit_minute >= 0:
                mask[exit_minute + 1 :] = 0
                early_exits += 1
            gap = number - last_seen.get(player, number) - 1
            if player in last_seen and gap >= 3:
                returned_at[player] = number
            returning = number - returned_at.get(player, -99) < 3
            last_seen[player] = number
            excused_minutes += float((1 - mask).sum())
            info = {**info, "mask": mask}
            if seen == 0:
                new_players += 1
            elif returning:
                returners += 1
            else:
                counted[player] = info
                if not early and leverage.mean() >= 0.25 and abs(info["cells"].sum() - base_minutes) >= 10:
                    minute_swings += 1
            info_entry = {"cells": info["cells"], "mask": mask}
            game["_entry"] = game.get("_entry", {})
            game["_entry"][player] = info_entry
        missing = 0.0
        known = set(played) | set(game["dnp"])
        for player in {p for g in window for p in g["players"]} - set(played):
            base_minutes = float(baseline(window, player, "lev")[0].sum())
            if player in game["dnp"] and base_minutes < REGULAR_ROLE_MINUTES:
                # A deep-bench healthy scratch is a real coaching choice.
                counted[player] = {"cells": np.zeros(M), "mask": np.ones(M)}
                game.setdefault("_entry", {})[player] = counted[player]
            else:
                missing += base_minutes
                if player in game["dnp"]:
                    unclear += 1
        scores = {}
        for scheme in SCHEMES:
            weight = weights[scheme]
            error = np.zeros(M)
            for player, info in counted.items():
                expected, _ = baseline(window, player, scheme)
                error += info["mask"] * (info["cells"] - expected) ** 2
            total = weight.sum()
            scores[f"chaos_{scheme}"] = float((weight * error).sum() / total) if total and window else np.nan
        starters = game["starters"]
        start_change = previous_starters is not None and starters != previous_starters
        forced_start = start_change and bool(previous_starters - set(played))
        close = abs(game["margin_m43"]) <= 8
        closers = game["closers"] if close else None
        closer_overlap = (
            len(closers & previous_closers) if closers is not None and previous_closers is not None else np.nan
        )
        rest = (game["date"] - previous_date).days if previous_date is not None else 4
        first_sub = [i["first_on"] for i in played.values() if not i["starter"] and i["first_on"] >= 0]
        rows.append(
            {
                "game_id": game["game_id"],
                "game_no": number,
                "k": len(window),
                **scores,
                "missing_share": missing / 240,
                "new_players": new_players,
                "returners": returners,
                "unclear_dnp": unclear,
                "early_exits": early_exits,
                "excused_minutes": excused_minutes,
                "b2b": rest <= 1,
                "mean_leverage": float(leverage.mean()),
                "start_change": start_change,
                "forced_start_change": forced_start,
                "close_game": close,
                "closer_overlap": closer_overlap,
                "minute_swings": minute_swings,
                "first_sub_min": min(first_sub) if first_sub else np.nan,
                "rotation_used": sum(i["box_min"] >= 8 for i in played.values()),
                "players_known": len(known),
            }
        )
        history.append({"players": game.pop("_entry", {}), "weights": weights})
        previous_starters = starters
        previous_closers = closers if closers is not None else previous_closers
        previous_date = game["date"]
    return rows


def assemble_games(team_games: pd.DataFrame, players: pd.DataFrame, cells: pd.DataFrame) -> list[dict]:
    merged = players.merge(cells, how="left", on=["game_id", "team_id", "player_id"])
    grouped = dict(tuple(merged.groupby("game_id")))
    games = []
    for row in team_games.sort_values(["game_time", "game_id"]).to_dict("records"):
        block = grouped.get(row["game_id"])
        block = block[block["team_id"] == row["team_id"]] if block is not None else None
        if block is None or not row["has_plays"]:
            continue
        played: dict[str, dict] = {}
        for item in block[~block["dnp"]].to_dict("records"):
            vector = parse_vector(item["cells"])
            on = np.flatnonzero(vector > 0)
            played[item["player_id"]] = {
                "cells": vector,
                "trouble": np.array([c == "1" for c in item["foul_trouble"]]),
                "last_on_min": int(item["last_on_min"]),
                "ejected": bool(item["ejected"]),
                "starter": bool(item["starter"]),
                "box_min": float(item["box_min"]),
                "first_on": int(on[0]) if len(on) else -1,
            }
        games.append(
            {
                "game_id": row["game_id"],
                "date": pd.Timestamp(row["game_date"]),
                "leverage": parse_vector(row["leverage"]),
                "margin_m43": row["margin_m43"],
                "played": played,
                "dnp": set(block.loc[block["dnp"], "player_id"]),
                "starters": set(block.loc[block["starter"], "player_id"]),
                "closers": set(block.loc[block["closing"], "player_id"]),
            }
        )
    return games


def adjust(frame: pd.DataFrame, column: str) -> pd.Series:
    """Remove forced context by OLS, then index the residual score to league average = 100."""
    usable = frame[column].notna()
    context = ["missing_share", "new_players", "returners", "unclear_dnp", "mean_leverage"]
    data = frame.loc[usable]
    matrix = data[context].astype(float).copy()
    matrix["missing_sq"] = matrix["missing_share"] ** 2
    matrix["b2b"] = data["b2b"].astype(float)
    context_columns = list(matrix.columns)
    centered = matrix - matrix.mean()
    # Sample-size dummies: a one-game baseline is noisier than a ten-game one.
    dummies = pd.get_dummies(data["k"].clip(upper=BASELINE_GAMES)).astype(float)
    dummies = dummies.drop(columns=[BASELINE_GAMES], errors="ignore")
    design = np.column_stack([np.ones(len(data)), centered.to_numpy(), dummies.to_numpy()])
    beta, *_ = np.linalg.lstsq(design, data[column].to_numpy(), rcond=None)
    fitted_context = design[:, 1:] @ beta[1:]
    adjusted = data[column].to_numpy() - fitted_context
    out = pd.Series(np.nan, index=frame.index, dtype=float)
    out.loc[usable] = 100 * adjusted / adjusted.mean()
    frame.attrs[f"coef_{column}"] = dict(zip(context_columns, map(float, beta[1 : 1 + len(context_columns)])))
    return out


def summarize_team_seasons(scores: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    grouped = scores[scores["chaos_index"].notna()].groupby(["season", "team_id", "team"])
    table = grouped.agg(
        games=("chaos_index", "size"),
        raw_index=("chaos_index", "mean"),
        sd=("chaos_index", "std"),
        hard_index=("index_hard", "mean"),
        unadjusted_index=("index_raw", "mean"),
        start_changes=("start_change", "sum"),
        forced_start_changes=("forced_start_change", "sum"),
        closer_overlap=("closer_overlap", "mean"),
        minute_swings=("minute_swings", "mean"),
        first_sub_sd=("first_sub_min", "std"),
        rotation_used=("rotation_used", "mean"),
        unclear_dnp=("unclear_dnp", "sum"),
        missing_share=("missing_share", "mean"),
    ).reset_index()
    pooled_sd = float(table.loc[table["games"] >= 20, "sd"].mean())
    table["se"] = table["sd"].fillna(pooled_sd).clip(lower=pooled_sd * 0.5) / np.sqrt(table["games"])
    full = table[table["games"] >= 40]
    tau2 = max(float(full["raw_index"].var() - (full["se"] ** 2).mean()), 1.0)
    shrink = tau2 / (tau2 + table["se"] ** 2)
    center = float(full["raw_index"].mean()) if len(full) else 100.0
    table["chaos_index"] = center + shrink * (table["raw_index"] - center)
    posterior = np.sqrt(shrink) * table["se"]
    table["low"] = table["chaos_index"] - 1.645 * posterior
    table["high"] = table["chaos_index"] + 1.645 * posterior
    table["rank"] = table.groupby("season")["chaos_index"].rank(ascending=False, method="min").astype(int)
    table["unforced_start_changes"] = table["start_changes"] - table["forced_start_changes"]
    return table, tau2


def corr(a: pd.Series, b: pd.Series) -> float | None:
    return round(float(a.corr(b)), 3) if len(a) >= 5 else None


def reliability(scores: pd.DataFrame, table: pd.DataFrame) -> dict:
    full = scores[scores["chaos_index"].notna() & (scores["season"] < scores["season"].max())].copy()
    full["half"] = full["game_no"] % 2
    pivot = full.pivot_table(index=["season", "team_id"], columns="half", values="chaos_index", aggfunc="mean").dropna()
    split = float(pivot[0].corr(pivot[1])) if len(pivot) else float("nan")
    seasons = table[table["games"] >= 40].sort_values(["team_id", "season"])
    same_coach, new_coach, portable = [], [], []
    for _, block in seasons.groupby("team_id"):
        rows = block.to_dict("records")
        for before, after in zip(rows, rows[1:]):
            if after["season"] == before["season"] + 1:
                target = same_coach if before["coach"] == after["coach"] else new_coach
                target.append((before["raw_index"], after["raw_index"]))
    for _, block in seasons.sort_values("season").groupby("coach"):
        rows = block.to_dict("records")
        for before, after in zip(rows, rows[1:]):
            if before["team_id"] != after["team_id"]:
                portable.append((before["raw_index"], after["raw_index"]))

    def pair_corr(pairs: list[tuple[float, float]]) -> dict:
        frame = pd.DataFrame(pairs, columns=["a", "b"])
        return {"r": corr(frame["a"], frame["b"]), "n": len(frame)}

    return {
        "split_half_r": round(split, 3),
        "full_season_reliability": round(2 * split / (1 + split), 3) if split > -1 else None,
        "year_to_year_same_coach": pair_corr(same_coach),
        "year_to_year_new_coach": pair_corr(new_coach),
        "coach_changed_teams": pair_corr(portable),
        "hard_cutoff_vs_leverage_r": corr(seasons["raw_index"], seasons["hard_index"]),
        "unadjusted_vs_leverage_r": corr(seasons["raw_index"], seasons["unadjusted_index"]),
    }


def build_all() -> dict:
    team_frames, player_frames, cell_frames = [], [], []
    for path in sorted(PROCESSED_DIR.glob("team_games_*.parquet")):
        season = path.stem.split("_")[-1]
        team_frames.append(pd.read_parquet(path))
        player_frames.append(pd.read_parquet(PROCESSED_DIR / f"player_games_{season}.parquet"))
        cell_frames.append(pd.read_parquet(PROCESSED_DIR / f"cells_{season}.parquet"))
    team_games = pd.concat(team_frames, ignore_index=True)
    players = pd.concat(player_frames, ignore_index=True)
    cells = pd.concat(cell_frames, ignore_index=True)

    rows = []
    for (season, season_type, team_id), block in team_games.groupby(["season", "season_type", "team_id"]):
        ids = set(block["game_id"])
        games = assemble_games(block, players[players["game_id"].isin(ids)], cells[cells["game_id"].isin(ids)])
        for row in score_team_season(games):
            rows.append({**row, "season": season, "season_type": season_type, "team_id": team_id})
    scores = pd.DataFrame(rows).merge(
        team_games[["game_id", "team_id", "team", "opp", "home", "game_date"]], on=["game_id", "team_id"]
    )
    regular = scores["season_type"] == REGULAR
    for column, target in (("chaos_lev", "chaos_index"), ("chaos_hard", "index_hard"), ("chaos_raw", "index_raw")):
        scores[target] = np.nan
        frame = scores[regular & scores[column].notna()].copy()
        scores.loc[frame.index, target] = adjust(frame, column)
        if column == "chaos_lev":
            coefficients = frame.attrs.get("coef_chaos_lev", {})
    scores = scores.sort_values(["season", "team_id", "season_type", "game_no"])

    regular_scores = scores[regular.reindex(scores.index)].copy()
    table, tau2 = summarize_team_seasons(regular_scores)
    coaches = pd.read_parquet(PROCESSED_DIR / "coaches.parquet")
    table = table.merge(coaches, how="left", on=["season", "team_id"])
    table["coach"] = table["coach"].fillna("Unknown")

    through = regular_scores[regular_scores["chaos_index"].notna()].copy()
    through["through_index"] = through.groupby(["season", "team_id"])["chaos_index"].transform(lambda s: s.expanding().mean())
    through = through[["season", "team_id", "team", "game_no", "game_date", "through_index"]]

    coach_table = (
        table[table["games"] >= 20]
        .groupby("coach")
        .apply(
            lambda b: pd.Series(
                {
                    "seasons": len(b),
                    "games": int(b["games"].sum()),
                    "teams": ", ".join(sorted(set(b["team"]))),
                    "chaos_index": float(np.average(b["raw_index"], weights=b["games"])),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )

    scores.to_parquet(PROCESSED_DIR / "game_scores.parquet", index=False)
    table.to_parquet(PROCESSED_DIR / "team_seasons.parquet", index=False)
    through.to_parquet(PROCESSED_DIR / "through_n.parquet", index=False)
    coach_table.to_parquet(PROCESSED_DIR / "coach_summary.parquet", index=False)

    active = players[~players["dnp"]]
    quality_error = (active["box_min"] - active["pbp_min"]).abs()
    return {
        "games": int(team_games["game_id"].nunique()),
        "latest_game": str(team_games["game_date"].max()),
        "seasons": sorted(int(s) for s in team_games["season"].unique()),
        "reconstruction": {
            "mean_abs_minutes_error": round(float(quality_error.mean()), 3),
            "share_over_3_minutes": round(float((quality_error > 3).mean()), 4),
            "share_seconds_with_five": round(float(team_games["lineup_5_share"].mean()), 4),
        },
        "tau2": round(tau2, 2),
        "context_coefficients": {k: round(v, 4) for k, v in coefficients.items()},
        "reliability": reliability(regular_scores, table),
    }
