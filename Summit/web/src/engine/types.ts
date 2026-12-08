export interface Team {
  id: string;
  name: string;
  full: string;
  abbr: string;
  mascot: string | null;
  logoDark: string | null;
  conf: string; // conference abbreviation ("FCS" for the bucket)
  confName: string;
  confId: string;
  div: string | null;
  logo: string | null;
  fbs: boolean;
}

export interface Game {
  id: string;
  date: string;
  week: number | null;
  type: "regular" | "postseason";
  done: boolean;
  neutral: boolean;
  conf: boolean;
  home: string;
  away: string;
  homeName: string;
  awayName: string;
  hs: number | null;
  as: number | null;
  note: string | null;
  spread: number | null;
  total: number | null;
}

export interface SeasonData {
  season: number;
  updated: string;
  teams: Team[];
  games: Game[];
}
