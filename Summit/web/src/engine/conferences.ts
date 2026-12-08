/** Conference résumés built from games outside conference play, plus a head-to-head matrix. */
import type { Record3, TeamRating } from "./rating";

export interface ConfStats {
  conf: string;
  confName: string;
  confId: string | null;
  teams: number;
  score: number; // mean member rating (0–100); FCS = bucket rating
  rating: number; // mean member rating in points vs average FBS team
  overall: Record3; // all non-conference games (vs FBS + FCS)
  vsFbs: Record3;
  vsFcs: Record3;
  home: Record3;
  road: Record3;
  neutral: Record3;
  pdPerGame: number;
  sos: number; // mean opponent rating in those games
  bestWin: { team: TeamRating; opp: TeamRating } | null;
}

export const GROUP_ORDER_LAST = ["Ind", "FCS"];

const rec = (): Record3 => ({ w: 0, l: 0 });

export function conferenceStats(all: TeamRating[]) {
  const byId = new Map(all.map((t) => [t.team.id, t]));
  const groups = new Map<string, TeamRating[]>();
  for (const t of all) groups.set(t.team.conf, [...(groups.get(t.team.conf) ?? []), t]);

  const stats: ConfStats[] = [];
  const matrix = new Map<string, Map<string, Record3>>(); // row conf → col conf → row's record

  for (const [conf, members] of groups) {
    const s: ConfStats = {
      conf, confName: members[0]!.team.confName, confId: conf === "FCS" ? null : members[0]!.team.confId,
      teams: conf === "FCS" ? 0 : members.length,
      score: members.reduce((a, t) => a + t.score, 0) / members.length,
      rating: members.reduce((a, t) => a + t.rating, 0) / members.length,
      overall: rec(), vsFbs: rec(), vsFcs: rec(), home: rec(), road: rec(), neutral: rec(),
      pdPerGame: 0, sos: 0, bestWin: null,
    };
    const row = new Map<string, Record3>();
    let pd = 0, oppSum = 0, n = 0;
    for (const t of members) {
      for (const g of t.games) {
        const opp = byId.get(g.oppId)!;
        const oppConf = opp.team.conf;
        const cell = row.get(oppConf) ?? rec();
        g.win ? cell.w++ : cell.l++;
        row.set(oppConf, cell);
        // Résumé numbers only count games outside the conference (Ind/FCS: every game is "outside").
        if (oppConf === conf && conf !== "Ind") continue;
        const bump = (x: Record3) => (g.win ? x.w++ : x.l++);
        bump(s.overall);
        bump(opp.team.fbs ? s.vsFbs : s.vsFcs);
        bump(g.site === "H" ? s.home : g.site === "A" ? s.road : s.neutral);
        pd += g.pf - g.pa;
        oppSum += opp.score;
        n++;
        if (g.win && opp.team.fbs && (!s.bestWin || opp.score > s.bestWin.opp.score)) s.bestWin = { team: t, opp };
      }
    }
    s.pdPerGame = n ? pd / n : 0;
    s.sos = n ? oppSum / n : 0;
    stats.push(s);
    matrix.set(conf, row);
  }

  const main = stats.filter((s) => !GROUP_ORDER_LAST.includes(s.conf)).sort((a, b) => b.score - a.score);
  const tail = GROUP_ORDER_LAST.map((c) => stats.find((s) => s.conf === c)).filter((s): s is ConfStats => !!s);
  return { stats: [...main, ...tail], matrix };
}
