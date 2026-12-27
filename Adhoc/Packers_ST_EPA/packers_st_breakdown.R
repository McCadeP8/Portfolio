# Where the Packers lose points on special teams: field goals / punts / kickoffs,
# kicking / receiving, since 2012. Regular season and playoffs.
#
# Run from this folder:
#   "/c/Program Files/R/R-4.4.3/bin/Rscript.exe" packers_st_breakdown.R
# Writes packers_st_breakdown_reg.png, packers_st_breakdown_post.png and
# st_breakdown_by_team.csv (every team, both season types).
#
# Points = EPA above the league average for that play type that season. The
# adjustment matters once kicking and receiving are split, because the average
# punt or field goal is not worth exactly 0 EPA. So totals differ slightly from
# the raw EPA in packers_st_epa.R. Extra points sit with field goals. Fakes and
# plays wiped out by penalty are not in nflfastR's `special` flag.
# Optional: set PBP_RDS to a saved play-by-play file to skip the download.

suppressMessages({
  library(dplyr); library(ggplot2); library(future); library(sysfonts); library(showtext)
})
FROM <- 2012; SEASONS <- FROM:2026

# ---- data ----
cols <- c("season", "season_type", "week", "game_id", "posteam", "defteam", "play_type", "special", "epa", "desc")
if (file.exists(Sys.getenv("PBP_RDS"))) {
  pbp <- readRDS(Sys.getenv("PBP_RDS"))[, cols] |> filter(season >= FROM)
} else {
  plan(multisession, workers = 4)
  pbp <- lapply(SEASONS, function(y) future({
    options(timeout = 300); as.data.frame(nflreadr::load_pbp(y))[, cols] }, seed = TRUE)) |>
    lapply(value) |> bind_rows()
  plan(sequential)
}
fr <- function(x) recode(x, OAK = "LV", SD = "LAC", STL = "LA")
k <- pbp |> filter(special == 1, !is.na(epa), !is.na(posteam)) |>
  mutate(cat = recode(play_type, field_goal = "FG", extra_point = "FG", punt = "Punt", kickoff = "KO"),
         ko = cat == "KO",                       # nflfastR: posteam on a kickoff is the receiving team
         kick = fr(if_else(ko, defteam, posteam)), rec = fr(if_else(ko, posteam, defteam)),
         ke = if_else(ko, -epa, epa))
avg <- k |> filter(season_type == "REG") |> summarise(m = mean(ke), .by = c(season, play_type))
k <- left_join(k, avg, by = c("season", "play_type"))
long <- bind_rows(
  transmute(k, season, season_type, game_id, cat, side = "K", team = kick, e = ke - m),
  transmute(k, season, season_type, game_id, cat, side = "R", team = rec, e = m - ke))
full <- bind_rows(long, mutate(long, side = "T"), mutate(long, cat = "T"), mutate(long, side = "T", cat = "T"))
games <- long |> summarise(games = n_distinct(game_id), .by = c(season_type, team))

MIN_POST <- 8
tot <- full |> summarise(pts = sum(e), .by = c(season_type, team, cat, side)) |>
  left_join(games, by = c("season_type", "team")) |>
  filter(season_type == "REG" | games >= MIN_POST) |>
  mutate(per_game = pts / games, rank = min_rank(-per_game), of = n(), .by = c(season_type, cat, side)) |>
  arrange(season_type, cat, side, rank)
write.csv(tot, "st_breakdown_by_team.csv", row.names = FALSE)
gb <- filter(tot, team == "GB"); print(as.data.frame(gb))

sch <- nflreadr::load_schedules(SEASONS) |>
  filter(game_type != "REG", home_team == "GB" | away_team == "GB", !is.na(result)) |>
  transmute(game_id, season, opp = fr(if_else(home_team == "GB", away_team, home_team)),
            margin = if_else(home_team == "GB", result, -result)) |> arrange(game_id)
chk <- full |> filter(team == "GB", season_type == "POST", cat == "T", side == "T") |>
  summarise(st = sum(e), .by = game_id) |> right_join(sch, by = "game_id"); print(as.data.frame(chk))

# ---- chart ----
font_add_google("Barlow Semi Condensed", "barlow", regular.wt = 400, bold.wt = 700)
showtext_auto(); showtext_opts(dpi = 200)
BG <- "#0D1117"; PANEL <- "#161C25"; TOTAL <- "#202937"; INK <- "#F0F3F5"; MUTE <- "#9AA7B5"
GOLD <- "#FFB612"; RED <- "#F94144"; BLUE <- "#6FB1FC"; Fm <- "barlow"
num <- function(x) paste0(ifelse(x < 0, "\u2212", "+"), formatC(abs(x), format = "f", digits = 1))
ord <- function(n) paste0(n, ifelse(n %% 100 %in% 11:13, "th", c("th","st","nd","rd",rep("th",6))[n %% 10 + 1]))
CATS <- c(FG = "Field goals + extra points", Punt = "Punts", KO = "Kickoffs", T = "Total")
SIDES <- c(K = "Kicking", R = "Receiving", T = "Total")
WHAT <- tribble(~cat, ~side, ~what,
  "FG","K","Packers' own kicks",  "Punt","K","Punting and coverage", "KO","K","Kickoffs and coverage", "T","K","All Packers kicks",
  "FG","R","Opponents' kicks",    "Punt","R","Punt returns",         "KO","R","Kickoff returns",       "T","R","All opponent kicks",
  "FG","T","Both sides",          "Punt","T","Both sides",           "KO","T","Both sides",            "T","T","All special teams")
fac <- function(d) mutate(d, cat = factor(cat, names(CATS), CATS), side = factor(side, names(SIDES), SIDES))

grid_chart <- function(st, bars, xl, top, bot, title, sub, cap, file, xang, xsize) {
  cells <- gb |> filter(season_type == st) |> left_join(WHAT, by = c("cat", "side")) |>
    mutate(is_tot = cat == "T" | side == "T", worst = rank > of * .8) |> fac()
  n <- length(xl); h <- top - bot; at <- function(f) top - f * h
  p <- ggplot(fac(bars)) +
    geom_rect(data = cells, aes(fill = is_tot), xmin = -Inf, xmax = Inf, ymin = -Inf, ymax = Inf) +
    scale_fill_manual(values = c(PANEL, TOTAL), guide = "none") +
    geom_hline(yintercept = 0, color = MUTE, linewidth = .35) +
    geom_col(data = fac(filter(bars, pts < 0)), aes(x, pts), fill = RED, width = .72) +
    geom_col(data = fac(filter(bars, pts >= 0)), aes(x, pts), fill = BLUE, width = .72) +
    geom_text(data = cells, aes(label = what), x = .55, y = at(.075), hjust = 0, family = Fm, size = 4, color = MUTE) +
    geom_text(data = cells, aes(label = num(pts)), x = .55, y = at(.215), hjust = 0, family = Fm, fontface = "bold", size = 8.6, color = INK) +
    geom_text(data = cells, aes(label = ord(rank), color = worst), x = n + .45, y = at(.215), hjust = 1, family = Fm, fontface = "bold", size = 7) +
    geom_text(data = cells, aes(label = paste("Rank of", of)), x = n + .45, y = at(.075), hjust = 1, family = Fm, size = 4, color = MUTE) +
    scale_color_manual(values = c(`FALSE` = INK, `TRUE` = RED), guide = "none") +
    facet_grid(side ~ cat, switch = "y") +
    scale_x_continuous(breaks = seq_len(n), labels = xl, limits = c(.4, n + .6), expand = c(0, 0)) +
    scale_y_continuous(limits = c(bot, top), expand = c(0, 0)) +
    labs(title = title, subtitle = sub, caption = cap, x = NULL, y = NULL) +
    theme_minimal(base_family = Fm) +
    theme(plot.background = element_rect(fill = BG, color = NA), panel.grid = element_blank(),
      panel.spacing = unit(7, "pt"),
      strip.text.x = element_text(color = GOLD, face = "bold", size = 16, margin = margin(b = 7)),
      strip.text.y.left = element_text(color = GOLD, face = "bold", size = 16, angle = 90, margin = margin(r = 7)),
      axis.text.y = element_blank(),
      axis.text.x = element_text(color = MUTE, size = xsize, angle = xang, hjust = if (xang) 1 else .5, vjust = .5),
      plot.title = element_text(color = INK, face = "bold", size = 28, margin = margin(b = 5)),
      plot.subtitle = element_text(color = "#C3DDFD", size = 15, lineheight = 1.15, margin = margin(b = 14)),
      plot.caption = element_text(color = MUTE, size = 11, hjust = 0, lineheight = 1.2, margin = margin(t = 10)),
      plot.title.position = "plot", plot.caption.position = "plot", plot.margin = margin(20, 22, 14, 18))
  ggsave(file, p, width = 16, height = 10.5, dpi = 200, bg = BG)
}
gbf <- filter(full, team == "GB")
reg <- gbf |> filter(season_type == "REG") |> summarise(pts = sum(e), .by = c(season, cat, side)) |> mutate(x = season - FROM + 1)
post <- gbf |> filter(season_type == "POST") |> summarise(pts = sum(e), .by = c(game_id, cat, side)) |>
  mutate(x = match(game_id, sch$game_id))
cat("ranges", range(reg$pts), range(post$pts), "\n")

grid_chart("REG", reg, sprintf("\u2019%02d", SEASONS %% 100), 46, -36,
  "Kickoff coverage has cost the Packers the most",
  paste0("Points gained or lost vs. an average NFL team, 2012\u20132026 regular seasons, with league rank. Bars are seasons, all on one scale.\n",
         "Kickoff coverage did its damage in 2013\u201316. Since 2018 the biggest leak has been punt returns, the worst in the NFL."),
  paste0("Points = nflfastR EPA above the league average for that play type and season. Red rank = bottom 20%. Fakes and penalty-nullified plays not included. ",
         "2026 in progress.\nData: nflfastR  \u00b7  Graphic: McCade Pearson"),
  "packers_st_breakdown_reg.png", 0, 9.5)
grid_chart("POST", post, sprintf("%s \u2019%02d %s", sch$opp, sch$season %% 100, ifelse(sch$margin > 0, "W", "L")), 16, -10,
  "In the playoffs, the Packers\u2019 own field goals hurt most",
  paste0("Points gained or lost vs. an average NFL team, 2012\u20132025 playoffs (19 games), with rank among teams with 8+ playoff games.\n",
         "Bars are games. Their last four playoff losses all included a missed or blocked Packers field goal."),
  paste0("Points = nflfastR EPA above that season\u2019s regular-season league average for the play type. Red rank = bottom 20%. Fakes not included, so Seattle\u2019s\n",
         "fake field goal TD in the 2014 NFC title game (4.3 EPA) is missing. Small samples: ranks are rough.   Data: nflfastR  \u00b7  Graphic: McCade Pearson"),
  "packers_st_breakdown_post.png", 90, 9)
