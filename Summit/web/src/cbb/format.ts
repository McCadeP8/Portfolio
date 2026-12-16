/**
 * 2027 NCAA men's tournament: the first 76-team field.
 * 32 automatic bids + 44 at-larges. The 12 lowest-seeded automatic qualifiers and the 12
 * lowest-seeded at-larges play 12 Opening Round games (Dayton + Wichita, Mar 16-17); the winners
 * join the 64-team bracket. Sites and dates per the NCAA's announced 2027 hosts.
 */

export interface Site {
  key: string; city: string; arena: string; lat: number; lon: number;
  days: string; dates: [string, string];
  /** host schools (ESPN ids) can't be sent to their own site */
  hosts: string[];
}

export const SELECTION_SUNDAY = "Sun, Mar 14, 2027";

export const OPENING_SITES: Site[] = [
  { key: "DAY", city: "Dayton, OH", arena: "UD Arena", lat: 39.76, lon: -84.19, days: "Tue/Wed", dates: ["Mar 16", "Mar 17"], hosts: ["2168"] },
  { key: "ICT", city: "Wichita, KS", arena: "Intrust Bank Arena", lat: 37.69, lon: -97.34, days: "Tue/Wed", dates: ["Mar 16", "Mar 17"], hosts: ["2724"] },
];

/** First/second round sites. Each hosts two pods (8 teams). */
export const POD_SITES: Site[] = [
  { key: "PIT", city: "Pittsburgh, PA", arena: "PPG Paints Arena", lat: 40.44, lon: -79.99, days: "Thu/Sat", dates: ["Mar 18", "Mar 20"], hosts: ["2184"] },
  { key: "OMA", city: "Omaha, NE", arena: "CHI Health Center", lat: 41.26, lon: -95.93, days: "Thu/Sat", dates: ["Mar 18", "Mar 20"], hosts: ["156"] },
  { key: "FTW", city: "Fort Worth, TX", arena: "Ariat Arena", lat: 32.75, lon: -97.33, days: "Thu/Sat", dates: ["Mar 18", "Mar 20"], hosts: ["249"] },
  { key: "SPO", city: "Spokane, WA", arena: "Numerica Veterans Arena", lat: 47.66, lon: -117.43, days: "Thu/Sat", dates: ["Mar 18", "Mar 20"], hosts: ["70"] },
  { key: "CLT", city: "Charlotte, NC", arena: "Spectrum Center", lat: 35.23, lon: -80.84, days: "Fri/Sun", dates: ["Mar 19", "Mar 21"], hosts: ["2429"] },
  { key: "MSP", city: "Minneapolis, MN", arena: "Target Center", lat: 44.98, lon: -93.27, days: "Fri/Sun", dates: ["Mar 19", "Mar 21"], hosts: ["135"] },
  { key: "LOU", city: "Louisville, KY", arena: "KFC Yum! Center", lat: 38.25, lon: -85.76, days: "Fri/Sun", dates: ["Mar 19", "Mar 21"], hosts: ["97"] },
  { key: "SAC", city: "Sacramento, CA", arena: "Golden 1 Center", lat: 38.58, lon: -121.49, days: "Fri/Sun", dates: ["Mar 19", "Mar 21"], hosts: ["16"] },
];

export interface RegionSite extends Site { region: string }
export const REGIONALS: RegionSite[] = [
  { region: "South", key: "SAT", city: "San Antonio, TX", arena: "Frost Bank Center", lat: 29.42, lon: -98.49, days: "Thu/Sat", dates: ["Mar 25", "Mar 27"], hosts: ["2636"] },
  { region: "West", key: "LAX", city: "Los Angeles, CA", arena: "Crypto.com Arena", lat: 34.04, lon: -118.27, days: "Thu/Sat", dates: ["Mar 25", "Mar 27"], hosts: ["2492"] },
  { region: "Midwest", key: "MCI", city: "Kansas City, MO", arena: "T-Mobile Center", lat: 39.1, lon: -94.58, days: "Fri/Sun", dates: ["Mar 26", "Mar 28"], hosts: [] },
  { region: "East", key: "NYC", city: "New York, NY", arena: "Madison Square Garden", lat: 40.75, lon: -73.99, days: "Fri/Sun", dates: ["Mar 26", "Mar 28"], hosts: ["2599"] },
];

export const FINAL_FOUR = { city: "Detroit, MI", arena: "Ford Field", semis: "Sat, Apr 3", title: "Mon, Apr 5" };

export const ROUND_NAMES = ["First Round", "Second Round", "Sweet 16", "Elite Eight", "Final Four", "Championship"];
export const ROUND_POINTS = [10, 20, 40, 80, 160, 320];

/** Seed order down a region's bracket (top to bottom), and the four pods. */
export const BRACKET_ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15];
export const PODS: number[][] = [[1, 16, 8, 9], [4, 13, 5, 12], [3, 14, 6, 11], [2, 15, 7, 10]];

/** Rough geographic center of each state, for "send teams close to home". */
export const STATE_LL: Record<string, [number, number]> = {
  AL: [32.8, -86.8], AK: [61.4, -152.3], AZ: [34.2, -111.7], AR: [34.9, -92.4], CA: [36.8, -119.4], CO: [39.0, -105.5],
  CT: [41.6, -72.7], DE: [39.0, -75.5], DC: [38.9, -77.0], FL: [28.6, -82.4], GA: [32.7, -83.4], HI: [20.8, -156.3],
  ID: [44.2, -114.6], IL: [40.0, -89.2], IN: [39.9, -86.3], IA: [42.1, -93.5], KS: [38.5, -98.4], KY: [37.5, -85.3],
  LA: [31.1, -92.0], ME: [45.4, -69.2], MD: [39.0, -76.8], MA: [42.3, -71.8], MI: [43.3, -84.5], MN: [46.3, -94.3],
  MS: [32.7, -89.7], MO: [38.5, -92.5], MT: [47.0, -109.6], NE: [41.5, -99.8], NV: [39.3, -116.6], NH: [43.7, -71.6],
  NJ: [40.2, -74.7], NM: [34.4, -106.1], NY: [42.9, -75.5], NC: [35.6, -79.4], ND: [47.5, -100.5], OH: [40.3, -82.8],
  OK: [35.6, -97.5], OR: [43.9, -120.6], PA: [40.9, -77.8], RI: [41.7, -71.5], SC: [33.9, -80.9], SD: [44.4, -100.2],
  TN: [35.9, -86.4], TX: [31.5, -99.3], UT: [39.3, -111.7], VT: [44.1, -72.7], VA: [37.5, -78.9], WA: [47.4, -120.5],
  WV: [38.6, -80.6], WI: [44.6, -89.9], WY: [43.0, -107.6],
};

export function milesBetween(a: [number, number], b: [number, number]): number {
  const r = Math.PI / 180;
  const dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) ** 2;
  return 3959 * 2 * Math.asin(Math.sqrt(h));
}
