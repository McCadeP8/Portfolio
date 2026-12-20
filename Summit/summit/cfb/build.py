"""Build everything the College Football Playoff side of the site needs.

    python -m summit.cfb.build              # live season (+ history files if missing)
    python -m summit.cfb.build --history    # rebuild the 2021-2025 history files too

Outputs in web/public/data/:
  cfb_{season}.json        live season: teams, résumés, advanced stats, games, committee rankings,
                           the model's field (today + projected) and the real field once announced
  cfb_model.json           committee model weights + leave-one-season-out backtest
  cfb_hist_{year}.json     one past season as the committee saw it on selection day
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

from summit.stakes import STAKE_DAYS, carry_stakes, game_stakes, lines_of, recent_done, team_colors
from summit.cfb import history as H
from summit.cfb import model as M
from summit.cfb import ratings as R
from summit.ingest import espn_cfb

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
SITE = ROOT / "web" / "public" / "data"


def current_season(today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    return today.year if today.month >= 7 else today.year - 1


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


def normalize(g: pd.DataFrame, box: pd.DataFrame | None = None) -> pd.DataFrame:
    g = g[(g.home_id != "TBD") & (g.away_id != "TBD")]
    out = pd.DataFrame({
        "gid": g.game_id, "date": g.start_utc, "home": g.home_id, "away": g.away_id,
        "hs": g.home_pts, "as_": g.away_pts, "neutral": g.neutral_site.astype(bool),
        "conf": g.conference_game.astype(bool), "done": g.completed.astype(bool),
    })
    if box is not None and not box.empty:
        b = box.drop_duplicates(["game_id", "home_away"]).set_index(["game_id", "home_away"])
        cols = {"yds": "total_yards", "pyds": "net_passing_yards", "patt": "pass_att", "ryds": "rushing_yards",
                "ratt": "rushing_attempts", "c3": "third_down_conv", "a3": "third_down_att", "to": "turnovers",
                "pen": "penalties", "top": "possession_sec"}
        for side, ha in (("h", "home"), ("a", "away")):
            sub = b.reindex(pd.MultiIndex.from_arrays([g.game_id, [ha] * len(g)]))
            for k, c in cols.items():
                out[f"{side}_{k}"] = pd.to_numeric(sub[c], errors="coerce").to_numpy()
            out[f"{side}_plays"] = out[f"{side}_patt"] + out[f"{side}_ratt"]
    return out.reset_index(drop=True)


def home_venues(g: pd.DataFrame) -> pd.DataFrame:
    """Each team's usual home stadium (most common non-neutral home venue)."""
    d = g[~g.neutral_site.astype(bool)]
    rows = {}
    for tid, grp in d.groupby("home_id"):
        v = grp.venue.mode()
        if len(v):
            r = grp[grp.venue == v.iat[0]].iloc[0]
            rows[tid] = {"venue": r.venue, "city": r.venue_city, "state": r.venue_state}
    return pd.DataFrame.from_dict(rows, orient="index")


def playoff_sites(g: pd.DataFrame) -> list[dict]:
    """The playoff schedule (from ESPN): one entry per game with round, bowl, stadium and date."""
    out = []
    for r in H.playoff_games(g).itertuples():
        note = r.notes or ""
        rnd = 4 if "National Championship" in note else 3 if "Semifinal" in note else 2 if "Quarterfinal" in note else 1
        bowl = note.split(" at the ")[-1] if " at the " in note else None
        out.append({"round": rnd, "bowl": bowl, "venue": r.venue, "city": r.venue_city, "st": r.venue_state,
                    "date": r.start_utc, "home": r.home_id, "away": r.away_id,
                    "hs": _r(r.home_pts), "as": _r(r.away_pts), "done": bool(r.completed), "note": note})
    return sorted(out, key=lambda x: (x["round"], x["date"]))


# --------------------------------------------------------------------------- team sheet

SHEET_KEYS = ["power", "adjo", "adjd", "winrating", "index", "idx", "pow_rank", "w", "l", "cw", "cl",
              "q1w", "q1l", "q2w", "q2l", "q3w", "q3l", "q4w", "q4l", "t10w", "t10l", "t25w", "t25l",
              "rnw", "rnl", "fcsw", "fcsl", "wab", "wab_rank", "sor_rank", "sos", "sos_rank", "ncsos", "ncsos_rank",
              "badl", "conf_pw", "champ"]
BOX_KEYS = ["ypp", "d_ypp", "adj_ypp", "adj_dypp", "ypa", "d_ypa", "ypr", "d_ypr", "third", "d_third",
            "tomargin", "pen", "top", "pass_rate"]


def _sheet(r) -> dict:
    d = {k: _r(r.get(k), 2) for k in SHEET_KEYS}
    for k in BOX_KEYS:
        d[k] = _r(r.get(k), 4) if k in r else None
    return d


def rank_paths(rankings: list[dict]) -> dict[str, list]:
    """team -> [[week, rank or null], ...] across the committee's weekly releases."""
    out: dict[str, list] = {}
    for i, rk in enumerate(rankings):
        for pos, tid in rk["ranks"]:
            out.setdefault(tid, [None] * len(rankings))[i] = pos
    return out


# --------------------------------------------------------------------------- history


def history_seasons() -> dict[int, dict]:
    S = {}
    for s in H.SEASONS:
        d = H.season(s)
        champs = set(d["champs"].values())
        out = R.rate(normalize(d["pre"]), d["teams"].team_id.tolist(), d["conf_of"], champs)
        t = out["teams"]
        S[s] = {**d, "teams_raw": d["teams"], "teams": t, "h2h": M.h2h_table(out["log"]), "champset": champs,
                "hca": out["hca"], "sd": out["sd"]}
    return S


def reference_seeds(s: dict, season: int) -> dict[str, int]:
    """Real seeds in the 12-team era; before 2024, the 12-team field today's rules would have made
    from the committee's real final ranking."""
    if s["seeds"]:
        return s["seeds"]
    t = s["teams"]
    order = sorted(s["final"], key=s["final"].get) + [x for x in t.sort_values("idx").index if x not in s["final"]]
    return {x: i + 1 for i, x in enumerate(M.build_field(order, s["champset"], M.rules_for(season)))}


def fit_and_backtest(S: dict[int, dict]):
    report, loo = [], {}
    for s in S:
        m = M.CommitteeModel.fit({k: v for k, v in S.items() if k != s})
        t = S[s]["teams"]
        seeds = reference_seeds(S[s], s)
        row = {"season": s, "format": "12-team" if S[s]["seeds"] else "4-team (graded as 12)"}
        for name, order in (("model", m.rank(t, S[s]["h2h"])), ("robot", list(t.sort_values("idx").index))):
            field = M.build_field(order, S[s]["champset"], M.rules_for(s))
            row[name] = M.score_vs(order, field, S[s]["final"], seeds)
            if name == "model":
                loo[s] = {"order": order, "field": field, "scores": m.scores(t)}
        report.append(row)
    return M.CommitteeModel.fit(S), report, loo


def export_history(S, model, loo) -> None:
    for s, d in S.items():
        t = d["teams"]
        raw = d["teams_raw"].set_index("team_id")
        seeds = reference_seeds(d, s)
        Z = model.z(t)
        sc = loo[s]["scores"]
        venues = home_venues(d["games"])
        paths = rank_paths(d["rankings"])
        teams = []
        for tid in t.index:
            r = t.loc[tid]
            v = venues.loc[tid] if tid in venues.index else None
            teams.append({
                "id": tid, "name": raw.short_name[tid], "full": raw.team[tid], "abbr": raw.abbr[tid],
                "conf": r.conf, "state": None if v is None else v.state,
                "venue": None if v is None else v.venue, "city": None if v is None else v.city,
                **_sheet(r), "score": _r(sc[tid]), "z": [_r(x, 2) for x in Z.loc[tid]],
                "cfp": d["final"].get(tid), "path": paths.get(tid),
                "actual": None if tid not in seeds else {"seed": int(seeds[tid]), "wins": d["wins"].get(tid)},
            })
        g = normalize(d["pre"])
        games = [{"h": r.home, "a": r.away, "hs": int(r.hs), "as": int(r.as_), "n": bool(r.neutral), "c": bool(r.conf), "d": r.date[:10]}
                 for r in g.itertuples() if r.done]
        _write(f"cfb_hist_{s}.json", {
            "season": s, "rules": M.rules_for(s), "twelve": bool(d["seeds"]), "hca": d["hca"], "sd": d["sd"],
            "selection": d["selection_date"], "champs": d["champs"],
            "weeks": [rk["week"] for rk in d["rankings"]],
            "hasResults": bool(d["seeds"]) and len(d["wins"]) >= 12,
            "sites": playoff_sites(d["games"]) if d["seeds"] else [],
            "teams": teams, "games": games,
            "model": {"order": loo[s]["order"][:40], "field": loo[s]["field"]},
        })


# --------------------------------------------------------------------------- live season


def _remaining_title_games(g: pd.DataFrame, conf_of: dict[str, str], champs: dict[str, str]) -> list[str]:
    confs = pd.Series(conf_of).value_counts()
    return [c for c, n in confs.items() if n >= 6 and c not in ("Ind",) and c not in champs]


def simulate(g: pd.DataFrame, t: pd.DataFrame, log: pd.DataFrame, model: M.CommitteeModel, h2h: dict,
             hca: float, sd: float, fcs_pw: float, champs: dict[str, str], conf_of: dict[str, str],
             season: int, n_sims: int, seed: int = 7) -> dict | None:
    """Play out the rest of the regular season + conference title games n_sims times. In each
    simulated season the committee model ranks the teams and the CFP rules pick the field."""
    left = g[~g.done & (g.home.isin(t.index) | g.away.isin(t.index))]
    title_confs = _remaining_title_games(g, conf_of, champs)
    title_games = M.format_for(season)["titleGames"]
    if left.empty and (not title_confs or not title_games):
        return None
    rng = np.random.default_rng(seed)
    progress = g.done.mean()
    pw = t.power.copy()
    pw["FCS"] = fcs_pw
    rank = t.idx
    bubble_pw = t.power[t.sort_values("idx").index[R.BUBBLE_RANK - 1]]
    top25_pw = t.power[t.sort_values("idx").index[R.TOP25_RANK - 1]]

    teams = list(t.index)
    pos = {x: i for i, x in enumerate(teams)}
    cnt = {k: np.zeros((n_sims, len(teams))) for k in ("w", "l", "q1w", "q2w", "q3l", "q4l", "rnw", "cw", "cl", "wab", "sor", "champ")}
    field_n = np.zeros(len(teams))
    bye_n = np.zeros(len(teams))
    fmt = M.format_for(season)
    seed_n = np.zeros((len(teams), fmt["teams"]))
    champ_wins: dict[str, dict[str, int]] = {}

    def credit(si, team, opp, loc, won, conf_game):
        if team not in pos:
            return
        j = pos[team]
        orank = rank.get(opp, 999)
        q = R.quad_of(np.array([orank]), np.array([loc]))[0]
        cnt["w" if won else "l"][si, j] += 1
        if won and q == 1:
            cnt["q1w"][si, j] += 1
        if won and q == 2:
            cnt["q2w"][si, j] += 1
        if not won and q == 3:
            cnt["q3l"][si, j] += 1
        if not won and q == 4:
            cnt["q4l"][si, j] += 1
        if won and loc <= 0:
            cnt["rnw"][si, j] += 1
        if conf_game:
            cnt["cw" if won else "cl"][si, j] += 1
        e = hca * loc
        cnt["wab"][si, j] += won - R.win_prob(bubble_pw - pw.get(opp, fcs_pw) + e, sd)
        cnt["sor"][si, j] += won - R.win_prob(top25_pw - pw.get(opp, fcs_pw) + e, sd)

    drift_sd = 4.0 * (1 - progress)
    # games in the next week between two FBS teams: record each result for the win/lose splits
    left = left.reset_index(drop=True)
    day = (pd.to_datetime(left.date, utc=True) - pd.to_datetime(left.date, utc=True).min()).dt.days
    watch = left[(day <= STAKE_DAYS) & left.home.isin(pos) & left.away.isin(pos)].assign(day=day)
    watch_k = {k: j for j, k in enumerate(watch.index)}
    home_won = np.zeros((n_sims, len(watch)), dtype=bool)
    in_field = np.zeros((n_sims, len(teams)))
    has_bye = np.zeros((n_sims, len(teams)))
    seed_of = np.zeros((n_sims, len(teams)), dtype=int)
    for si in range(n_sims):
        p_now = pw + rng.normal(0, drift_sd, len(pw))
        for k, r in enumerate(left.itertuples()):
            loc = 0 if r.neutral else 1
            m = p_now.get(r.home, fcs_pw) - p_now.get(r.away, fcs_pw) + hca * loc
            hw = rng.random() < 0.5 * (1 + math.erf(m / (sd * math.sqrt(2))))
            if k in watch_k:
                home_won[si, watch_k[k]] = hw
            credit(si, r.home, r.away, loc, hw, r.conf)
            credit(si, r.away, r.home, -loc, not hw, r.conf)
        sim_champs = dict(champs)
        for c in title_confs:
            mem = [x for x in teams if conf_of.get(x) == c]
            cw = t.cw.reindex(mem) + cnt["cw"][si, [pos[x] for x in mem]]
            cl = t.cl.reindex(mem) + cnt["cl"][si, [pos[x] for x in mem]]
            pct = (cw / (cw + cl).replace(0, 1)) + 1e-3 * p_now.reindex(mem)
            a, b = pct.sort_values(ascending=False).index[:2]
            if title_games:
                m = p_now[a] - p_now[b]
                aw = rng.random() < 0.5 * (1 + math.erf(m / (sd * math.sqrt(2))))
                win, lose = (a, b) if aw else (b, a)
                credit(si, win, lose, 0, True, False)
                credit(si, lose, win, 0, False, False)
            else:
                # no title game: the standings leader (ties broken by rating, a stand-in for tiebreakers)
                win = a
            sim_champs[c] = win
            champ_wins.setdefault(c, {})
            champ_wins[c][win] = champ_wins[c].get(win, 0) + 1
        for c, x in sim_champs.items():
            if x in pos:
                cnt["champ"][si, pos[x]] = 1
        st = t.copy()
        for k in ("w", "l", "rnw", "wab"):
            st[k] = t[k] + cnt[k][si]
        st["q1w"] = t.q1w + cnt["q1w"][si]
        st["q2w"] = t.q2w + cnt["q2w"][si]
        st["badl"] = t.badl + cnt["q3l"][si] + cnt["q4l"][si]
        st["sor_rank"] = pd.Series(t.sor_raw + cnt["sor"][si], index=t.index).rank(ascending=False, method="min")
        st["champ"] = cnt["champ"][si]
        order = M.order_with_h2h(model.scores(st), h2h, model.w_h2h)
        field = M.build_field(order, set(sim_champs.values()), "2025", fmt["teams"], fmt["champs"])
        for k, x in enumerate(field):
            j = pos[x]
            field_n[j] += 1
            seed_n[j, k] += 1
            in_field[si, j] = 1
            seed_of[si, j] = k + 1
            if k < fmt["byes"]:
                bye_n[j] += 1
                has_bye[si, j] = 1

    proj = t.copy()
    for k in ("w", "l", "rnw", "wab", "cw", "cl"):
        proj[k] = t[k] + cnt[k].mean(0)
    proj["q1w"] = t.q1w + cnt["q1w"].mean(0)
    proj["q2w"] = t.q2w + cnt["q2w"].mean(0)
    proj["badl"] = t.badl + (cnt["q3l"] + cnt["q4l"]).mean(0)
    proj["sor_rank"] = pd.Series(t.sor_raw + cnt["sor"].mean(0), index=t.index).rank(ascending=False, method="min")
    proj["champ"] = t.champ + cnt["champ"].mean(0)
    odds = {c: dict(sorted(((k, v / n_sims) for k, v in d.items()), key=lambda kv: -kv[1])) for c, d in champ_wins.items()}
    proj_champs = dict(champs) | {c: next(iter(d)) for c, d in odds.items()}
    proj["champ"] = proj.index.isin(set(proj_champs.values())).astype(float)
    stakes = game_stakes(watch, home_won, pos, np.array([None] * len(teams)),
                         {"field": in_field, "bye": has_bye, "champ": cnt["champ"]}, {"seed": seed_of}, {})
    return {"field": field_n / n_sims, "bye": bye_n / n_sims, "seeds": seed_n / n_sims, "proj": proj,
            "champOdds": odds, "projChamps": proj_champs, "w": proj.w, "l": proj.l, "cw": proj.cw, "cl": proj.cl,
            "stakes": stakes}


def last_season_prior(S: dict[int, dict]) -> pd.Series:
    t = S[max(S)]["teams"]
    return 0.4 * t.power


BOX_COLS = {"yds": "total_yards", "pass": "net_passing_yards", "rush": "rushing_yards", "fd": "first_downs",
            "c3": "third_down_conv", "a3": "third_down_att", "to": "turnovers", "pen": "penalties",
            "peny": "penalty_yards", "top": "possession_sec", "patt": "pass_att", "ratt": "rushing_attempts"}


def recent_box(sched: pd.DataFrame, team_games: pd.DataFrame) -> dict:
    """Team box scores for recently finished games: {"cols": [...], "games": {game: {"h": [...], "a": [...]}}}."""
    out: dict = {"cols": list(BOX_COLS), "games": {}}
    if team_games.empty:
        return out
    ids = set(recent_done(sched.game_id, sched.start_utc, sched.completed))
    b = team_games[team_games.game_id.astype(str).isin(ids)].drop_duplicates(["game_id", "home_away"])
    for gid, grp in b.groupby("game_id"):
        row = {}
        for r in grp.to_dict("records"):
            vals = [pd.to_numeric(r.get(c), errors="coerce") for c in BOX_COLS.values()]
            row["h" if r["home_away"] == "home" else "a"] = [None if pd.isna(v) else round(float(v), 1) for v in vals]
        if len(row) == 2:
            g = sched[sched.game_id.astype(str) == str(gid)]
            if not g.empty and "home_q_scores" in g:
                hl, al = lines_of(g.home_q_scores.iat[0]), lines_of(g.away_q_scores.iat[0])
                if hl and al:
                    row["lines"] = {"h": hl, "a": al}
            out["games"][str(gid)] = row
    return out


def build_live(season: int, S, model, sims: int) -> None:
    raw = DATA / "raw" / "espn_cfb"
    prev = [DATA / f"{n}_cfb_{season}.parquet" for n in ("games", "team_games")]
    known = tuple(pd.read_parquet(f) for f in prev) if all(f.exists() for f in prev) else None
    teams, games, team_games = espn_cfb.collect_season(season, raw, known=known)
    teams.to_parquet(DATA / f"teams_cfb_{season}.parquet", index=False)
    games.to_parquet(DATA / f"games_cfb_{season}.parquet", index=False)
    team_games.to_parquet(DATA / f"team_games_cfb_{season}.parquet", index=False)

    fbs_t = teams[teams.is_fbs].copy()
    fbs_t["conf"] = [H.conf_short(c, a) for c, a in zip(fbs_t.conference, fbs_t.conference_abbr)]
    conf_of = dict(zip(fbs_t.team_id, fbs_t.conf))
    fbs = set(fbs_t.team_id)
    # full schedule incl. unplayed playoff games (collect_season drops unplayed postseason)
    sched = H.season_games(season, fbs)
    rankings = H.cfp_rankings(season, refresh=True)
    seeds = H.cfp_seeds(season, refresh=True)
    final = {tid: rk for rk, tid in rankings[-1]["ranks"]} if rankings else {}
    selected = bool(seeds)
    cut = rankings[-1]["date"] if selected else None

    reg = games[games.season_type == "regular"]
    reg_sched = sched[sched.season_type == "regular"]
    if cut:
        reg, reg_sched = reg[reg.start_utc <= cut], reg_sched[reg_sched.start_utc <= cut]
    champs = H.champions(games, conf_of, cut)
    g = normalize(reg, team_games)
    # unplayed regular-season games (only from the schedule; the box table has none)
    upcoming = normalize(reg_sched[~reg_sched.completed & ~reg_sched.game_id.isin(g.gid)])
    g_all = pd.concat([g, upcoming], ignore_index=True)

    out = R.rate(g_all, fbs_t.team_id.tolist(), conf_of, set(champs.values()), prior=last_season_prior(S))
    t, hca, sd = out["teams"], out["hca"], out["sd"]
    h2h = M.h2h_table(out["log"])
    sc = model.scores(t)
    order_today = model.rank(t, h2h)
    # today's champions: real ones, else each conference's current leader
    today_champs = dict(champs)
    for c, grp in t.groupby("conf"):
        if c not in today_champs and c != "Ind" and len(grp) >= 6:
            pct = grp.cw / (grp.cw + grp.cl).replace(0, 1)
            today_champs[c] = (pct + 1e-3 * sc.reindex(grp.index)).idxmax()
    fmt = M.format_for(season)
    field_today = M.build_field(order_today, set(today_champs.values()), "2025", fmt["teams"], fmt["champs"])

    sim = simulate(g_all, t, out["log"], model, h2h, hca, sd, out["fcs"], champs, conf_of, season, sims)
    if sim:
        proj_t = sim["proj"]
        proj_sc = model.scores(proj_t)
        order_proj = M.order_with_h2h(proj_sc, h2h, model.w_h2h)
        proj_champs = sim["projChamps"]
        field_proj = M.build_field(order_proj, set(proj_champs.values()), "2025", fmt["teams"], fmt["champs"])
    else:
        proj_t, proj_sc, order_proj, proj_champs, field_proj = t, sc, order_today, today_champs, field_today

    venues = home_venues(games)
    paths = rank_paths(rankings)
    fin = games[games.completed]
    rec: dict[str, list[int]] = {}
    for r in fin.itertuples():
        for me, mp, op in ((r.home_id, r.home_pts, r.away_pts), (r.away_id, r.away_pts, r.home_pts)):
            if me in fbs:
                rec.setdefault(me, [0, 0])[0 if mp > op else 1] += 1
    Z, PZ = model.z(t), model.z(proj_t)
    pos = {x: i for i, x in enumerate(t.index)}
    wins = H.playoff_wins(sched)
    team_rows = []
    colors = team_colors(sched)
    for r in fbs_t.itertuples():
        tid = r.team_id
        tr = t.loc[tid]
        v = venues.loc[tid] if tid in venues.index else None
        j = pos[tid]
        nt = fmt["teams"]
        proj = {"field": 1.0 if tid in field_proj else 0.0, "bye": 1.0 if tid in field_proj[: fmt["byes"]] else 0.0,
                "seeds": [1.0 if field_proj.index(tid) == k else 0.0 for k in range(nt)] if tid in field_proj else [0.0] * nt,
                "w": _r(tr.w, 1), "l": _r(tr.l, 1), "cw": _r(tr.cw, 1), "cl": _r(tr.cl, 1),
                "title": 1.0 if champs.get(conf_of[tid]) == tid else 0.0}
        if sim:
            proj = {"field": _r(sim["field"][j]), "bye": _r(sim["bye"][j]), "seeds": [_r(x) for x in sim["seeds"][j]],
                    "w": _r(sim["w"][tid], 1), "l": _r(sim["l"][tid], 1),
                    "cw": _r(sim["cw"][tid], 1), "cl": _r(sim["cl"][tid], 1),
                    "title": 1.0 if champs.get(conf_of[tid]) == tid
                    else _r(sim["champOdds"].get(conf_of[tid], {}).get(tid, 0.0))}
        team_rows.append({
            "id": tid, "name": r.short_name, "full": r.team, "abbr": r.abbr, "mascot": r.mascot, "logo": r.logo,
            "conf": conf_of[tid], "confName": r.conference,
            "color": colors.get(tid, (None, None))[0], "alt": colors.get(tid, (None, None))[1],
            "state": None if v is None else v.state, "venue": None if v is None else v.venue, "city": None if v is None else v.city,
            "ow": rec.get(tid, [0, 0])[0], "ol": rec.get(tid, [0, 0])[1],
            **_sheet(tr), "score": _r(sc[tid]), "z": [_r(x, 2) for x in Z.loc[tid]],
            "cfp": final.get(tid), "path": paths.get(tid),
            "actual": None if tid not in seeds else {"seed": int(seeds[tid]), "wins": wins.get(tid)},
            "proj": {**proj, "score": _r(proj_sc[tid]), "z": [_r(x, 2) for x in PZ.loc[tid]]},
        })
    game_rows = [{"id": r.game_id, "d": r.start_utc, "h": r.home_id, "a": r.away_id, "hn": r.home_name, "an": r.away_name,
                  "hs": _r(r.home_pts), "as": _r(r.away_pts), "n": bool(r.neutral_site), "c": bool(r.conference_game),
                  "done": bool(r.completed), "post": r.season_type == "postseason", "note": r.notes}
                 for r in sched.itertuples() if r.home_id != "TBD" and r.away_id != "TBD"]
    done = int(g.done.sum())
    _write(f"cfb_{season}.json", {
        "season": season, "updated": dt.datetime.now().isoformat(timespec="minutes"), "format": fmt,
        "hca": hca, "sd": sd, "fcs": out["fcs"], "sims": sims if sim else 0,
        "gamesPlayed": done, "gamesLeft": int(len(upcoming)),
        "selected": selected, "selection": cut, "hasResults": sum(wins.values()) >= fmt["teams"] - 1,
        "weeks": [rk["week"] for rk in rankings], "champs": champs,
        "teams": team_rows, "games": game_rows, "sites": playoff_sites(sched),
        "stakes": carry_stakes(SITE / f"cfb_{season}.json", sim["stakes"] if sim else {},
                               recent_done(sched.game_id, sched.start_utc, sched.completed)),
        "box": recent_box(sched, team_games),
        "today": {"order": order_today[:40], "field": field_today, "champs": today_champs},
        "projected": {"order": order_proj[:40], "field": field_proj, "champs": proj_champs,
                      "champOdds": {c: {k: _r(v) for k, v in list(o.items())[:4]} for c, o in (sim["champOdds"] if sim else {}).items()}},
    })
    summary = {"run_at": dt.datetime.now().isoformat(timespec="seconds"), "season": season,
               "fbs_teams": len(fbs_t), "games": len(games), "final": int(games.completed.sum()),
               "box_scores": int(team_games.game_id.nunique()) if not team_games.empty else 0,
               "selected": selected, "model_field": [dict(zip(fbs_t.team_id, fbs_t.short_name))[x] for x in field_today]}
    (DATA / f"last_run_cfb_{season}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def run(season: int | None = None, history: bool = False, sims: int = 400) -> None:
    season = season or current_season()
    snap = DATA / "trained_cfb.pkl.gz"
    hist_files = all((SITE / f"cfb_hist_{s}.json").exists() for s in H.SEASONS)
    if snap.exists() and hist_files and not history:
        # Past seasons and the fitted committee model only change once a year: reuse the snapshot,
        # so the nightly job doesn't re-pull five seasons from ESPN.
        with gzip.open(snap, "rb") as fh:
            S, model, report = pickle.load(fh)
    else:
        S = history_seasons()
        model, report, loo = fit_and_backtest(S)
        if history or not hist_files:
            export_history(S, model, loo)
        with gzip.open(snap, "wb") as fh:
            pickle.dump(({k: {"teams": v["teams"]} for k, v in S.items()}, model, report), fh)
    _write("cfb_model.json", {**model.to_json(), "backtest": report, "trainedOn": list(S),
                              "updated": dt.date.today().isoformat()})
    build_live(season, S, model, sims)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=None)
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--sims", type=int, default=400)
    a = ap.parse_args()
    run(a.season, a.history, a.sims)


if __name__ == "__main__":
    main()
