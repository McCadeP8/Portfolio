/** Team-sheet numbers shared by the live season and past seasons. */
export interface Sheet {
  id: string;
  name: string;
  conf: string;
  logo: string | null;
  /** ESPN id (for logos) */
  espn?: string | null;
  state?: string | null;
  adjo: number; adjd: number; adjem: number; adjt: number; em_rank: number;
  snet: number; net: number;
  w: number; l: number; cw: number; cl: number;
  q1w: number; q1l: number; q2w: number; q2l: number; q3w: number; q3l: number; q4w: number; q4l: number;
  q1aw: number; q1al: number; rnw: number; rnl: number;
  wab: number; wab_rank: number; sor_rank: number;
  sos: number; sos_rank: number; ncsos: number; ncsos_rank: number; badl: number; conf_em: number;
  efg: number | null; tovr: number | null; orbr: number | null; ftr: number | null; par3: number | null;
  d_efg: number | null; d_tovr: number | null; d_orbr: number | null; d_ftr: number | null; d_par3: number | null;
  /** committee model scores (selection, seeding) and standardized features */
  sel: number; seed: number; z: number[];
}

export interface LiveTeam extends Sheet {
  full: string; abbr: string; mascot: string | null; confName: string;
  /** ESPN colors, hex without # */
  color?: string | null; alt?: string | null;
  state: string | null; city: string | null; arena: string | null;
  ow: number; ol: number;
  proj: {
    bid: number; auto: number; playin: number; avgSeed: number | null; lines: number[];
    w: number; l: number; wab: number; q1w: number; q1l: number; net: number;
    sel: number; seed: number; z: number[];
    /** expected rating at Selection Sunday and its spread across sims */
    emEnd: number; emSd: number;
  };
  /** conference outlook: projected conference record, first-place share, tournament seed odds, round-by-round odds */
  co: { pw: number; pl: number; first: number; top: number; avgSeed: number; seeds: number[]; reach: number[] };
}

export interface ConfFormat {
  tiers: number[]; campus: number; reseed: boolean; site: string; note?: string; est?: boolean; n: number;
  rounds: { enter: number[]; games: [number, number][]; reseed?: boolean }[];
}

export interface LiveGame {
  id: string; d: string; h: string; a: string; hn: string; an: string;
  hs: number | null; as: number | null; n: boolean; c: boolean; done: boolean;
  note: string | null; city: string | null; st: string | null;
}

export interface Format { teams: number; autos: number; at_large: number; play_auto: number; play_al: number }

export interface FieldPick { order: string[]; autos: Record<string, string> }

export interface LiveData {
  season: number; updated: string; format: Format; hca: number; sd: number; sims: number;
  gamesPlayed: number; gamesLeft: number;
  teams: LiveTeam[]; games: LiveGame[];
  today: FieldPick;
  projected: FieldPick & { champOdds: Record<string, Record<string, number>> };
  conferences: Record<string, ConfFormat>;
  /** each upcoming (and recently finished) game: the team's odds in sims where it wins / loses */
  stakes?: Record<string, { h: StakeSplit; a: StakeSplit }>;
  /** team box scores for recently finished games, columns in box.cols order */
  box?: BoxScores;
}

export interface StakeVals { bid: number; first: number; seed: number | null; champ?: number }
/** null side: that result came up too rarely in the sims to measure */
export interface StakeSplit { w: StakeVals | null; l: StakeVals | null }
export interface BoxScores { cols: string[]; games: Record<string, { h: (number | null)[]; a: (number | null)[]; lines?: { h: number[]; a: number[] } }> }

export interface HistTeam extends Sheet {
  espn: string | null;
  actual: null | { seed: number; region: string; playin: boolean; auto: boolean; wins: number };
}

export interface HistData {
  season: number; format: Format; regions: string[]; hca: number; sd: number; hasResults: boolean;
  autos: Record<string, string>;
  teams: HistTeam[];
  games: { h: string; a: string; hs: number; as: number; n: boolean; c: boolean; d: number }[];
  model: { order: string[]; seeds: Record<string, number> };
}

export interface ModelFeature { key: string; label: string; desc: string; mean: number; sd: number; w_sel: number; w_seed: number }
export interface PaymonScore { teams: number; of: number; exact: number; within1: number; score: number; max: number; at_large: number; at_large_of: number }
export interface ModelData {
  features: ModelFeature[];
  backtest: { season: number; model: PaymonScore; robot: PaymonScore }[];
  trainedOn: number[]; updated: string;
}

/** A game from one team's point of view (team sheets, compare). */
export interface LogGame {
  /** game id (live season only): opens the game's preview/recap */
  gid?: string;
  date: string; opp: string | null; oppName: string; loc: "H" | "A" | "N";
  pf: number | null; pa: number | null; done: boolean; win: boolean | null;
  quad: 1 | 2 | 3 | 4 | null; q1a: boolean; conf: boolean; note?: string | null;
  winProb?: number;
}

/** Everything the builder / grader needs about one season, live or historical. */
export interface Universe {
  season: number;
  label: string;
  live: boolean;
  format: Format;
  regions: string[];
  hca: number; sd: number;
  teams: Sheet[];
  byId: Map<string, Sheet>;
  /** conference -> eligible champion (history: actual, fixed). Live: model's projected champs (editable). */
  autos: Record<string, string>;
  autosFixed: boolean;
  /** model's own field (order) for this season */
  modelOrder: string[];
  log: (id: string) => LogGame[];
  /** the real bracket, when known */
  actual: null | {
    seeds: Map<string, number>; regions: Map<string, string>; playin: Set<string>;
    autos: Set<string>; wins: Map<string, number>; hasResults: boolean;
  };
}
