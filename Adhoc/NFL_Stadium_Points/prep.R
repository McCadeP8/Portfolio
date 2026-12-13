# Data prep shared by both graphics. Sourced by stadium_points.R.
suppressMessages({
  library(tidyverse)
  library(nflfastR)
  library(glue)
})

Teams <- nflfastR::teams_colors_logos %>%
  filter(!team_abbr %in% c("OAK", "SD", "STL", "LAR")) %>%
  select(team_abbr, team_name, team_nick, team_color, team_color2, team_logo_espn)

franchise <- function(x) recode(x, OAK = "LV", SD = "LAC", STL = "LA")

G <- nflreadr::load_schedules() %>%
  filter(season >= 2002, !is.na(result)) %>%
  mutate(home_team = franchise(home_team), away_team = franchise(away_team))

# nflverse carries the host team's stadium on the 2025 international games;
# put them where they were actually played.
fix_2025 <- tribble(
  ~season, ~home_team, ~away_team, ~venue,
  2025, "LAC", "KC",  "SAO00",   # Sao Paulo
  2025, "PIT", "MIN", "DUB00",   # Dublin, Croke Park
  2025, "CLE", "MIN", "LON02",   # Tottenham
  2025, "NYJ", "DEN", "LON02",   # Tottenham
  2025, "JAX", "LA",  "LON00",   # Wembley
  2025, "IND", "ATL", "BER00",   # Berlin
  2025, "MIA", "WAS", "MAD01"    # Madrid
)

G <- G %>%
  left_join(fix_2025, by = c("season", "home_team", "away_team")) %>%
  mutate(venue = coalesce(venue, stadium_id),
         venue = case_when(
           str_detect(stadium, "Tottenham") ~ "LON02",
           venue == "MUN01" ~ "GER00",                       # Allianz Arena, renamed
           venue == "BUF00" & season >= 2026 ~ "BUF26",      # new Highmark Stadium
           TRUE ~ venue))

# One label per building (plus city groups for the international games)
venues <- tribble(
  ~venue, ~vname, ~host, ~intl,
  "ARI00","Sun Devil Stadium","ARI",FALSE, "PHO99","Sun Devil Stadium","ARI",FALSE,
  "PHO00","State Farm Stadium","ARI",FALSE,
  "ATL00","Georgia Dome","ATL",FALSE, "ATL97","Mercedes-Benz Stadium","ATL",FALSE,
  "BAL00","M&T Bank Stadium","BAL",FALSE,
  "BUF00","Old Highmark Stadium","BUF",FALSE, "BUF26","Highmark Stadium","BUF",FALSE,
  "BUF01","Rogers Centre (Toronto)","BUF",TRUE,
  "CAR00","Bank of America Stadium","CAR",FALSE,
  "CHI98","Soldier Field","CHI",FALSE, "CHI99","Memorial Stadium (Champaign)","CHI",FALSE,
  "CIN00","Paycor Stadium","CIN",FALSE,
  "CLE00","Huntington Bank Field","CLE",FALSE,
  "DAL99","Texas Stadium","DAL",FALSE, "DAL00","AT&T Stadium","DAL",FALSE,
  "DEN00","Empower Field at Mile High","DEN",FALSE,
  "DET00","Ford Field","DET",FALSE,
  "GNB00","Lambeau Field","GB",FALSE,
  "HOU00","NRG Stadium","HOU",FALSE,
  "IND99","RCA Dome","IND",FALSE, "IND00","Lucas Oil Stadium","IND",FALSE,
  "JAX00","EverBank Stadium","JAX",FALSE,
  "KAN00","Arrowhead Stadium","KC",FALSE,
  "STL00","Edward Jones Dome","LA",FALSE, "LAX99","LA Memorial Coliseum","LA",FALSE,
  "LAX01","SoFi Stadium","LA",FALSE,
  "SDG00","Qualcomm Stadium","LAC",FALSE, "LAX97","StubHub Center","LAC",FALSE,
  "OAK00","Oakland Coliseum","LV",FALSE, "VEG00","Allegiant Stadium","LV",FALSE,
  "MIA00","Hard Rock Stadium","MIA",FALSE,
  "MIN00","Metrodome","MIN",FALSE, "MIN98","TCF Bank Stadium","MIN",FALSE,
  "MIN01","U.S. Bank Stadium","MIN",FALSE,
  "BOS00","Gillette Stadium","NE",FALSE,
  "NOR00","Caesars Superdome","NO",FALSE, "BRG00","Tiger Stadium (LSU)","NO",FALSE,
  "SAN00","Alamodome","NO",FALSE,
  "NYC00","Giants Stadium","NYG",FALSE, "NYC01","MetLife Stadium","NYG",FALSE,
  "PHI99","Veterans Stadium","PHI",FALSE, "PHI00","Lincoln Financial Field","PHI",FALSE,
  "PIT00","Acrisure Stadium","PIT",FALSE,
  "SEA00","Lumen Field","SEA",FALSE,
  "SFO00","Candlestick Park","SF",FALSE, "SFO01","Levi's Stadium","SF",FALSE,
  "TAM00","Raymond James Stadium","TB",FALSE,
  "NAS00","Nissan Stadium","TEN",FALSE,
  "WAS00","Northwest Stadium","WAS",FALSE,
  "LON00","Wembley","LON",TRUE, "LON01","Twickenham","LON",TRUE, "LON02","Tottenham","LON",TRUE,
  "MEX00","Estadio Azteca","MEX",TRUE,
  "GER00","Allianz Arena","GER",TRUE, "FRA00","Deutsche Bank Park","GER",TRUE, "BER00","Olympiastadion","GER",TRUE,
  "SAO00","Arena Corinthians","BRA",TRUE, "RIO00","Maracana","BRA",TRUE,
  "MAD01","Bernabeu","OTH",TRUE, "DUB00","Croke Park","OTH",TRUE,
  "PAR00","Stade de France","OTH",TRUE, "MEL00","Melbourne Cricket Ground","OTH",TRUE
)
stopifnot(all(G$venue %in% venues$venue))

# ---- one row per team per game ------------------------------------------
long <- bind_rows(
  G %>% transmute(game_id, season, game_type, location, venue, team = home_team, opp = away_team,
                  pts = home_score, desig_home = TRUE),
  G %>% transmute(game_id, season, game_type, location, venue, team = away_team, opp = home_team,
                  pts = away_score, desig_home = FALSE)
) %>% left_join(venues, by = "venue")

# Regular home buildings: 8+ games as the designated home team, or the building a
# team used most this season (so a brand-new stadium counts from its first year)
desig <- long %>% filter(desig_home, location == "Home")
home_bldg <- bind_rows(
  desig %>% count(team, venue) %>% filter(n >= 8),
  desig %>% filter(season == max(season)) %>% count(team, venue) %>%
    group_by(team) %>% slice_max(n, n = 1, with_ties = FALSE) %>% ungroup()
) %>% distinct(team, venue) %>% mutate(regular = TRUE)

long <- long %>%
  left_join(home_bldg, by = c("team", "venue")) %>%
  mutate(regular = coalesce(regular, FALSE),
         # Home: every game a team hosted, plus any game in one of its own buildings
         # (e.g. Giants "at" Jets at MetLife). Hosted International Series games and
         # Super Bowls get their own categories; Toronto counts as a Bills building.
         is_home = regular | desig_home,
         home_cat = case_when(regular ~ "bldg",
                              game_type == "SB" ~ "sb",
                              intl & venue != "BUF01" ~ "intl",
                              TRUE ~ "bldg"))

city <- c(LON00 = "London", LON01 = "London", LON02 = "London", MEX00 = "Mexico City",
          GER00 = "Munich", FRA00 = "Frankfurt", BER00 = "Berlin", SAO00 = "São Paulo",
          RIO00 = "Rio", MAD01 = "Madrid", DUB00 = "Dublin", PAR00 = "Paris", MEL00 = "Melbourne")

home_detail <- function(cat, where, season) {
  if (cat == "intl") {
    tb <- sort(table(where), decreasing = TRUE)
    paste0(names(tb), ifelse(tb > 1, paste0(" ×", tb), ""), collapse = ", ")
  } else if (cat == "sb") {
    paste0("SB ", paste(sort(season + 1), collapse = ", "))   # played the February after
  } else ""
}

home <- long %>% filter(is_home) %>%
  mutate(where = unname(coalesce(city[venue], "")),
         venue = case_when(home_cat == "intl" ~ "INTL", home_cat == "sb" ~ "SB", TRUE ~ venue),
         vname = case_when(home_cat == "intl" ~ "International", home_cat == "sb" ~ "Super Bowl", TRUE ~ vname)) %>%
  group_by(team, home_cat, venue, vname, regular) %>%
  summarise(g = n(), pts = sum(pts), first = min(season), last = max(season),
            detail = home_detail(first(home_cat), where, season),
            .groups = "drop")

road <- long %>% filter(!is_home) %>%
  mutate(col = if_else(intl & venue != "BUF01", host, venue)) %>%
  group_by(team, col) %>%
  summarise(g = n(), pts = sum(pts), ppg = pts / g, .groups = "drop")
