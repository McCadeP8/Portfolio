"""Turn the processed tables into what the dashboard shows. Pure pandas, no Streamlit."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .rules import INTENT_MAX_DEFICIT, INTENT_SECONDS, UP3_SECONDS, is_intentional

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"
Q_SECS = 720
OT_SECS = 300


@dataclass(frozen=True)
class Endgame:
    """The late-game intentional-foul adjustment. on=False keeps every bonus trip."""
    on: bool = True
    seconds: float = INTENT_SECONDS
    max_deficit: int = INTENT_MAX_DEFICIT
    up3: bool = True


def info() -> dict:
    return json.loads((DATA / "build_info.json").read_text())


def seasons() -> list[str]:
    return sorted(info()["seasons"], reverse=True)


def load(season: str) -> dict[str, pd.DataFrame]:
    d = DATA / f"season={season}"
    out = {t: pd.read_parquet(d / f"{t}.parquet") for t in ("games", "segments", "team_state", "player_games", "fouls")}
    for t in out.values():
        for c in ("game_id", "team_id", "opp_id", "player_id", "fouler_id", "drawer_id", "home_id", "away_id"):
            if c in t:
                t[c] = t[c].astype("string")
    return out


def filter_games(d: dict[str, pd.DataFrame], season_types: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    g = d["games"][d["games"].season_type.isin(season_types)].copy()
    keep = set(g.game_id)
    out = {"games": g}
    for k, v in d.items():
        if k != "games":
            out[k] = v[v.game_id.isin(keep)].copy()
    return out


def tag_intentional(fouls: pd.DataFrame, eg: Endgame) -> pd.DataFrame:
    f = fouls.copy()
    up3_secs = UP3_SECONDS if eg.up3 else -1.0
    f["intent"] = f["trip"] & is_intentional(f["period"], f["clock"], f["margin"], eg.seconds, eg.max_deficit, up3_secs)
    f["counts"] = f["trip"] & ~(f["intent"] & eg.on)
    return f


def game_meta(games: pd.DataFrame) -> pd.DataFrame:
    """One row per team per game with opponent, result and the team's game number."""
    rows = []
    for side, opp in (("home", "away"), ("away", "home")):
        rows.append(pd.DataFrame({
            "game_id": games.game_id, "team_id": games[f"{side}_id"], "opp_id": games[f"{opp}_id"],
            "home": side == "home", "date": games.game_date, "pts": games[f"{side}_score"], "opp_pts": games[f"{opp}_score"],
            "periods": games.periods, "season_type": games.season_type,
        }))
    tg = pd.concat(rows, ignore_index=True)
    tg["win"] = tg.pts > tg.opp_pts
    tg = tg.sort_values(["team_id", "date", "game_id"])
    tg["game_no"] = tg.groupby("team_id").cumcount() + 1
    tg["length"] = 4 * Q_SECS + (tg.periods - 4).clip(lower=0) * OT_SECS
    return tg.reset_index(drop=True)


def view_segments(seg: pd.DataFrame, games: pd.DataFrame, view: str, adjusted: bool) -> pd.DataFrame:
    """Segments keyed by the team the row belongs to. offense: that team's own bonus; defense: its opponent's."""
    s = seg.copy()
    s["state_v"] = s["state_adj"] if adjusted else s["state"]
    s["secs"] = s["end"] - s["start"]
    if view == "defense":
        opp = pd.concat([games[["game_id", "home_id", "away_id"]].rename(columns={"home_id": "a", "away_id": "b"}),
                         games[["game_id", "away_id", "home_id"]].rename(columns={"away_id": "a", "home_id": "b"})])
        m = dict(zip(zip(opp.game_id, opp.a), opp.b))
        s["team_id"] = [m.get(k) for k in zip(s.game_id, s.team_id)]
    return s


def time_shares(s: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    p = s.pivot_table(index=by, columns="state_v", values="secs", aggfunc="sum", fill_value=0.0)
    p = p.reindex(columns=[0, 1, 2], fill_value=0.0)
    p.columns = ["red", "yellow", "green"]
    p["total"] = p.sum(axis=1)
    for c in ("red", "yellow", "green"):
        p[f"{c}_pct"] = p[c] / p["total"].where(p["total"] > 0)
    return p.reset_index()


def minute_heat(s: pd.DataFrame, bin_secs: int = 60) -> pd.DataFrame:
    """Share of team-games in the bonus (state >= 1) and cashing it (state 2) for each bin of regulation."""
    r = s[s.period <= 4]
    a = ((r.period - 1) * Q_SECS + r.start).to_numpy()
    b = ((r.period - 1) * Q_SECS + r.end).to_numpy()
    edges = np.arange(0, 4 * Q_SECS + 1, bin_secs)
    lo, hi = edges[:-1], edges[1:]
    ov = np.clip(np.minimum(b[:, None], hi[None, :]) - np.maximum(a[:, None], lo[None, :]), 0, None)
    st = r.state_v.to_numpy()
    team = r.team_id.to_numpy()
    out = []
    n_games = r.groupby("team_id").game_id.nunique()
    for t in np.unique(team):
        m = team == t
        tot = n_games[t] * bin_secs
        pen = ov[m & (st >= 1)].sum(axis=0) / tot
        grn = ov[m & (st == 2)].sum(axis=0) / tot
        out.append(pd.DataFrame({"team_id": t, "bin": np.arange(len(lo)), "t0": lo, "in_pen": pen, "green": grn}))
    h = pd.concat(out, ignore_index=True)
    h["minute"] = h.t0 / 60
    h["quarter"] = (h.t0 // Q_SECS + 1).astype(int)
    return h


def penalty_clock(s: pd.DataFrame) -> pd.DataFrame:
    """Per team-game-quarter: game clock left when the bonus started (penalty) and when it was first cashed."""
    q = s[s.period <= 4]
    base = q.groupby(["team_id", "game_id", "period"]).size().rename("n").reset_index()[["team_id", "game_id", "period"]]
    pen = q[q.state_v >= 1].groupby(["team_id", "game_id", "period"]).start.min().rename("pen_start")
    grn = q[q.state_v == 2].groupby(["team_id", "game_id", "period"]).start.min().rename("green_start")
    out = base.join(pen, on=["team_id", "game_id", "period"]).join(grn, on=["team_id", "game_id", "period"])
    out["pen_clock"] = Q_SECS - out.pen_start
    out["green_clock"] = Q_SECS - out.green_start
    return out


def possessions(ts: pd.DataFrame) -> pd.Series:
    return ts.fga - ts.oreb + ts.tov + 0.44 * ts.fta


def baseline(season_info: dict) -> float:
    n = season_info.get("sideout_n") or 0
    return season_info["sideout_pts"] / n if n else 1.05


def player_bonus_table(pg: pd.DataFrame, fouls: pd.DataFrame, base: float) -> pd.DataFrame:
    """Every player's season line: minutes by bonus state, fouls drawn and committed in and out of the bonus."""
    agg = pg.groupby("player_id").agg(
        gp=("game_id", "nunique"), secs=("secs", "sum"), secs_ob=("secs_ob", "sum"), secs_og=("secs_og", "sum"),
        secs_db=("secs_db", "sum"), secs_dg=("secs_dg", "sum"), pf_ob=("pf_ob", "sum"), pf_nob=("pf_nob", "sum"),
        pa_db=("pa_db", "sum"), pa_ndb=("pa_ndb", "sum"))
    main_team = pg.sort_values("secs").groupby("player_id").team_id.last()
    agg["team_id"] = main_team

    f = fouls
    trips = f[f.counts]
    drawn = trips.groupby("drawer_id").agg(trips=("trip", "size"), fta=("fta", "sum"), ftm=("ftm", "sum"),
                                           value=("value", "sum"))
    drawn["added"] = drawn["value"] - base * drawn["trips"]
    intent_drawn = f[f.intent].groupby("drawer_id").agg(i_trips=("trip", "size"), i_fta=("fta", "sum"), i_ftm=("ftm", "sum"))
    # every free throw a player took while his team was in the bonus (shooting fouls included)
    inb = f[(f.opp_state >= 1) & (f.fta > 0) & ~(f.trip & ~f.counts)]
    all_bonus = inb.groupby("drawer_id").agg(b_fouls=("fta", "size"), b_fta=("fta", "sum"), b_ftm=("ftm", "sum"))
    committed = f.groupby("fouler_id").agg(fouls=("type", "size"), enters=("enters_pen", "sum"))
    conc = trips.groupby("fouler_id").agg(c_trips=("trip", "size"), c_value=("value", "sum"))
    conc["c_added"] = conc["c_value"] - base * conc["c_trips"]
    shoot_red = f[(f.type == "Shooting Foul")].groupby("fouler_id").size().rename("s_fouls")

    out = agg.join(drawn).join(intent_drawn).join(all_bonus).join(committed).join(conc).join(shoot_red)
    num = out.columns.difference(["team_id"])
    out[num] = out[num].fillna(0)
    out["min"] = out.secs / 60
    out["ob_pct"] = out.secs_ob / out.secs
    out["db_pct"] = out.secs_db / out.secs
    out["ft_pct"] = out.ftm / out.fta.where(out.fta > 0)
    out["trips_36b"] = out.trips / (out.secs_ob / 60).where(out.secs_ob > 0) * 36
    out["fouls_36"] = out.fouls / out["min"].where(out["min"] > 0) * 36
    out["net_added"] = out.added - out.c_added
    return out.reset_index()


def team_onoff(pg: pd.DataFrame, tg: pd.DataFrame, seg_off: pd.DataFrame, seg_def: pd.DataFrame) -> pd.DataFrame:
    """Team bonus shares across the exact games each player appeared in, for on/off comparisons."""
    o = seg_off.secs.where(seg_off.state_v >= 1, 0).groupby([seg_off.game_id, seg_off.team_id]).sum().rename("t_ob")
    dd = seg_def.secs.where(seg_def.state_v >= 1, 0).groupby([seg_def.game_id, seg_def.team_id]).sum().rename("t_db")
    t = tg.set_index(["game_id", "team_id"])[["length"]].join(o).join(dd).fillna(0).reset_index()
    m = pg.merge(t, on=["game_id", "team_id"], how="left")
    g = m.groupby("player_id").agg(t_len=("length", "sum"), t_ob=("t_ob", "sum"), t_db=("t_db", "sum"),
                                   p_secs=("secs", "sum"), p_ob=("secs_ob", "sum"), p_db=("secs_db", "sum"))
    off_secs = (g.t_len - g.p_secs).where(lambda x: x > 0)
    g["team_ob_pct"] = g.t_ob / g.t_len
    g["team_db_pct"] = g.t_db / g.t_len
    g["off_ob_pct"] = (g.t_ob - g.p_ob) / off_secs
    g["off_db_pct"] = (g.t_db - g.p_db) / off_secs
    return g[["team_ob_pct", "team_db_pct", "off_ob_pct", "off_db_pct"]].reset_index()


def team_wins(fouls: pd.DataFrame, tg: pd.DataFrame, base: float, ppw: float) -> pd.DataFrame:
    """Bonus points and wins added per team: value of trips drawn minus value of trips conceded, both over a side-out."""
    trips = fouls[fouls.counts]
    off = trips.groupby("opp_id").agg(o_trips=("trip", "size"), o_fta=("fta", "sum"), o_ftm=("ftm", "sum"), o_value=("value", "sum"))
    de = trips.groupby("team_id").agg(d_trips=("trip", "size"), d_fta=("fta", "sum"), d_ftm=("ftm", "sum"), d_value=("value", "sum"))
    rec = tg.groupby("team_id").agg(gp=("game_id", "size"), w=("win", "sum"))
    out = rec.join(off).join(de).fillna(0)
    out["o_added"] = out.o_value - base * out.o_trips
    out["d_added"] = out.d_value - base * out.d_trips
    out["net_pts"] = out.o_added - out.d_added
    out["o_wins"] = out.o_added / ppw
    out["d_wins"] = -out.d_added / ppw
    out["net_wins"] = out.net_pts / ppw
    out["o_ft_pct"] = out.o_ftm / out.o_fta.where(out.o_fta > 0)
    out["d_ft_pct"] = out.d_ftm / out.d_fta.where(out.d_fta > 0)
    return out.reset_index()


def league_trends() -> pd.DataFrame:
    """Season-by-season league context for the methods tab (regular season only)."""
    rows = []
    for s in sorted(info()["seasons"]):
        d = DATA / f"season={s}"
        g = pd.read_parquet(d / "games.parquet")
        f = pd.read_parquet(d / "fouls.parquet")
        reg = set(g.game_id[g.season_type == "Regular Season"])
        f = f[f.game_id.isin(reg)]
        n = len(reg)
        t = f[f.trip]
        rows.append({"season": s, "games": n, "trips_pg": len(t) / n / 2, "fouls_pg": len(f) / n / 2,
                     "ft_pct": t.ftm.sum() / max(t.fta.sum(), 1), "intent_share": float(t.intentional.mean()) if len(t) else 0})
    return pd.DataFrame(rows)
