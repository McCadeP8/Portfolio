# Warmup Helmets: data build -----------------------------------------------------
# Pulls everything the notebook needs, then writes tidy CSVs.
#   Run from R_Projects:  Rscript warmup_helmets/build_data.R
#
# Sources
#   MoneyPuck   season summaries for every skater, 2008-09 through 2026-27 (to date)
#   NHL API     bios, draft details and every NHL season a player appeared in (debut season)
#   CapWages    cap hits for 2025-26 and 2026-27 (all 32 team pages)
#   NHL API     team standings (goals for/against, wins) for the fine calculation
#
# Raw responses are cached in warmup_helmets/cache so a rerun only fetches what's new.
# Delete cache/moneypuck_2026.csv to refresh the in-progress season.

suppressPackageStartupMessages({
  library(tidyverse)
  library(jsonlite)
  library(httr2)
})

root  <- "warmup_helmets"
cache <- file.path(root, "cache")
out   <- file.path(root, "data")
dir.create(file.path(cache, "nhl"), recursive = TRUE, showWarnings = FALSE)
dir.create(file.path(cache, "capwages"), recursive = TRUE, showWarnings = FALSE)
dir.create(out, showWarnings = FALSE)

ua <- "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"

fetch <- function(url, path, sleep = 0.15) {
  if (!file.exists(path)) {
    resp <- request(url) |> req_user_agent(ua) |> req_retry(max_tries = 4) |>
      req_error(is_error = \(r) FALSE) |> req_perform()
    if (resp_status(resp) != 200) return(NULL)
    writeBin(resp_body_raw(resp), path)
    Sys.sleep(sleep)
  }
  path
}

season_label <- function(s) paste0(s, "-", substr(s + 1, 3, 4))   # 2025 -> "2025-26"

# 1. MONEYPUCK ---------------------------------------------------------------------
seasons <- 2008:2026
mp <- map_dfr(seasons, function(s) {
  p <- fetch(sprintf("https://moneypuck.com/moneypuck/playerData/seasonSummary/%d/regular/skaters.csv", s),
             file.path(cache, sprintf("moneypuck_%d.csv", s)), sleep = 0.5)
  read_csv(p, show_col_types = FALSE, guess_max = 5000) |>
    filter(situation %in% c("all", "5on5")) |>
    select(playerId, season, name, team, position, situation, games_played, icetime,
           gameScore, onIce_xGoalsPercentage, onIce_corsiPercentage,
           I_F_goals, I_F_primaryAssists, I_F_secondaryAssists, I_F_points,
           I_F_shotsOnGoal, I_F_xGoals, I_F_hits, I_F_takeaways, I_F_giveaways,
           shotsBlockedByPlayer, penalityMinutes, OnIce_F_goals, OnIce_A_goals,
           OnIce_F_xGoals, OnIce_A_xGoals)
})
message("MoneyPuck rows: ", nrow(mp))

# Guard against multiple rows per player-season (MoneyPuck currently gives one, with the latest team).
sum_cols <- c("games_played", "icetime", "gameScore", "I_F_goals", "I_F_primaryAssists",
              "I_F_secondaryAssists", "I_F_points", "I_F_shotsOnGoal", "I_F_xGoals", "I_F_hits",
              "I_F_takeaways", "I_F_giveaways", "shotsBlockedByPlayer", "penalityMinutes",
              "OnIce_F_goals", "OnIce_A_goals", "OnIce_F_xGoals", "OnIce_A_xGoals")
mp_season <- mp |>
  group_by(playerId, season, situation) |>
  summarise(name = first(name), position = first(position),
            team = paste(unique(team), collapse = "/"),
            across(all_of(sum_cols), \(x) sum(x, na.rm = TRUE)), .groups = "drop")

# 2. NHL API: bios and debut season -------------------------------------------------
# Rule 9.6 turns on the debut season, so every skater who appears from 2019-20 on needs an
# exact one (playoff debuts count: Cale Makar debuted in the 2019 playoffs and is grandfathered).
# Anyone whose last MoneyPuck season is before 2019-20 debuted before it by definition.
need_bio <- mp_season |> filter(season >= 2019, position != "G") |> distinct(playerId) |> pull()
message("NHL API players: ", length(need_bio))

nhl_one <- function(id) {
  p <- fetch(sprintf("https://api-web.nhle.com/v1/player/%d/landing", id),
             file.path(cache, "nhl", paste0(id, ".json")), sleep = 0.08)
  if (is.null(p)) return(NULL)
  d <- fromJSON(p, simplifyVector = TRUE)
  st <- as_tibble(d$seasonTotals) |> filter(leagueAbbrev == "NHL", gameTypeId %in% c(2, 3))
  dd <- d$draftDetails
  tibble(
    player_id      = d$playerId,
    first_name     = d$firstName$default,
    last_name      = d$lastName$default,
    position_nhl   = d$position,
    shoots         = d$shootsCatches %||% NA_character_,
    birth_date     = as.Date(d$birthDate),
    birth_country  = d$birthCountry %||% NA_character_,
    height_in      = d$heightInInches %||% NA_integer_,
    weight_lb      = d$weightInPounds %||% NA_integer_,
    draft_year     = dd$year %||% NA_integer_,
    draft_round    = dd$round %||% NA_integer_,
    draft_overall  = dd$overallPick %||% NA_integer_,
    debut_season   = if (nrow(st)) as.integer(substr(min(st$season), 1, 4)) else NA_integer_,
    nhl_seasons_api = n_distinct(st$season[st$gameTypeId == 2])
  )
}
bios <- map_dfr(need_bio, nhl_one, .progress = TRUE)

# 3. CAPWAGES: cap hits ----------------------------------------------------------------
next_data <- function(path) {
  h <- read_file(path)
  j <- str_match(h, '<script id="__NEXT_DATA__" type="application/json">(.*?)</script>')[, 2]
  if (is.na(j)) return(NULL)
  fromJSON(j, simplifyVector = FALSE)$props$pageProps
}
cap_rows <- function(pl) {
  rows <- map(pl$contracts %||% list(), function(k) map(k$details %||% list(), function(x)
    tibble(season = x$season %||% NA_character_, cap_hit = x$capHit %||% NA_character_,
           contract_type = k$type %||% NA_character_, expiry = k$expiryStatus %||% NA_character_))) |>
    purrr::list_flatten() |> bind_rows()
  if (!nrow(rows)) return(NULL)
  rows |> mutate(cw_slug = pl$slug, cw_name = pl$name, cw_born = pl$born %||% NA_character_)
}

home <- fetch("https://capwages.com/", file.path(cache, "capwages", "_home.html"))
team_slugs <- unique(str_match_all(read_file(home), '/teams/([a-z_]+)')[[1]][, 2])
message("CapWages teams: ", length(team_slugs))
cw <- map_dfr(team_slugs, function(t) {
  p <- fetch(paste0("https://capwages.com/teams/", t), file.path(cache, "capwages", paste0(t, ".html")), sleep = 1)
  pp <- next_data(p)
  # Skip the "dead cap" group: buyouts and buried money aren't a player's own cap hit.
  players <- pp$data[setdiff(names(pp$data), "dead cap")] |> map(\(grp) purrr::list_flatten(grp)) |> purrr::list_flatten()
  map_dfr(players, cap_rows)
})

# Name + birth date join to NHL ids.
norm <- function(x) x |> stringi::stri_trans_general("Latin-ASCII") |> str_to_lower() |> str_remove_all("[^a-z]")
cw_key <- cw |>
  mutate(last = norm(str_extract(cw_name, "^[^,]+")), first = norm(str_extract(cw_name, "(?<=, ).*$")),
         born = as.Date(cw_born, format = "%b. %d, %Y"),
         born = coalesce(born, as.Date(cw_born, format = "%b %d, %Y")))
bio_key <- bios |> mutate(last = norm(last_name), first = norm(first_name))

join_cw <- function(cw_tbl) {
  by_dob  <- cw_tbl |> inner_join(bio_key |> select(player_id, last, birth_date), by = c("last", "born" = "birth_date"))
  by_name <- cw_tbl |> anti_join(by_dob, by = "cw_slug") |>
    inner_join(bio_key |> select(player_id, last, first), by = c("last", "first"))
  bind_rows(by_dob, by_name)
}
cw_matched <- join_cw(cw_key)

# CapWages player pages sit behind a bot check, so players who have left every NHL roster
# (retired, unsigned, overseas) have no cap hit here.
cap <- cw_matched |> select(player_id, season, cap_hit, contract_type, expiry) |>
  filter(season %in% c("2025-26", "2026-27")) |>
  mutate(cap_hit = parse_number(cap_hit)) |>
  filter(!is.na(cap_hit), cap_hit > 0) |>
  # Two-way/entry contracts can list a row per contract; keep the larger NHL cap hit per season.
  group_by(player_id, season) |> slice_max(cap_hit, n = 1, with_ties = FALSE) |> ungroup()
message("Cap hits matched: ", nrow(cap))

# 3b. NHL STANDINGS: team goals and wins, for the goals -> wins -> dollars math ---------------
standings_dates <- c(`2024` = "2025-04-17", `2025` = "2026-04-17", `2026` = as.character(Sys.Date() - 1))
standings <- imap_dfr(standings_dates, function(d, s) {
  p <- fetch(paste0("https://api-web.nhle.com/v1/standings/", d), file.path(cache, paste0("standings_", s, ".json")))
  st <- fromJSON(p)$standings
  tibble(season = as.integer(s), team = st$teamAbbrev$default, gp = st$gamesPlayed, w = st$wins,
         l = st$losses, otl = st$otLosses, gf = st$goalFor, ga = st$goalAgainst)
})
write_csv(standings, file.path(out, "team_standings.csv"))

# 4. WRITE -----------------------------------------------------------------------------
# Full history for the notebook. helmet = debut in 2019-20 or later (Rule 9.6).
first_seen <- mp_season |> group_by(playerId) |> summarise(first_mp_season = min(season))
skater_history <- mp_season |>
  filter(position != "G") |>
  left_join(first_seen, by = "playerId") |>
  left_join(bios |> select(player_id, debut_season, birth_date), by = c("playerId" = "player_id")) |>
  mutate(debut_season = coalesce(debut_season, first_mp_season)) |>
  select(-first_mp_season)
write_csv(skater_history, file.path(out, "skater_history.csv"))
write_csv(bios, file.path(out, "bios.csv"))
write_csv(cap, file.path(out, "cap_hits.csv"))
message("Done: ", n_distinct(skater_history$playerId), " skaters, ",
        n_distinct(skater_history$season), " seasons.")
