"""Build everything the bracketology site needs and write it as JSON.

    python -m summit.cbb.build              # current season (+ history files if missing)
    python -m summit.cbb.build --history    # rebuild the 2022-2026 history files too

Outputs in web/public/data/:
  cbb_{season}.json         live season: teams, team sheets, games, today's + projected field
  cbb_model.json            committee model weights + leave-one-season-out backtest
  cbb_hist_{year}.json      one past season as the committee saw it, plus what actually happened
"""

from __future__ import annotations

import argparse
import gzip
import pickle
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from summit.cbb import conferences as C
from summit.cbb import history as H
from summit.cbb import model as M
from summit.cbb import project as P
from summit.cbb import ratings as R
from summit.ingest import espn_cbb
from summit.stakes import carry_stakes, lines_of, recent_done, team_colors

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
SITE = ROOT / "web" / "public" / "data"
FORMAT_76 = {"teams": 76, "autos": 32, "at_large": 44, "play_auto": 12, "play_al": 12}
FORMAT_68 = {"teams": 68, "autos": 32, "at_large": 36, "play_auto": 4, "play_al": 4}


def current_season(today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    return today.year + 1 if today.month >= 8 else today.year


def _r(x, nd=3):
    if x is None:
        return None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if math.isnan(x) else round(float(x), nd)
    return x


def _write(name: str, obj) -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / name).write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {name} ({(SITE / name).stat().st_size / 1e3:.0f} KB)")


# --------------------------------------------------------------------------- history


def history_seasons() -> dict[int, dict]:
    S = {}
    for s in H.SEASONS:
        g = H.season_games(s)
        t = H.season_teams(s)
        conf = dict(zip(t.team, t.conf))
        out = R.rate(g, t.team.tolist(), conf)
        S[s] = {"teams": out["teams"], "sel": H.selection(s), "names": dict(zip(t.team, t.name)),
                "games": g, "hca": out["hca"], "sd": out["sd"]}
    return S


def fit_and_backtest(S: dict[int, dict]) -> tuple[M.CommitteeModel, dict, dict]:
    report, loo = [], {}
    for s in S:
        m = M.CommitteeModel.fit({k: v for k, v in S.items() if k != s})
        sel = S[s]["sel"]
        autos = {c: t for c, t in zip(sel[sel.auto].conf, sel[sel.auto].team)}
        t = S[s]["teams"]
        row = {"season": s}
        for name, sc in (("model", m.scores(t)), ("robot", pd.DataFrame({"sel": -t.net, "seed": -t.net}, index=t.index))):
            order = M.build_field(sc, autos, int((~sel.auto).sum()))
            pred = M.seed_lines(order, set(autos.values()), 4, 4)
            p = M.paymon(pred, sel)
            p["at_large"] = len(set(sel[~sel.auto].team) & (set(pred.index) - set(autos.values())))
            p["at_large_of"] = int((~sel.auto).sum())
            row[name] = p
            if name == "model":
                loo[s] = {"order": order, "lines": pred, "scores": sc}
        report.append(row)
    final = M.CommitteeModel.fit(S)
    return final, {"backtest": report}, loo


def export_history(S, model, loo, espn_map: dict[str, str]) -> None:
    for s, d in S.items():
        t = d["teams"].copy()
        sel = d["sel"].set_index("team")
        sc = loo[s]["scores"]
        Z = model.z(t)
        keep = t.index[(t.net <= 175) | t.index.isin(sel.index)]
        teams = []
        for tid in keep:
            r = t.loc[tid]
            teams.append({
                "id": tid, "espn": espn_map.get(tid), "name": d["names"][tid], "conf": r.conf,
                **_sheet(r), "sel": _r(sc.sel[tid]), "seed": _r(sc.seed[tid]),
                "z": [_r(v, 2) for v in Z.loc[tid]],
                "actual": None if tid not in sel.index else {
                    "seed": int(sel.seed[tid]), "region": sel.region[tid], "playin": bool(sel.playin[tid]),
                    "auto": bool(sel.auto[tid]), "wins": int(sel.wins[tid])},
            })
        g = d["games"]
        keepset = set(keep)
        games = [{"h": r.home, "a": r.away, "hs": int(r.hs), "as": int(r.as_), "n": bool(r.neutral),
                  "c": bool(r.conf), "d": int(r.day)}
                 for r in g.itertuples() if r.home in keepset or r.away in keepset]
        lines = loo[s]["lines"]
        n_auto = int(sel.auto.sum())
        fmt = {**FORMAT_68, "autos": n_auto, "at_large": 68 - n_auto}
        _write(f"cbb_hist_{s}.json", {
            "season": s, "format": fmt, "regions": H.regions(s), "hca": d["hca"], "sd": d["sd"],
            "hasResults": bool((sel.wins > 0).any()),
            "autos": {c: tid for tid, c, a in zip(sel.index, sel.conf, sel.auto) if a},
            "teams": teams, "games": games,
            "model": {"order": loo[s]["order"], "seeds": {k: int(v) for k, v in lines.seed.items()}},
        })


# --------------------------------------------------------------------------- live season


def _sheet(r) -> dict:
    keys = ["adjo", "adjd", "adjem", "adjt", "em_rank", "snet", "net", "w", "l", "cw", "cl",
            "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "q1aw", "q1al", "rnw", "rnl",
            "wab", "wab_rank", "sor_rank", "sos", "sos_rank", "ncsos", "ncsos_rank", "badl", "conf_em",
            "efg", "tovr", "orbr", "ftr", "par3", "d_efg", "d_tovr", "d_orbr", "d_ftr", "d_par3"]
    return {k: _r(r.get(k), 4 if k in ("efg", "tovr", "orbr", "ftr", "par3", "d_efg", "d_tovr", "d_orbr", "d_ftr", "d_par3") else 2)
            for k in keys}


def normalize_espn(games: pd.DataFrame, box: pd.DataFrame, d1: set[str], season: int) -> pd.DataFrame:
    g = games[games.home_id.isin(d1) & games.away_id.isin(d1)].copy()
    start = pd.Timestamp(f"{season - 1}-11-01", tz="UTC")
    out = pd.DataFrame({
        "gid": g.game_id, "day": (pd.to_datetime(g.date, utc=True) - start).dt.days,
        "home": g.home_id, "away": g.away_id, "hs": g.home_pts, "as_": g.away_pts,
        "neutral": g.neutral, "conf": g.conf_game, "done": g.completed,
    })
    if not box.empty:
        b = box.set_index(["game_id", "team_id"])
        for side, col in (("h", "home"), ("a", "away")):
            key = pd.MultiIndex.from_arrays([g.game_id, g[f"{col}_id"]])
            sub = b.reindex(key)
            for k in ("fga", "orb", "tov", "fta", "fgm", "fg3m", "fg3a", "drb"):
                out[f"{side}_{k}"] = sub[k].to_numpy() if k in sub else np.nan
    return out.reset_index(drop=True)


def last_season_prior(espn_teams: pd.DataFrame, S: dict[int, dict], espn_map: dict[str, str]) -> pd.DataFrame:
    """Last season's efficiency, regressed halfway to average, keyed by ESPN id."""
    t = S[max(S)]["teams"]
    mu_o, mu_t = t.adjo.mean(), t.adjt.mean()
    rows = {espn_map[k]: {"adjo": 0.5 * (r.adjo - mu_o), "adjd": 0.5 * (r.adjd - mu_o), "adjt": 0.5 * (r.adjt - mu_t)}
            for k, r in t.iterrows() if k in espn_map}
    return pd.DataFrame.from_dict(rows, orient="index")


def today_autos(t: pd.DataFrame, sc: pd.DataFrame) -> dict[str, str]:
    """If the season ended today: each conference's leader (conference win %, then committee score)."""
    df = t.join(sc)
    df["cpct"] = df.cw / (df.cw + df.cl).replace(0, np.nan)
    df["cpct"] = df.cpct.fillna(0.5)
    out = {}
    for c, grp in df.groupby("conf"):
        out[c] = grp.sort_values(["cpct", "seed"], ascending=False).index[0]
    return out


BOX_COLS = ["fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "ast", "stl", "blk", "tov", "pf"]


def recent_box(games: pd.DataFrame, box: pd.DataFrame) -> dict:
    """Team box scores for recently finished games: {"cols": BOX_COLS, "games": {game: {"h": [...], "a": [...]}}}."""
    out: dict = {"cols": BOX_COLS, "games": {}}
    if box.empty:
        return out
    rec = games[games.game_id.astype(str).isin(recent_done(games.game_id, games.date, games.completed))]
    b = box.set_index(["game_id", "team_id"])
    for r in rec.itertuples():
        row = {}
        for side, tid in (("h", r.home_id), ("a", r.away_id)):
            if (r.game_id, tid) in b.index:
                x = b.loc[(r.game_id, tid)]
                row[side] = [None if pd.isna(x.get(c)) else int(x.get(c)) for c in BOX_COLS]
        if len(row) == 2:
            hl, al = lines_of(getattr(r, "home_lines", None)), lines_of(getattr(r, "away_lines", None))
            if hl and al:
                row["lines"] = {"h": hl, "a": al}
            out["games"][str(r.game_id)] = row
    return out


def build_live(season: int, S, model, espn_map, n_sims: int) -> None:
    raw = DATA / "raw" / "espn_cbb"
    prev = DATA / f"box_cbb_{season}.parquet"
    teams, games, box = espn_cbb.collect_season(season, raw, pd.read_parquet(prev) if prev.exists() else None)
    d1 = set(teams.team_id)
    teams["conf"] = teams.conf_name.map(H.conf_short)
    for name, df in (("teams", teams), ("games", games), ("box", box)):
        df.to_parquet(DATA / f"{name}_cbb_{season}.parquet", index=False)

    g = normalize_espn(games, box, d1, season)
    conf_of = dict(zip(teams.team_id, teams.conf))
    prior = last_season_prior(teams, S, espn_map)
    out = R.rate(g, teams.team_id.tolist(), conf_of, prior=prior)
    t, hca, sd = out["teams"], out["hca"], out["sd"]

    sc = model.scores(t)
    autos = today_autos(t, sc)
    order_today = M.build_field(sc, autos, FORMAT_76["at_large"])

    done = g.done.sum()
    sim = P.simulate(g, t, model, hca, sd, n_sims=n_sims)
    pj = sim["teams"]
    # Projected Selection Sunday résumé (average over sims) → projected scores + field.
    proj_t = t.copy()
    for c in P.COUNT_COLS + ["wab"]:
        proj_t[c] = pj[f"proj_{c}"]
    proj_t["badl"] = proj_t.q3l + proj_t.q4l
    for c in ("net", "sor_rank", "em_rank"):
        proj_t[c] = pj[f"proj_{c}"].clip(lower=1)
    proj_sc = model.scores(proj_t)
    proj_autos = {c: odds.index[0] for c, odds in sim["champ_odds"].items()}
    order_proj = M.build_field(proj_sc, proj_autos, FORMAT_76["at_large"])

    # overall records including non-D-I games
    fin = games[games.completed]
    rec = {}
    for r in fin.itertuples():
        for me, op, mp, opp in ((r.home_id, r.away_id, r.home_pts, r.away_pts), (r.away_id, r.home_id, r.away_pts, r.home_pts)):
            if me in d1:
                w, l = rec.get(me, (0, 0))
                rec[me] = (w + (mp > opp), l + (mp < opp))
    home = games[~games.neutral & games.home_id.isin(d1)]
    arena = home.groupby("home_id").venue.agg(lambda s: s.mode().iat[0] if s.notna().any() else None)

    Z, PZ = model.z(t), model.z(proj_t)
    team_rows = []
    colors = team_colors(games)
    for r in teams.itertuples():
        tid = r.team_id
        tr = t.loc[tid]
        p = pj.loc[tid]
        team_rows.append({
            "id": tid, "name": r.short, "full": r.team, "abbr": r.abbr, "mascot": r.mascot,
            "logo": r.logo, "conf": r.conf, "confName": r.conf_name, "state": r.state, "city": r.city,
            "arena": arena.get(tid), "ow": int(rec.get(tid, (0, 0))[0]), "ol": int(rec.get(tid, (0, 0))[1]),
            "color": colors.get(tid, (None, None))[0], "alt": colors.get(tid, (None, None))[1],
            **_sheet(tr), "sel": _r(sc.sel[tid]), "seed": _r(sc.seed[tid]),
            "z": [_r(v, 2) for v in Z.loc[tid]],
            "proj": {"bid": _r(p.p_bid), "auto": _r(p.p_auto), "playin": _r(p.p_playin),
                     "avgSeed": _r(p.avg_seed, 2), "lines": [_r(p[f"s{i}"]) for i in range(1, 17)],
                     "w": _r(p.proj_w, 1), "l": _r(p.proj_l, 1), "wab": _r(p.proj_wab, 2),
                     "q1w": _r(p.proj_q1w, 1), "q1l": _r(p.proj_q1l, 1), "net": _r(p.proj_net, 1),
                     "sel": _r(proj_sc.sel[tid]), "seed": _r(proj_sc.seed[tid]),
                     "z": [_r(v, 2) for v in PZ.loc[tid]], "emEnd": _r(p.em_end, 2), "emSd": _r(p.em_end_sd, 2)},
            "co": {"pw": _r(p.conf_pw, 2), "pl": _r(p.conf_pl, 2), "first": _r(p.conf_first), "top": _r(p.conf_top),
                   "avgSeed": _r(p.conf_avg_seed, 2),
                   "seeds": [_r(v) for v in sim["seed_dist"][tid][: int((teams.conf == r.conf).sum())]],
                   "reach": [_r(v) for v in sim["reach"].get(tid, [])]},
        })
    game_rows = [{"id": r.game_id, "d": r.date, "h": r.home_id, "a": r.away_id,
                  "hn": r.home_name, "an": r.away_name, "hs": _r(r.home_pts), "as": _r(r.away_pts),
                  "n": bool(r.neutral), "c": bool(r.conf_game), "done": bool(r.completed),
                  "note": r.note, "city": r.venue_city, "st": r.venue_state}
                 for r in games.itertuples()]
    _write(f"cbb_{season}.json", {
        "season": season, "updated": dt.datetime.now().isoformat(timespec="minutes"),
        "format": FORMAT_76, "hca": hca, "sd": sd, "sims": n_sims,
        "gamesPlayed": int(done), "gamesLeft": int((~g.done).sum()),
        "teams": team_rows, "games": game_rows,
        "stakes": carry_stakes(SITE / f"cbb_{season}.json", sim["stakes"],
                               recent_done(games.game_id, games.date, games.completed)),
        "box": recent_box(games, box),
        "conferences": {c: {**{k: v for k, v in f.items()}, "rounds": [{"enter": r_["enter"], "games": r_["games"], **({"reseed": True} if r_.get("reseed") else {})} for r_ in C.rounds_of(f)]}
                        for c, f in sim["formats"].items()},
        "today": {"order": order_today, "autos": autos},
        "projected": {"order": order_proj, "autos": proj_autos,
                      "champOdds": {c: {k: _r(v) for k, v in odds.head(5).items()} for c, odds in sim["champ_odds"].items()}},
    })
    summary = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "season": season,
               "teams": len(teams), "games": len(games), "final": int(games.completed.sum()),
               "box_scores": int(box.game_id.nunique()) if not box.empty else 0,
               "top5_net": t.sort_values("net").index[:5].map(dict(zip(teams.team_id, teams.short))).tolist()}
    (DATA / f"last_run_cbb_{season}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=None)
    ap.add_argument("--history", action="store_true", help="also rewrite the past-season files")
    ap.add_argument("--sims", type=int, default=1000)
    args = ap.parse_args()
    run(args.season, args.history, args.sims)


def run(season: int | None = None, history: bool = False, sims: int = 1000) -> None:
    season = season or current_season()

    snap = DATA / "trained_cbb.pkl.gz"
    hist_files = all((SITE / f"cbb_hist_{s}.json").exists() for s in H.SEASONS)
    if snap.exists() and hist_files and not history:
        # Past seasons and the fitted committee model only change once a year: reuse the snapshot,
        # so the nightly job needs neither the Kaggle files nor a refit.
        with gzip.open(snap, "rb") as fh:
            S, model, report, espn_map = pickle.load(fh)
    else:
        S = history_seasons()
        model, report, loo = fit_and_backtest(S)
        espn_teams = pd.read_parquet(DATA / f"teams_cbb_{season}.parquet") if (DATA / f"teams_cbb_{season}.parquet").exists() \
            else espn_cbb.fetch_teams(season)
        espn_map = H.espn_id_map(espn_teams)
        if history or not hist_files:
            export_history(S, model, loo, espn_map)
        with gzip.open(snap, "wb") as fh:
            pickle.dump(({k: {"teams": v["teams"]} for k, v in S.items()}, model, report, espn_map), fh)
    _write("cbb_model.json", {**model.to_json(), **report,
                              "trainedOn": list(S), "updated": dt.date.today().isoformat()})
    build_live(season, S, model, espn_map, sims)


if __name__ == "__main__":
    main()
