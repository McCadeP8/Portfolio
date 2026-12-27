# Packers special teams EPA per play, 1999-present, by special teams coordinator
#
# Run from this folder:
#   "/c/Program Files/R/R-4.4.3/bin/Rscript.exe" packers_st_epa.R
# Writes st_epa_by_team.csv (every team-season) and packers_st_epa.png.
#
# Net EPA/play: every kickoff, punt, field goal and extra point the team was on
# the field for, kicking or returning, from that team's side (the opponent's EPA
# is flipped). League average is therefore 0 each season. Regular season only.
# Plays wiped out by penalty (no_play) are not in nflfastR's `special` flag.

suppressMessages({
  library(dplyr); library(ggplot2); library(future)
  library(sysfonts); library(showtext)
})

SEASONS <- 1999:2026
COORDS <- tribble(
  ~first,    ~last,       ~from, ~to,
  "Steve",   "Ortmayer",  1999, 1999,
  "Frank",   "Novak",     2000, 2002,
  "John",    "Bonamego",  2003, 2005,
  "Mike",    "Stock",     2006, 2008,
  "Shawn",   "Slocum",    2009, 2014,
  "Ron",     "Zook",      2015, 2018,
  "Shawn",   "Mennenga",  2019, 2020,
  "Maurice", "Drayton",   2021, 2021,
  "Rich",    "Bisaccia",  2022, 2025,
  "Cam",     "Achord",    2026, 2026)

# ---- data ----
plan(multisession, workers = 4)
pbp <- lapply(SEASONS, function(y) future({
  options(timeout = 300)
  d <- as.data.frame(nflreadr::load_pbp(y))
  d <- d[d$season_type == "REG" & d$special == 1 & !is.na(d$epa) & !is.na(d$posteam), ]
  d[, c("season", "week", "game_id", "posteam", "defteam", "epa")]
}, seed = TRUE)) |> lapply(value) |> bind_rows()
plan(sequential)

teams <- bind_rows(
  transmute(pbp, season, game_id, team = posteam, epa),
  transmute(pbp, season, game_id, team = defteam, epa = -epa)) |>
  summarise(games = n_distinct(game_id), plays = n(), st_epa = sum(epa),
            st_epa_play = mean(epa), .by = c(season, team)) |>
  mutate(rank = min_rank(-st_epa_play), .by = season) |>
  arrange(season, rank)
write.csv(teams, "st_epa_by_team.csv", row.names = FALSE)

gb <- filter(teams, team == "GB")
eras <- COORDS |> rowwise() |>
  mutate(avg_rank = mean(gb$rank[gb$season >= from & gb$season <= to])) |> ungroup() |>
  mutate(mid = (from + to) / 2, band = row_number() %% 2 == 0,
         yrs = ifelse(from == to, from, sprintf("%d\u2013%02d", from, to %% 100)),
         one = from == to)
print(as.data.frame(gb)); print(as.data.frame(eras))

# facts used in the copy
fr <- teams |> mutate(team = recode(team, OAK = "LV", SD = "LAC", STL = "LA"))
cat("Seasons below average, last 15:", sum(tail(gb$st_epa_play, 15) < 0), "\n")
fr |> filter(season >= 2012) |>
  summarise(e = sum(st_epa) / sum(plays), avg_rank = mean(rank), top10 = sum(rank <= 10),
            bot10 = sum(rank >= 23), below = sum(st_epa_play < 0), tot = sum(st_epa), .by = team) |>
  arrange(e) |> head(6) |> as.data.frame() |> print()
fr |> filter(season >= 2016) |> summarise(below = sum(st_epa_play < 0), best = min(rank), .by = team) |>
  arrange(desc(below)) |> head(5) |> as.data.frame() |> print()

# ---- chart ----
font_add_google("Barlow Semi Condensed", "barlow", regular.wt = 400, bold.wt = 700)
showtext_auto(); showtext_opts(dpi = 200)
BG <- "#0D1117"; INK <- "#F0F3F5"; MUTE <- "#9AA7B5"; GOLD <- "#FFB612"; RED <- "#F94144"
F <- "barlow"
n_games <- gb$games[gb$season == max(SEASONS)]; wk <- max(pbp$week[pbp$season == max(SEASONS)])
ord <- function(n) paste0(n, ifelse(n %% 100 %in% 11:13, "th",
  c("th", "st", "nd", "rd", rep("th", 6))[n %% 10 + 1]))

# rank pill goes outside the turn of the line: above on peaks, below on dips
gb <- gb |> mutate(
  nb = (coalesce(lag(st_epa_play), lead(st_epa_play)) + coalesce(lead(st_epa_play), lag(st_epa_play))) / 2,
  prv = coalesce(lag(st_epa_play), st_epa_play), nxt = coalesce(lead(st_epa_play), st_epa_play),
  fall = prv > st_epa_play & st_epa_play > nxt, rise = prv < st_epa_play & st_epa_play < nxt,
  up = st_epa_play >= nb | season == min(season),
  # mid-slope points: slide the pill sideways, off the line
  lx = season + case_when(fall & up ~ .3, fall ~ -.3, rise & up ~ -.3, rise ~ .3, TRUE ~ 0),
  ly = st_epa_play + ifelse(up, .0095, -.0095), bad = rank >= 28)

done <- filter(gb, season < 2026); live <- filter(gb, season >= 2025)
TOP <- .125; LOW <- -.112
p <- ggplot(gb, aes(season, st_epa_play)) +
  geom_rect(data = eras, inherit.aes = FALSE,
            aes(xmin = from - .5, xmax = to + .5, ymin = LOW, ymax = TOP, fill = band)) +
  scale_fill_manual(values = c("#141A22", "#1D2530"), guide = "none") +
  geom_hline(yintercept = c(-.10, -.05, .05), color = "#2D3748", linewidth = .3) +
  geom_hline(yintercept = 0, color = MUTE, linewidth = .5) +
  annotate("text", x = 2026.6, y = 0, label = "League\naverage", hjust = 0, lineheight = .9,
           family = F, size = 4, color = MUTE) +
  geom_line(data = done, color = GOLD, linewidth = 1.1) +
  geom_line(data = live, color = GOLD, linewidth = 1.1, linetype = "22") +
  geom_point(data = done, color = GOLD, size = 2.8) +
  geom_point(data = filter(gb, season == 2026), shape = 21, fill = BG, color = GOLD, size = 2.8, stroke = 1.2) +
  geom_label(data = filter(gb, !bad), aes(x = lx, y = ly, label = rank), family = F, fontface = "bold", size = 4.4,
             fill = "#2D3748", color = INK, linewidth = 0, label.padding = unit(.16, "lines")) +
  geom_label(data = filter(gb, bad), aes(x = lx, y = ly, label = rank), family = F, fontface = "bold", size = 4.4,
             fill = RED, color = BG, linewidth = 0, label.padding = unit(.16, "lines")) +
  geom_text(data = eras, aes(mid, .1185, label = first), family = F, size = 3.9, color = MUTE) +
  geom_text(data = eras, aes(mid, .1115, label = last, size = one), family = F, fontface = "bold", color = INK) +
  geom_text(data = eras, aes(mid, .1035, label = yrs), family = F, size = 3.7, color = MUTE) +
  geom_text(data = eras, aes(mid, .0945, label = ifelse(one, ord(avg_rank), paste("Avg", ord(round(avg_rank))))),
            family = F, fontface = "bold", size = 4.4, color = GOLD) +
  scale_size_manual(values = c(5, 3.35), guide = "none") +
  scale_x_continuous(breaks = SEASONS, labels = sprintf("\u2019%02d", SEASONS %% 100), expand = c(0, 0)) +
  scale_y_continuous(breaks = c(-.10, -.05, 0, .05),
                     labels = c("\u22120.10", "\u22120.05", "0", "+0.05"), expand = c(0, 0)) +
  coord_cartesian(xlim = c(1998.5, 2026.5), ylim = c(LOW, TOP), clip = "off") +
  labs(title = "Five coordinators, 11 straight below-average seasons",
       subtitle = paste0("Packers special teams EPA per play by season (line), with NFL rank (pills; red = 28th or worse). ",
                         "Since 2012, their average\nrank of 22nd is the worst in the league, with one top-10 finish (10th in 2015)."),
       y = "Special teams EPA per play", x = NULL,
       caption = sprintf(paste0("Net EPA on kickoffs, punts, field goals and extra points, kicking and returning. Regular season. ",
         "2026 is in progress: Week %d games posted so far (%d for the Packers).\nCoordinator rank is the average of the season ranks. ",
         "31 teams in 1999\u20132001, 32 since.   Data: nflfastR  \u00b7  Graphic: McCade Pearson"), wk, n_games)) +
  theme_minimal(base_family = F) +
  theme(plot.background = element_rect(fill = BG, color = NA), panel.grid = element_blank(),
        plot.title = element_text(color = INK, face = "bold", size = 29, margin = margin(b = 5)),
        plot.subtitle = element_text(color = "#C3DDFD", size = 15.5, lineheight = 1.15, margin = margin(b = 14)),
        plot.caption = element_text(color = MUTE, size = 11, hjust = 0, lineheight = 1.2, margin = margin(t = 12)),
        plot.title.position = "plot", plot.caption.position = "plot",
        axis.text = element_text(color = INK, size = 12.5),
        axis.title.y = element_text(color = MUTE, size = 13, margin = margin(r = 8)),
        plot.margin = margin(22, 72, 16, 22))
ggsave("packers_st_epa.png", p, width = 16, height = 9, dpi = 200, bg = BG)
