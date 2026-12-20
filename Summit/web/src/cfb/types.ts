import type { CfpFormat } from "./playoff";
/** Résumé numbers shared by the live season and past seasons. */
export interface Sheet {
  id: string; name: string; full: string; conf: string;
  abbr?: string; logo?: string | null; espn?: string | null;
  state: string | null; venue: string | null; city: string | null;
  power: number; adjo: number; adjd: number; winrating: number; index: number; idx: number; pow_rank: number;
  w: number; l: number; cw: number; cl: number;
  q1w: number; q1l: number; q2w: number; q2l: number; q3w: number; q3l: number; q4w: number; q4l: number;
  t10w: number; t10l: number; t25w: number; t25l: number; rnw: number; rnl: number; fcsw: number; fcsl: number;
  wab: number; wab_rank: number; sor_rank: number; sos: number; sos_rank: number; ncsos: number; ncsos_rank: number;
  badl: number; conf_pw: number; champ: number;
  ypp: number | null; d_ypp: number | null; adj_ypp: number | null; adj_dypp: number | null;
  ypa: number | null; d_ypa: number | null; ypr: number | null; d_ypr: number | null;
  third: number | null; d_third: number | null; tomargin: number | null; pen: number | null; top: number | null; pass_rate: number | null;
  /** committee model score + standardized features */
  score: number; z: number[];
  /** the committee's own final (or latest) ranking, and its weekly path */
  cfp: number | null; path: (number | null)[] | null;
  actual: null | { seed: number; wins: number | null };
}

export interface LiveTeam extends Sheet {
  mascot: string | null; confName: string; ow: number; ol: number;
  /** ESPN colors, hex without # */
  color?: string | null; alt?: string | null;
  proj: {
    field: number; bye: number; seeds: number[]; w: number; l: number; score: number; z: number[];
    /** projected conference record and conference title odds (older data files lack these) */
    cw?: number; cl?: number; title?: number;
  };
}

export interface LiveGame {
  id: string; d: string; h: string; a: string; hn: string; an: string;
  hs: number | null; as: number | null; n: boolean; c: boolean; done: boolean; post: boolean; note: string | null;
}

export interface Site {
  round: 1 | 2 | 3 | 4; bowl: string | null; venue: string; city: string; st: string | null; date: string;
  home: string; away: string; hs: number | null; as: number | null; done: boolean; note: string;
}

export interface FieldPick { order: string[]; field: string[]; champs: Record<string, string> }

export interface LiveData {
  season: number; updated: string; format?: CfpFormat; hca: number; sd: number; fcs: number; sims: number;
  gamesPlayed: number; gamesLeft: number; selected: boolean; selection: string | null; hasResults: boolean;
  weeks: number[]; champs: Record<string, string>;
  teams: LiveTeam[]; games: LiveGame[]; sites: Site[];
  today: FieldPick;
  projected: FieldPick & { champOdds: Record<string, Record<string, number>> };
  stakes?: Record<string, { h: StakeSplit; a: StakeSplit }>;
  box?: BoxScores;
}

export interface StakeVals { field: number; bye: number; champ: number; seed: number | null }
/** null side: that result came up too rarely in the sims to measure */
export interface StakeSplit { w: StakeVals | null; l: StakeVals | null }
export interface BoxScores { cols: string[]; games: Record<string, { h: (number | null)[]; a: (number | null)[]; lines?: { h: number[]; a: number[] } }> }

export interface HistData {
  season: number; rules: Rules; twelve: boolean; hca: number; sd: number; selection: string;
  champs: Record<string, string>; weeks: number[]; hasResults: boolean; sites: Site[];
  teams: Sheet[];
  games: { h: string; a: string; hs: number; as: number; n: boolean; c: boolean; d: string }[];
  model: { order: string[]; field: string[] };
}

export type Rules = "2024" | "2025";

export interface ModelFeature { key: string; label: string; desc: string; mean: number; sd: number; w: number }
export interface Score {
  field: number; exact: number; within1: number; fieldPts: number; top25: number; close25: number; exact25: number;
  rankPts: number; score: number; max: number; byes: number;
}
export interface ModelData {
  features: ModelFeature[]; h2h: number;
  backtest: { season: number; format: string; model: Score; robot: Score }[];
  trainedOn: number[]; updated: string;
}

export interface LogGame {
  /** game id (live season only): opens the game's preview/recap */
  gid?: string;
  date: string; opp: string | null; oppName: string; loc: "H" | "A" | "N";
  pf: number | null; pa: number | null; done: boolean; win: boolean | null;
  quad: 1 | 2 | 3 | 4; conf: boolean; post?: boolean; note?: string | null; winProb?: number;
}

export interface Universe {
  season: number; label: string; live: boolean; rules: Rules;
  /** playoff format for this season (12 teams through 2026, 24 after) */
  fmt: CfpFormat;
  hca: number; sd: number; fcs: number;
  teams: Sheet[]; byId: Map<string, Sheet>;
  /** conference -> champion (fixed once the title games are played) */
  champs: Record<string, string>; champsFixed: boolean;
  modelOrder: string[]; modelField: string[];
  sites: Site[];
  log: (id: string) => LogGame[];
  /** net head-to-head wins of a over b this season */
  h2h: (a: string, b: string) => number;
  /** the committee's real decisions, when known */
  actual: null | {
    final: Map<string, number>; seeds: Map<string, number>; field: string[];
    wins: Map<string, number> | null; hasResults: boolean; twelve: boolean;
  };
}
