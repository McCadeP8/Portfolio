# Matthew Stafford's regular-season losses as a starter, one pill per loss
#
# Run from this folder:
#   "/c/Program Files/R/R-4.4.3/bin/Rscript.exe" stafford_losses.R
# Writes stafford_losses.html and a 2x PNG (webshot2 / headless Chrome).
#
# Losses count the 2019 tie as half a loss (so 123 L + 1 T = 123.5).
# TODAY: a loss nflverse hasn't scored yet (Dec 13, 2026 at SF). Its passing
# line comes from the box score; fill pf/pa when known (NA draws "#124").
# Once nflverse has the final score the data takes over and TODAY is ignored.

suppressMessages({
  library(tidyverse)
  library(nflreadr)
  library(glue)
})

TODAY <- list(game_id = "2026_14_LA_SF", pf = 12L, pa = 27L,
              yds = 236, td = 0, int = 2, sk = 4)
QB        <- "Matthew Stafford"
QB_ID     <- "00-0026498"
RECORD_BY <- "Vinny Testaverde"   # 90-123-1, the old mark for QB losses
RECORD_L  <- 123

fr <- function(x) recode(x, OAK = "LV", SD = "LAC", STL = "LA")

Teams <- nflreadr::load_teams() %>%
  filter(!team_abbr %in% c("OAK", "SD", "STL", "LAR")) %>%
  select(team_abbr, team_nick, team_color, team_color2, team_logo_espn)
tcol <- setNames(Teams$team_color, Teams$team_abbr)
logo_url <- setNames(Teams$team_logo_espn, Teams$team_abbr)

S_all <- load_schedules() %>% filter(season >= 2009)
S <- S_all %>% filter(game_type == "REG")
st <- S %>%
  filter(home_qb_id == QB_ID | away_qb_id == QB_ID) %>%
  mutate(home = home_qb_id == QB_ID,
         team = fr(if_else(home, home_team, away_team)),
         opp  = fr(if_else(home, away_team, home_team)),
         pf   = if_else(home, home_score, away_score),
         pa   = if_else(home, away_score, home_score),
         res  = case_when(is.na(pf) ~ "TBD", pf > pa ~ "W", pf < pa ~ "L", TRUE ~ "T"),
         gd   = as.Date(gameday),
         thanksgiving = weekday == "Thursday" & month(gd) == 11 & day(gd) %in% 22:28) %>%
  arrange(gd)

manual <- st$game_id == TODAY$game_id & st$res == "TBD"
st <- st %>% mutate(pf = if_else(manual, TODAY$pf, pf), pa = if_else(manual, TODAY$pa, pa),
                    res = if_else(manual, "L", res), manual = manual)
played <- st %>% filter(res != "TBD")
pend   <- st[0, ]

L  <- played %>% filter(res %in% c("L", "T"))
LL <- L %>% filter(res == "L") %>% mutate(m = pa - pf)
LS <- LL %>% filter(!is.na(m))          # scored losses, for the score facts
n_L   <- nrow(LL)
n_T   <- sum(L$res == "T")
n_W   <- sum(played$res == "W")
next_n <- n_L + nrow(pend)                     # 124 once the pending game counts
half_tot <- next_n + n_T / 2                    # 124.5

# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------
by_opp <- LL %>% count(opp, sort = TRUE)
if (nrow(pend)) by_opp <- bind_rows(by_opp, tibble(opp = pend$opp, n = 0L)) %>%
  group_by(opp) %>% summarise(n = sum(n), .groups = "drop")
opp_pend <- if (nrow(pend)) pend$opp else NA
all_teams <- sort(Teams$team_abbr)
never <- setdiff(all_teams, LL$opp)
never <- setdiff(never, opp_pend)
never_rec <- played %>% filter(opp %in% never) %>% count(opp, res) %>%
  group_by(opp) %>% summarise(w = sum(n[res == "W"]), .groups = "drop")
n_beat <- n_distinct(c(LL$opp, na.omit(opp_pend)))

worst   <- LS %>% slice_max(m, n = 1, with_ties = FALSE)
shootout <- LS %>% slice_max(pf, n = 1, with_ties = FALSE)
close3  <- sum(LS$m <= 3)
one_sc  <- sum(LS$m <= 8)
by1     <- sum(LS$m == 1)
pf30    <- sum(LS$pf >= 30)
turkey  <- sum(LL$thanksgiving)
turkey_g <- sum(played$thanksgiving)
r <- rle(played$res); streak <- max(r$lengths[r$values == "L"])
end_i <- cumsum(r$lengths)[which(r$values == "L" & r$lengths == streak)[1]]
sg <- played[(end_i - streak + 1):end_i, ]
streak_txt <- if (n_distinct(sg$season) == 1) glue("{sg$season[1]} Weeks {min(sg$week)}–{max(sg$week)}") else
  glue("{sg$season[1]} Wk {sg$week[1]} to {last(sg$season)} Wk {last(sg$week)}")
own_vs_LA  <- sum(LL$team == "DET" & LL$opp == "LA")
own_vs_DET <- sum(LL$team == "LA"  & LL$opp == "DET")

P <- load_player_stats(seasons = 2009:max(st$season), summary_level = "week") %>%
  filter(player_id == QB_ID, season_type == "REG")
PS <- played %>% left_join(P, by = c("season", "week")) %>%
  group_by(res) %>%
  summarise(yds = sum(passing_yards, na.rm = TRUE), td = sum(passing_tds, na.rm = TRUE),
            int = sum(passing_interceptions, na.rm = TRUE), sk = sum(sacks_suffered, na.rm = TRUE),
            .groups = "drop")
if (any(played$manual)) PS <- PS %>%
  mutate(yds = yds + (res == "L") * TODAY$yds, td = td + (res == "L") * TODAY$td,
         int = int + (res == "L") * TODAY$int, sk = sk + (res == "L") * TODAY$sk)
psL <- PS %>% filter(res == "L"); psW <- PS %>% filter(res == "W")

fmt <- scales::comma
gtxt <- function(g) glue("{g$season} Wk {g$week} {if_else(g$home, 'vs', 'at')} {g$opp}, {g$pf}–{g$pa}")

# ---------------------------------------------------------------------------
# Pills
# ---------------------------------------------------------------------------
lum <- function(hex) {
  v <- col2rgb(hex) / 255
  v <- ifelse(v <= .03928, v / 12.92, ((v + .055) / 1.055)^2.4)
  .2126 * v[1, ] + .7152 * v[2, ] + .0722 * v[3, ]
}
ink <- function(hex) if_else(lum(hex) > .35, "#0D1117", "#FFFFFF")

pills <- bind_rows(L, pend) %>%
  arrange(gd) %>%
  mutate(n = cumsum(res != "T") , kind = case_when(res == "T" ~ "tie", res == "TBD" ~ "pend", TRUE ~ "loss"),
         bg = tcol[opp], fg = ink(bg))

pill_html <- function(p) {
  img <- glue('<span class="pl"><img src="{logo_url[p$opp]}"></span>')
  if (p$kind == "pend")
    return(glue('<div class="pill pend" title="{p$opp}">{img}<b>#{p$n}?</b></div>'))
  if (p$kind == "tie")
    return(glue('<div class="pill tie" style="--c:{p$bg}">{img}<b>{p$pf}–{p$pa}</b><s>TIE</s></div>'))
  if (is.na(p$pf))
    return(glue('<div class="pill rec">{img}<b>#{p$n}</b><u>RECORD</u></div>'))
  big <- if (p$n %% 25 == 0 || p$n == RECORD_L) glue('<u>#{p$n}</u>') else ""
  if (p$n == RECORD_L + 1) big <- '<u>RECORD</u>'
  cls <- if (p$n == RECORD_L + 1) "pill rec" else "pill"
  glue('<div class="{cls}" style="background:{p$bg};color:{p$fg}">{img}<b>{p$pf}–{p$pa}</b>{big}</div>')
}

# Playoff losses: shown below the seasons, not counted in the total
PO <- S_all %>% filter(game_type != "REG", home_qb_id == QB_ID | away_qb_id == QB_ID, !is.na(result)) %>%
  mutate(home = home_qb_id == QB_ID,
         team = fr(if_else(home, home_team, away_team)), opp = fr(if_else(home, away_team, home_team)),
         pf = if_else(home, home_score, away_score), pa = if_else(home, away_score, home_score)) %>%
  arrange(gameday)
po_w <- sum(PO$pf > PO$pa); po_l <- sum(PO$pf < PO$pa)
rnd <- c(WC = "WC", DIV = "Div", CON = "Conf", SB = "SB")
po_pills <- PO %>% filter(pf < pa) %>% pmap_chr(function(...) {
  p <- list(...)
  bg <- tcol[p$opp]
  glue('<div class="pill po" style="background:{bg};color:{ink(bg)}"><span class="pl"><img src="{logo_url[p$opp]}"></span><b>{p$pf}–{p$pa}</b><u>{p$season} {rnd[p$game_type]}</u></div>')
}) %>% paste(collapse = "")
po_row <- glue('<div class="row po"><div class="yr"><span>Playoffs*</span><i>{po_w}-{po_l}</i></div>
  <div class="pills">{po_pills}</div><div class="cum">*</div></div>')

season_rows <- pills %>% group_by(season) %>% group_split() %>% map_chr(function(d) {
  tm <- d$team[1]
  cum <- max(d$n)
  rec <- played %>% filter(season == d$season[1]) %>%
    summarise(w = sum(res == "W"), l = sum(res == "L"), t = sum(res == "T"))
  rtxt <- if (rec$t > 0) glue("{rec$w}-{rec$l}-{rec$t}") else glue("{rec$w}-{rec$l}")
  ps <- map_chr(seq_len(nrow(d)), ~ pill_html(d[.x, ])) %>% paste(collapse = "")
  glue('<div class="row {tolower(tm)}"><div class="yr"><img src="{logo_url[tm]}"><span>{d$season[1]}</span><i>{rtxt}</i></div>
  <div class="pills">{ps}</div><div class="cum">{cum}</div></div>')
}) %>% paste(collapse = "\n")

# opponent grid: 32 teams, count of losses, never-beaten in grey
grid <- tibble(opp = all_teams) %>%
  left_join(by_opp, by = "opp") %>% mutate(n = coalesce(n, 0L)) %>%
  left_join(never_rec, by = "opp") %>%
  arrange(desc(n), opp) %>%
  mutate(cell = pmap_chr(list(opp, n, w), function(o, n, w) {
    pend_add <- if (!is.na(opp_pend) && o == opp_pend) '<em>+1?</em>' else ""
    if (o %in% never) glue('<div class="g never"><img src="{logo_url[o]}"><b>0</b><span>{w}-0</span></div>')
    else glue('<div class="g" style="--c:{tcol[o]}"><img src="{logo_url[o]}"><b>{n}</b>{pend_add}</div>')
  })) %>% pull(cell) %>% paste(collapse = "")

never_txt <- never_rec %>% arrange(desc(w)) %>%
  mutate(t = glue("{Teams$team_nick[match(opp, Teams$team_abbr)]} ({w}-0)")) %>% pull(t)
never_txt <- glue("{paste(never_txt[-length(never_txt)], collapse = ', ')} and {last(never_txt)}")

tg <- L %>% filter(res == "T")
tie_txt <- glue("{tg$season} {if_else(tg$home, 'vs', 'at')} {Teams$team_nick[match(tg$opp, Teams$team_abbr)]}, {tg$pf}–{tg$pa}")
mg <- played %>% filter(manual)
today_txt <- format(max(LL$gd), "%b. %e, %Y") %>% str_squish()
manual_txt <- if (nrow(mg)) glue("{format(mg$gd, '%b. %e') %>% str_squish()} at {mg$opp} entered by hand ({TODAY$yds} yds, {TODAY$td} TD, {TODAY$int} INT, {TODAY$sk} sacks) until nflverse posts it.") else ""
last_txt <- format(max(played$gd), "%b. %e, %Y") %>% str_squish()
pend_txt <- if (nrow(pend)) glue("Dashed pill: {format(pend$gd, '%b. %e') %>% str_squish()} {if_else(pend$home, 'vs', 'at')} {pend$opp}, in progress.") else ""

# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
W <- 1840
css <- '
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #0D1117; font-family: "Barlow Semi Condensed", sans-serif; color: #F0F3F5; }
#shot, #graphic { width: 1840px; }
#graphic { padding: 44px 48px 30px; background:
  radial-gradient(1100px 520px at 90% -10%, rgba(255,209,0,.13), transparent 60%),
  radial-gradient(900px 500px at 0% 0%, rgba(0,118,182,.20), transparent 60%), #0D1117; }
.kicker { font-size: 17px; letter-spacing: .22em; text-transform: uppercase; color: #FFD100; font-weight: 600; }
h1 { font-size: 64px; line-height: .98; font-weight: 700; margin: 8px 0 12px; letter-spacing: -.01em; }
h1 em { font-style: normal; color: #FFD100; }
.dek { font-size: 22px; color: #C3DDFD; line-height: 1.35; max-width: 1200px; }
.dek b { color: #F0F3F5; font-weight: 600; }
.wrap { display: grid; grid-template-columns: 1210px 1fr; gap: 40px; margin-top: 26px; }
.row { display: grid; grid-template-columns: 150px 1fr 46px; align-items: center; height: 38px; border-left: 4px solid; padding-left: 10px; }
.row.det { border-color: #0076B6; } .row.la { border-color: #FFD100; }
.row.la:first-of-type, .row.det + .row.la { margin-top: 14px; }
.yr { display: flex; align-items: center; gap: 8px; font-size: 21px; font-weight: 700; }
.yr img { width: 26px; height: 26px; }
.yr i { font-style: normal; font-size: 14px; color: #8B98A9; font-weight: 400; }
.pills { display: flex; gap: 4px; }
.pill { position: relative; width: 78px; height: 30px; border-radius: 15px; display: flex; align-items: center; gap: 4px;
  padding: 0 6px 0 3px; font-size: 14.5px; white-space: nowrap; font-weight: 600; box-shadow: inset 0 0 0 1px rgba(255,255,255,.18); }
.pl { width: 23px; height: 23px; border-radius: 50%; background: #fff; display: grid; place-items: center; flex: none; }
.pl img { width: 18px; height: 18px; }
.pill b { font-weight: 600; letter-spacing: .01em; }
.pill u { position: absolute; top: -9px; right: -4px; text-decoration: none; background: #F94144; color: #fff;
  font-size: 11px; font-weight: 700; border-radius: 8px; padding: 0 5px; line-height: 15px; }
.pill.tie { width: 78px; background: linear-gradient(90deg, var(--c) 50%, transparent 50%); box-shadow: inset 0 0 0 2px var(--c); color: #fff; }
.pill.tie s { position: absolute; right: -2px; top: -9px; text-decoration: none; font-size: 10px; background: #8B98A9; color: #0D1117; border-radius: 7px; padding: 0 4px; line-height: 14px; font-weight: 700; }
.pill.rec { box-shadow: 0 0 0 2px #0D1117, 0 0 0 4px #F94144, 0 0 18px 4px rgba(249,65,68,.55); }
.pill.rec:not([style]) { background: #AA0000; color: #fff; }
.pill.rec u { right: -14px; }
.pill.pend { background: repeating-linear-gradient(135deg, rgba(249,65,68,.22) 0 6px, transparent 6px 12px);
  box-shadow: inset 0 0 0 2px #F94144; color: #F94144; }
.pill.pend b { font-size: 16px; font-weight: 700; }
.row.po { border-color: #4A5568; border-left-style: dashed; margin-top: 22px; }
.row.po .yr span { font-size: 19px; color: #A9B4C2; }
.pill.po { opacity: .8; }
.pill.po u { background: #2D3748; color: #C3CCD6; right: auto; left: 50%; transform: translateX(-50%); top: -10px; white-space: nowrap; font-weight: 600; }
.cum { text-align: right; font-size: 18px; font-weight: 700; color: #8B98A9; }
.colhead { display: grid; grid-template-columns: 150px 1fr 46px; padding-left: 14px; font-size: 13px; color: #8B98A9;
  text-transform: uppercase; letter-spacing: .1em; margin-bottom: 6px; }
.colhead span:last-child { text-align: right; }
.side h3 { font-size: 15px; letter-spacing: .18em; text-transform: uppercase; color: #FFD100; font-weight: 600; margin-bottom: 10px; }
.side h3 + p { font-size: 16px; color: #8B98A9; margin: -4px 0 12px; line-height: 1.3; }
.grid { display: grid; grid-template-columns: repeat(8, 1fr); gap: 6px; margin-bottom: 24px; }
.g { position: relative; height: 58px; border-radius: 10px; background: color-mix(in srgb, var(--c) 30%, #161B22);
  border: 1px solid color-mix(in srgb, var(--c) 60%, transparent); display: grid; place-items: center; }
.g img { width: 26px; height: 26px; margin-top: 4px; }
.g b { font-size: 17px; font-weight: 700; line-height: 1; margin-top: -4px; }
.g em { position: absolute; top: 2px; right: 4px; font-style: normal; font-size: 11px; color: #F94144; font-weight: 700; }
.g.never { background: #161B22; border: 1px dashed #4A5568; }
.g.never img { filter: grayscale(1); opacity: .45; }
.g.never b { color: #4A5568; }
.g.never span { position: absolute; top: 2px; right: 4px; font-size: 11px; color: #3FB950; font-weight: 700; }
.facts { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.f { background: #161B22; border: 1px solid #2D3748; border-radius: 10px; padding: 11px 14px; }
.f b { display: block; font-size: 30px; font-weight: 700; line-height: 1; color: #F0F3F5; }
.f b small { font-size: 17px; color: #8B98A9; font-weight: 600; }
.f span { display: block; font-size: 15px; color: #A9B4C2; line-height: 1.25; margin-top: 4px; }
.f.wide { grid-column: span 2; }
.f.red b { color: #F94144; }
.credit { display: flex; justify-content: space-between; gap: 30px; margin-top: 24px; padding-top: 12px;
  border-top: 1px solid #2D3748; font-size: 14px; color: #8B98A9; line-height: 1.35; }
.credit b { color: #F0F3F5; font-weight: 600; }
.credit span:last-child { white-space: nowrap; }
'

fact <- function(big, small, cls = "") glue('<div class="f {cls}"><b>{big}</b><span>{small}</span></div>')

facts <- paste(
  fact(glue("{fmt(round(mean(LS$pf), 1))} <small>to</small> {round(mean(LS$pa), 1)}"),
       glue("Average score of his losses. Beaten by {round(mean(LS$m), 1)} a game")),
  fact(glue("{one_sc} <small>of {n_L}</small>"),
       glue("One-score losses (8 or fewer). {close3} by 3 or fewer, {by1} by a single point")),
  fact(glue("{psL$td} TD · {psL$int} INT"),
       glue("{fmt(psL$yds)} passing yards and {psL$sk} sacks in losses. In wins: {psW$td} TD, {psW$int} INT")),
  fact(glue("{pf30}"),
       glue("Times his team scored 30+ and still lost. Most: {gtxt(shootout)}")),
  fact(glue("{worst$pf}–{worst$pa}"),
       glue("Worst loss: {worst$season} Wk {worst$week} {if_else(worst$home, 'vs', 'at')} Tampa Bay"), "red"),
  fact(glue("{turkey} <small>of {turkey_g}</small>"),
       "Thanksgiving starts in Detroit that ended in a loss"),
  fact(glue("{streak}"),
       glue("Longest losing streak ({streak_txt})")),
  fact(glue("{own_vs_LA} + {own_vs_DET}"),
       glue("He has lost to both of his own teams: the Rams {own_vs_LA}× as a Lion, the Lions {own_vs_DET}× as a Ram")),
  sep = "\n")

body <- glue('
<div class="kicker">Most losses by a starting quarterback · NFL history</div>
<h1>Matthew Stafford is the NFL&rsquo;s <em>biggest loser</em></h1>
<p class="dek">Vinny Testaverde lost {RECORD_L} starts from 1987 to 2007, the most of any quarterback. On {today_txt}, Stafford lost his <b>{n_L}th</b> and took the record: he is now {n_W}-{n_L}-{n_T}, or <b>{half_tot} losses</b> counting his 2019 tie as half. <b>{n_beat} different teams</b> have beaten him. Every regular-season loss since 2009, colored by who did it.</p>
<div class="wrap">
  <div>
    <div class="colhead"><span>Season · record</span><span>Each loss: opponent and final score</span><span>Total</span></div>
    {season_rows}
    {po_row}
  </div>
  <div class="side">
    <h3>{n_beat} teams have beaten him</h3>
    <p>Losses by opponent. Never beaten him: {never_txt}.</p>
    <div class="grid">{grid}</div>
    <h3>How he loses</h3>
    <div class="facts">{facts}</div>
  </div>
</div>
<div class="credit"><span>Regular season starts only. *Playoff losses ({po_l}, shown last) are not counted in the {n_L}; he is {po_w}-{po_l} in the playoffs with a Super Bowl win. Tie ({tie_txt}) shown half filled; red tags mark every 25th loss and No. {RECORD_L}, which tied Testaverde. {manual_txt} Through {last_txt}.</span>
<span>Data: <b>nflverse / nflfastR</b> · Graphic: <b>McCade Pearson</b></span></div>
')

html <- glue('<!DOCTYPE html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@300;400;600;700&display=swap" rel="stylesheet">
<style>{css}</style></head>
<body><div id="shot"><div id="graphic">
{body}
</div></div></body></html>')
writeLines(html, "stafford_losses.html", useBytes = TRUE)

webshot2::webshot("stafford_losses.html", "stafford_losses.png", selector = "#shot",
                  vwidth = W, vheight = 1400, zoom = 2, delay = 3)
cat("losses", n_L, "ties", n_T, "next", next_n, "beaten by", n_beat, "never", never, "\n")
