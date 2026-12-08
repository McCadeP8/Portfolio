# NFL division-vs-division sweeps since 2002 (the 14-2 club, plus the 13-3s)
#
# Run from this folder:
#   "/c/Program Files/R/R-4.4.3/bin/Rscript.exe" division_sweeps.R
# Writes division_sweeps.html (the graphic as a page) and division_sweeps.png
# (rendered with webshot2 / headless Chrome at 2x). webshot2 crops to the
# selector's content box, so #shot is an unpadded wrapper around #graphic.

suppressMessages({
  library(tidyverse)
  library(nflfastR)
  library(glue)
})

Games <- nflreadr::load_schedules()
Teams <- nflfastR::teams_colors_logos %>%
  select(team_abbr, team_name, team_nick, team_division, team_color, team_logo_espn)

# ---- one row per team per regular-season game --------------------------
reg <- Games %>%
  filter(season >= 2002, game_type == "REG", !is.na(result))

long <- bind_rows(
  reg %>% transmute(game_id, season, week, team = home_team, opp = away_team,
                    pf = home_score, pa = away_score, home = TRUE),
  reg %>% transmute(game_id, season, week, team = away_team, opp = home_team,
                    pf = away_score, pa = home_score, home = FALSE)
) %>%
  left_join(Teams %>% select(team_abbr, div = team_division), by = c("team" = "team_abbr")) %>%
  left_join(Teams %>% select(team_abbr, opp_div = team_division), by = c("opp" = "team_abbr")) %>%
  mutate(w = pf > pa, l = pf < pa, t = pf == pa)

season_rec <- long %>%
  group_by(season, team) %>%
  summarise(sw = sum(w), sl = sum(l), st = sum(t), .groups = "drop")

# ---- division vs division, from the winning side's point of view -------
dvd <- long %>%
  filter(div != opp_div) %>%
  group_by(season, div, opp_div) %>%
  summarise(games = n(), w = sum(w), l = sum(l), t = sum(t),
            pf = sum(pf), pa = sum(pa), .groups = "drop") %>%
  filter(games >= 15, w >= 13) %>%          # full 4-vs-4 slate, 13+ wins
  mutate(diff = pf - pa, margin = diff / games) %>%
  arrange(desc(w), season)

print(dvd, n = Inf)

last_week_2026 <- max(reg$week[reg$season == 2026])

# ---- detail for each 14-2 ----------------------------------------------
fourteen <- dvd %>% filter(w == 14) %>% arrange(desc(season))

team_lines <- function(s, d, od) {
  long %>%
    filter(season == s, div == d, opp_div == od) %>%
    group_by(team) %>%
    summarise(w = sum(w), l = sum(l), t = sum(t), pf = sum(pf), pa = sum(pa), .groups = "drop") %>%
    mutate(diff = pf - pa) %>%
    left_join(season_rec %>% filter(season == s), by = "team") %>%
    left_join(Teams, by = c("team" = "team_abbr")) %>%
    arrange(desc(w - l), desc(diff))
}

blowouts <- function(s, d, od) {
  g <- long %>% filter(season == s, div == d, opp_div == od)
  losses <- g %>% filter(l) %>% arrange(week)
  big <- g %>% slice_max(pf - pa, n = 1, with_ties = FALSE)
  list(losses = losses, big = big)
}

fmt_diff <- function(x) ifelse(x > 0, paste0("+", x), as.character(x))
fmt_rec  <- function(w, l, t = 0) ifelse(t > 0, glue("{w}-{l}-{t}"), glue("{w}-{l}"))
title_div <- function(x) str_replace(x, "^(AFC|NFC) ", "\\1&nbsp;")

logo <- function(abbr, cls = "logo") {
  u <- Teams$team_logo_espn[Teams$team_abbr == abbr]
  glue('<img class="{cls}" src="{u}" alt="{abbr}">')
}

tile <- function(r, winner) {
  glue('
  <div class="tile {if (winner) "win" else "lose"}">
    {logo(r$team)}
    <div class="tr">{fmt_rec(r$w, r$l, r$t)}</div>
    <div class="td {ifelse(r$diff >= 0, "pos", "neg")}">{fmt_diff(r$diff)}</div>
    <div class="ts">{fmt_rec(r$sw, r$sl, r$st)}</div>
  </div>')
}

card <- function(i) {
  m <- fourteen[i, ]
  W <- team_lines(m$season, m$div, m$opp_div)
  L <- team_lines(m$season, m$opp_div, m$div)
  b <- blowouts(m$season, m$div, m$opp_div)
  loss_txt <- b$losses %>%
    mutate(txt = glue("Wk {week}: <b>{opp}</b> {pa}, {team} {pf}")) %>%
    pull(txt) %>% paste(collapse = " &nbsp;·&nbsp; ")
  big <- b$big
  big_txt <- glue("Wk {big$week}: <b>{big$team}</b> {big$pf}, {big$opp} {big$pa}")
  unbeaten <- W %>% filter(l == 0, t == 0) %>% nrow()
  is_new <- m$season == 2026
  season_note <- if (is_new) glue("2026 · thru Wk {last_week_2026}") else m$season

  glue('
  <section class="card{if (is_new) " new" else ""}">
    <div class="left">
      <div class="season">{season_note}{if (is_new) "<span class=\\"badge\\">NEW</span>" else ""}</div>
      <div class="div">{title_div(m$div)}</div>
      <div class="over">over the {m$opp_div}</div>
      <div class="rec">14<span>-</span>2</div>
      <div class="stats">
        <div><b>{m$pf}</b><i>PF</i></div>
        <div><b>{m$pa}</b><i>PA</i></div>
        <div><b class="pos">{fmt_diff(m$diff)}</b><i>Diff</i></div>
        <div><b>{sprintf("%+.1f", m$margin)}</b><i>Per game</i></div>
      </div>
    </div>
    <div class="right">
      <div class="rowlab"><span>{str_remove(m$div, "^(AFC|NFC) ")}</span><em>{unbeaten} unbeaten</em></div>
      <div class="tiles">{paste(map_chr(seq_len(nrow(W)), ~ tile(W[.x, ], TRUE)), collapse = "")}</div>
      <div class="rowlab lose"><span>{str_remove(m$opp_div, "^(AFC|NFC) ")}</span></div>
      <div class="tiles">{paste(map_chr(seq_len(nrow(L)), ~ tile(L[.x, ], FALSE)), collapse = "")}</div>
      <div class="foot"><span class="k">Losses</span> {loss_txt}</div>
      <div class="foot"><span class="k">Biggest win</span> {big_txt}</div>
    </div>
  </section>')
}

thirteen <- dvd %>% filter(w == 13) %>% arrange(desc(diff))
chip <- function(i) {
  m <- thirteen[i, ]
  glue('<div class="chip"><b>{m$season}</b> {m$div} <span>over</span> {m$opp_div}
        <em class="{ifelse(m$diff >= 0, "pos", "neg")}">{fmt_diff(m$diff)}</em></div>')
}

css <- '
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #0D1117; font-family: "Barlow Semi Condensed", sans-serif; color: #F0F3F5; }
#shot { width: 1200px; }
#graphic { width: 1200px; padding: 44px 48px 30px; background:
  radial-gradient(1200px 500px at 85% -10%, rgba(62,146,204,.20), transparent 60%), #0D1117; }
.kicker { font-size: 17px; letter-spacing: .22em; text-transform: uppercase; color: #6FB1FC; font-weight: 600; }
h1 { font-size: 62px; line-height: 1; font-weight: 700; margin: 8px 0 10px; letter-spacing: -.01em; }
h1 em { font-style: normal; color: #6FB1FC; }
.dek { font-size: 21px; color: #C3DDFD; font-weight: 400; max-width: 1000px; line-height: 1.35; }
.dek b { color: #F0F3F5; font-weight: 600; }
.legend { display: flex; gap: 22px; margin: 20px 0 16px; font-size: 14px; color: #8B98A9; text-transform: uppercase; letter-spacing: .08em; }
.legend span b { color: #F0F3F5; font-weight: 600; }
.card { display: grid; grid-template-columns: 330px 1fr; gap: 26px; background: #1C1F26;
  border: 1px solid #2D3748; border-left: 5px solid #3E92CC; border-radius: 10px; padding: 20px 24px 16px; margin-bottom: 14px; }
.card.new { border-color: #3E92CC; border-left-color: #6FB1FC; box-shadow: 0 0 0 1px #3E92CC, 0 10px 40px rgba(62,146,204,.18); }
.season { font-size: 16px; color: #6FB1FC; font-weight: 600; letter-spacing: .1em; text-transform: uppercase; display: flex; align-items: center; gap: 10px; }
.badge { background: #6FB1FC; color: #0D1117; font-size: 12px; padding: 2px 8px; border-radius: 4px; letter-spacing: .12em; font-weight: 700; }
.div { font-size: 40px; font-weight: 700; line-height: 1.05; margin-top: 2px; }
.over { font-size: 18px; color: #8B98A9; margin-top: 1px; }
.rec { font-size: 76px; font-weight: 700; line-height: .95; margin: 8px 0 10px; color: #C3DDFD; }
.rec span { color: #3E92CC; margin: 0 2px; }
.stats { display: grid; grid-template-columns: repeat(4, auto); gap: 4px 16px; justify-content: start; }
.stats div { display: flex; flex-direction: column; }
.stats b { font-size: 22px; font-weight: 600; line-height: 1.1; }
.stats i { font-style: normal; font-size: 12px; color: #8B98A9; text-transform: uppercase; letter-spacing: .1em; }
.pos { color: #43AA8B; } .neg { color: #F94144; }
.right { display: flex; flex-direction: column; justify-content: center; }
.rowlab { font-size: 13px; text-transform: uppercase; letter-spacing: .14em; color: #6FB1FC; font-weight: 600; display: flex; gap: 12px; margin-bottom: 4px; }
.rowlab em { font-style: normal; color: #8B98A9; font-weight: 400; }
.rowlab.lose { color: #8B98A9; margin-top: 8px; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
.tile { display: grid; grid-template-columns: 46px 1fr auto; grid-template-rows: auto auto; align-items: center;
  column-gap: 10px; background: #0D1117; border: 1px solid #2D3748; border-radius: 8px; padding: 6px 10px; }
.tile .logo { width: 44px; height: 44px; grid-row: span 2; object-fit: contain; }
.tile.lose .logo { opacity: .55; filter: grayscale(.6); }
.tr { font-size: 24px; font-weight: 700; line-height: 1; }
.tile.lose .tr { color: #8B98A9; }
.td { font-size: 17px; font-weight: 600; text-align: right; line-height: 1; }
.ts { font-size: 12px; color: #8B98A9; text-transform: uppercase; letter-spacing: .06em; grid-column: 2 / span 2; margin-top: 3px; }
.ts::before { content: "Season "; }
.foot { font-size: 15px; color: #C3DDFD; margin-top: 8px; }
.foot + .foot { margin-top: 2px; }
.foot .k { display: inline-block; width: 92px; font-size: 12px; text-transform: uppercase; letter-spacing: .12em; color: #8B98A9; }
.foot b { color: #F0F3F5; }
h2 { font-size: 17px; letter-spacing: .2em; text-transform: uppercase; color: #6FB1FC; font-weight: 600; margin: 22px 0 10px; }
h2 span { color: #8B98A9; letter-spacing: .06em; text-transform: none; font-weight: 400; margin-left: 8px; }
.chips { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; }
.chip { background: #1C1F26; border: 1px solid #2D3748; border-radius: 8px; padding: 8px 12px; font-size: 15px; line-height: 1.25; }
.chip b { color: #6FB1FC; display: block; font-size: 14px; }
.chip span { color: #8B98A9; }
.chip em { font-style: normal; font-weight: 600; display: block; margin-top: 2px; }
.credit { display: flex; justify-content: space-between; margin-top: 22px; padding-top: 12px; border-top: 1px solid #2D3748;
  font-size: 14px; color: #8B98A9; }
.credit b { color: #F0F3F5; font-weight: 600; }
'

total_14 <- nrow(fourteen)
victim_tab <- count(fourteen, opp_div, sort = TRUE)
victim <- victim_tab$opp_div[1]
victim_n <- c("one", "two", "three", "four", "five")[victim_tab$n[1]]
n_matchups <- long %>% filter(div != opp_div) %>% count(season, div, opp_div) %>%
  filter(n >= 15) %>% nrow() / 2

html <- glue('<!DOCTYPE html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@300;400;600;700&display=swap" rel="stylesheet">
<style>{css}</style></head>
<body><div id="shot"><div id="graphic">
  <div class="kicker">NFL · Division vs. division · Since 2002</div>
  <h1>The 14-2 Club <em>just got its fifth member</em></h1>
  <div class="dek">Every season each division plays a full 16-game slate against one division from the other conference
    and one from its own. Out of {n_matchups} of those matchups since realignment, only <b>{total_14}</b> have finished 14-2
    (nobody has gone 15-1), and the <b>{victim}</b> was on the wrong end of {victim_n} of them.</div>
  <div class="legend">
    <span><b>4-0</b> Record vs. other division</span>
    <span><b class="pos">+62</b> Point diff in those games</span>
    <span><b>Season 12-5</b> Full regular-season record</span>
  </div>
  {paste(map_chr(seq_len(total_14), card), collapse = "\n")}
  <h2>The 13-3s <span>sorted by point differential</span></h2>
  <div class="chips">{paste(map_chr(seq_len(nrow(thirteen)), chip), collapse = "")}</div>
  <div class="credit"><span>Regular season only, 2002–2026. 2026 records through Week {last_week_2026}.</span>
    <span>Data: <b>nflfastR</b> · Graphic: <b>@McCadeP8</b></span></div>
</div></div></body></html>')

writeLines(html, "division_sweeps.html")

webshot2::webshot("division_sweeps.html", "division_sweeps.png",
                  selector = "#shot", vwidth = 1200, vheight = 3200,
                  zoom = 2, delay = 2.5)
cat("wrote division_sweeps.png\n")
