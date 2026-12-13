# Points scored by every NFL team at every stadium since 2002 (32-team era)
#
# Run from this folder:
#   "/c/Program Files/R/R-4.4.3/bin/Rscript.exe" stadium_points.R
# Writes two graphics, each as HTML and a 2x PNG (webshot2 / headless Chrome):
#   home_stadiums.*  every building each team has played true home games in
#   road_stadiums.*  team x road venue heat map (points per game, total points)

source("prep.R")

last_game <- max(G$gameday)
last_txt  <- format(as.Date(last_game), "%b. %e, %Y") %>% str_squish()
fmt  <- function(x) scales::comma(x)
logo <- function(abbr, cls = "logo") {
  u <- Teams$team_logo_espn[Teams$team_abbr == abbr]
  glue('<img class="{cls}" src="{u}" alt="{abbr}">')
}

css_base <- '
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #0D1117; font-family: "Barlow Semi Condensed", sans-serif; color: #F0F3F5; }
#graphic { padding: 44px 48px 30px; background:
  radial-gradient(1200px 500px at 85% -10%, rgba(62,146,204,.20), transparent 60%), #0D1117; }
.kicker { font-size: 17px; letter-spacing: .22em; text-transform: uppercase; color: #6FB1FC; font-weight: 600; }
h1 { font-size: 58px; line-height: 1; font-weight: 700; margin: 8px 0 10px; letter-spacing: -.01em; }
h1 em { font-style: normal; color: #6FB1FC; }
h1 em.red { color: #F94144; }
.dek { font-size: 21px; color: #C3DDFD; font-weight: 400; max-width: 1080px; line-height: 1.35; }
.dek b { color: #F0F3F5; font-weight: 600; }
.legend { display: flex; gap: 24px; align-items: center; margin: 20px 0 16px; font-size: 14px; color: #8B98A9;
  text-transform: uppercase; letter-spacing: .08em; }
.legend i { display: inline-block; width: 22px; height: 12px; border-radius: 3px; vertical-align: -1px; margin-right: 6px; }
.credit { display: flex; justify-content: space-between; gap: 30px; margin-top: 22px; padding-top: 12px;
  border-top: 1px solid #2D3748; font-size: 14px; color: #8B98A9; line-height: 1.35; }
.credit b { color: #F0F3F5; font-weight: 600; }
.credit span:last-child { white-space: nowrap; }
'

page <- function(width, css, body) glue('<!DOCTYPE html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@300;400;600;700&display=swap" rel="stylesheet">
<style>{css_base}
#shot, #graphic {{ width: {width}px; }}
{css}</style></head>
<body><div id="shot"><div id="graphic">
{body}
</div></div></body></html>')

shoot <- function(name, width, height) {
  webshot2::webshot(glue("{name}.html"), glue("{name}.png"), selector = "#shot",
                    vwidth = width, vheight = height, zoom = 2, delay = 3)
  cat("wrote", glue("{name}.png"), "\n")
}

# =========================================================================
# 1. HOME: stacked bar of points by building, one bar per team
# =========================================================================
cur_season <- max(G$season)
H <- home %>%
  group_by(team) %>%
  mutate(kind = case_when(home_cat != "bldg" ~ home_cat,
                          !regular ~ "temp",
                          last == max(last[regular]) ~ "current",
                          TRUE ~ "former")) %>%
  # buildings oldest first, then the neutral-site games the team hosted
  arrange(home_cat != "bldg", home_cat == "sb", first, .by_group = TRUE) %>%
  ungroup()

team_tot <- H %>% group_by(team) %>%
  summarise(pts = sum(pts), g = sum(g), n_bldg = sum(home_cat == "bldg"), n_reg = sum(regular), .groups = "drop") %>%
  arrange(desc(pts))

bar_px  <- 760
px_per  <- bar_px / max(team_tot$pts)

seg_html <- function(r) {
  w <- r$pts * px_per
  yrs <- if (r$kind %in% c("intl", "sb")) glue("{r$g} g") else
    if (r$first == r$last) r$first else glue("{r$first}–{str_sub(r$last, 3)}")
  lab <- case_when(
    w >= 150 ~ glue('<b>{r$vname}</b><span>{fmt(r$pts)} · {yrs}</span>'),
    w >= 70  ~ glue('<b>{fmt(r$pts)}</b>'),
    TRUE     ~ "")
  glue('<div class="seg {r$kind}" style="width:{sprintf("%.1f", w)}px">{lab}</div>')
}

note_html <- function(tm) {
  small <- H %>% filter(team == tm, pts * px_per < 150)
  if (nrow(small) == 0) return("")
  small %>%
    mutate(yrs = case_when(kind %in% c("intl", "sb") ~ detail,
                           first == last ~ as.character(first),
                           TRUE ~ glue("{first}–{str_sub(last, 3)}")),
           txt = glue('<span class="{kind}"><b>{vname}</b> {fmt(pts)} pts, {g} g ({yrs})</span>')) %>%
    pull(txt) %>% paste(collapse = "")
}

home_row <- function(i) {
  t <- team_tot[i, ]
  segs <- H %>% filter(team == t$team)
  glue('
  <div class="row">
    <div class="tm">{logo(t$team)}<span>{t$team}</span></div>
    <div class="nb">{t$n_bldg}</div>
    <div class="bar">{paste(map_chr(seq_len(nrow(segs)), ~ seg_html(segs[.x, ])), collapse = "")}
      <div class="tot">{fmt(t$pts)}</div></div>
    <div class="notes">{note_html(t$team)}</div>
  </div>')
}

n_moved   <- sum(team_tot$n_reg > 1)
n_one     <- sum(team_tot$n_bldg == 1)
saints_n  <- team_tot$n_bldg[team_tot$team == "NO"]

css_home <- '
.head { display: grid; grid-template-columns: 92px 52px 860px 1fr; font-size: 12px; color: #8B98A9; text-transform: uppercase;
  letter-spacing: .12em; margin-bottom: 6px; }
.row { display: grid; grid-template-columns: 92px 52px 860px 1fr; align-items: center; min-height: 46px; padding: 4px 0;
  border-top: 1px solid #1C1F26; }
.tm { display: flex; align-items: center; gap: 8px; font-size: 17px; font-weight: 600; }
.tm .logo { width: 28px; height: 28px; object-fit: contain; }
.nb { font-size: 18px; font-weight: 700; color: #6FB1FC; text-align: center; }
.bar { display: flex; align-items: center; height: 36px; }
.seg { height: 36px; display: flex; flex-direction: column; justify-content: center; padding: 0 8px; overflow: hidden;
  white-space: nowrap; line-height: 1.05; border-right: 2px solid #0D1117; }
.seg:first-child { border-radius: 4px 0 0 4px; }
.seg:last-of-type { border-radius: 0 4px 4px 0; border-right: 0; }
.seg b { font-size: 14.5px; font-weight: 600; }
.seg span { font-size: 12px; opacity: .8; margin-top: 2px; }
.seg.current { background: #3E92CC; color: #0D1117; }
.seg.former  { background: #C3DDFD; color: #0D1117; }
.seg.temp    { background: #F9C74F; color: #0D1117; padding: 0 2px; }
.seg.intl    { background: #F3722C; color: #0D1117; padding: 0 2px; }
.seg.sb      { background: #43AA8B; color: #0D1117; padding: 0 2px; }
.tot { font-size: 15px; font-weight: 600; color: #C3DDFD; margin-left: 10px; }
.notes { display: flex; flex-direction: column; gap: 1px; font-size: 12.5px; color: #8B98A9; line-height: 1.2; }
.notes b { color: #F0F3F5; font-weight: 600; }
.notes .temp b { color: #F9C74F; } .notes .intl b { color: #F3722C; } .notes .sb b { color: #43AA8B; } .notes .former b { color: #C3DDFD; } .notes .current b { color: #6FB1FC; }
'

home_body <- glue('
  <div class="kicker">NFL · Every home game · Since 2002</div>
  <h1>Home is where the points are <em>(and where they used to be)</em></h1>
  <div class="dek">Points scored in every game a team hosted since the league went to 32 teams, split by where it was played.
    <b>{n_moved}</b> franchises have moved into a new stadium, the Saints have scored at <b>{saints_n}</b> different
    &ldquo;home&rdquo; fields (thanks, Katrina), and only <b>{n_one}</b> teams have played every home game in one place.</div>
  <div class="legend">
    <span><i style="background:#3E92CC"></i>Current home</span>
    <span><i style="background:#C3DDFD"></i>Former home</span>
    <span><i style="background:#F9C74F"></i>Temporary / one-off</span>
    <span><i style="background:#F3722C"></i>International Series (as host)</span>
    <span><i style="background:#43AA8B"></i>Super Bowl (as designated home)</span>
  </div>
  <div class="head"><span>Team</span><span>Homes</span><span>Points scored at each, oldest first</span><span>Small slivers</span></div>
  {paste(map_chr(seq_len(nrow(team_tot)), home_row), collapse = "\n")}
  <div class="credit"><span>Regular season and playoffs, 2002 through {last_txt}. Home is every game a team was the designated home team
    for, plus any game in its own stadium (Giants &ldquo;at&rdquo; Jets, Rams in Super Bowl LVI). Temporary homes: Katrina, snow, fires,
    a roof collapse, COVID, Toronto. Super Bowls in a team&rsquo;s own stadium count as that building. The Super Bowl is labeled by its year.
    Old Highmark Stadium is the Bills&rsquo; previous building (Ralph Wilson / New Era Field). Stadiums are labeled by their current or final names.</span>
    <span>Data: <b>nflfastR</b> · Graphic: <b>@McCadeP8</b></span></div>')

writeLines(page(1440, css_home, home_body), "home_stadiums.html")
shoot("home_stadiums", 1440, 2000)

# =========================================================================
# 2. ROAD: team x venue heat map
# =========================================================================
intl_groups <- tribble(
  ~col, ~label,
  "LON", "London", "MEX", "Mexico City", "GER", "Germany", "BRA", "Brazil", "OTH", "Elsewhere abroad")

host_order <- sort(Teams$team_abbr)
cols <- venues %>%
  filter(!intl | venue == "BUF01", venue %in% road$col) %>%
  left_join(G %>% mutate(venue = venue) %>% group_by(venue) %>% summarise(first = min(season), last = max(season)),
            by = "venue") %>%
  distinct(venue, .keep_all = TRUE) %>%
  mutate(host_i = match(host, host_order)) %>%
  arrange(host_i, first) %>%
  transmute(col = venue, host, label = vname) %>%
  bind_rows(intl_groups %>% mutate(host = "INTL")) %>%
  mutate(label = recode(label,
    "Memorial Stadium (Champaign)" = "Champaign", "Tiger Stadium (LSU)" = "Tiger Stadium",
    "Empower Field at Mile High" = "Mile High", "Lincoln Financial Field" = "Lincoln Financial",
    "Bank of America Stadium" = "Bank of America", "Rogers Centre (Toronto)" = "Rogers Centre (TOR)",
    "Mercedes-Benz Stadium" = "Mercedes-Benz", "LA Memorial Coliseum" = "LA Coliseum",
    "Huntington Bank Field" = "Huntington Bank", "Raymond James Stadium" = "Raymond James",
    "U.S. Bank Stadium" = "U.S. Bank", "Old Highmark Stadium" = "Old Highmark",
    "Caesars Superdome" = "Superdome"),
    label = str_remove(label, " Stadium$") %>% str_replace_all("&", "&amp;"),
    first_of_host = host != lag(host, default = ""))

# who calls each building home (for the "home" hatching)
own <- home_bldg %>% select(team, col = venue) %>% mutate(own = TRUE)

ramp <- colorRamp(c("#F94144", "#9B3445", "#2A3342", "#2D5F95", "#8FC4FD"))
ppg_col <- function(p) {
  x <- pmin(pmax(p, 0), 40)
  # stops at 0, 10, 21, 30, 40 points per game
  t <- approx(c(0, 10, 21, 30, 40), c(0, .25, .5, .75, 1), xout = x)$y
  m <- ramp(t)
  rgb(m[, 1], m[, 2], m[, 3], maxColorValue = 255)
}

R <- road %>% mutate(bg = ppg_col(ppg), fg = if_else(ppg >= 33, "#0D1117", "#F0F3F5"))
league_ppg <- sum(road$pts) / sum(road$g)
star <- R %>% filter(team == "BUF", col == "GNB00")
buf_gb <- long %>% filter(team == "BUF", venue == "GNB00") %>% arrange(season)
lowest3 <- R %>% filter(g >= 3) %>% arrange(ppg, pts) %>% head(6) %>%
  left_join(cols %>% select(col, label), by = "col") %>%
  mutate(label = coalesce(label, col))
n_pairs3 <- sum(R$g >= 3)

rows <- sort(Teams$team_abbr)
cell_html <- function(tm, cc) {
  r <- R %>% filter(team == tm, col == cc)
  hl <- if (tm == "BUF" && cc == "GNB00") " star" else ""
  band <- if (tm == "BUF" || cc == "GNB00") " band" else ""
  if (nrow(r) == 0) {
    is_own <- nrow(own %>% filter(team == tm, col == cc)) > 0
    return(glue('<div class="c{if (is_own) " own" else ""}{band}"></div>'))
  }
  one <- if (r$g == 1) " one" else ""
  glue('<div class="c v{one}{hl}" style="background:{r$bg};color:{r$fg}">{r$pts}</div>')
}

grid_rows <- map_chr(rows, function(tm) {
  cells <- map_chr(cols$col, ~ cell_html(tm, .x))
  glue('<div class="rl{if (tm == "BUF") " hot" else ""}">{logo(tm)}<span>{tm}</span></div>{paste(cells, collapse = "")}')
}) %>% paste(collapse = "\n")

# header: host logos spanning their columns, then rotated stadium names
host_runs <- rle(cols$host)
host_hdr <- map2_chr(host_runs$values, host_runs$lengths, function(h, n) {
  inner <- if (h == "INTL") '<span class="intl">Intl</span>' else logo(h)
  glue('<div class="hh" style="grid-column: span {n}">{inner}</div>')
}) %>% paste(collapse = "")
name_hdr <- map_chr(seq_len(nrow(cols)), function(i) {
  cl <- if (cols$col[i] == "GNB00") " hot" else ""
  glue('<div class="vn{cl}"><span>{cols$label[i]}</span></div>')
}) %>% paste(collapse = "")

# column separators between host groups
sep_css <- which(cols$first_of_host)[-1] %>%
  map_chr(~ glue('.grid > :nth-child({nrow(cols) + 1}n + {.x + 1}) {{ border-left: 2px solid #0D1117; }}')) %>%
  paste(collapse = "\n")

cell <- 21
css_road <- glue('
.wrap {{ display: grid; grid-template-columns: 72px repeat({nrow(cols)}, {cell}px); }}
.hdr1, .hdr2 {{ display: contents; }}
.hh {{ height: 34px; display: flex; align-items: center; justify-content: center; border-left: 2px solid #0D1117;
  border-bottom: 1px solid #2D3748; }}
.hh .logo {{ width: 24px; height: 24px; object-fit: contain; }}
.hh .intl {{ font-size: 12px; letter-spacing: .14em; text-transform: uppercase; color: #6FB1FC; font-weight: 600; }}
.vn {{ height: 128px; display: flex; justify-content: center; align-items: flex-end; padding-bottom: 6px; }}
.vn span {{ writing-mode: vertical-rl; transform: rotate(180deg); white-space: nowrap; font-size: 12.5px;
  line-height: 1; color: #C3DDFD; }}
.vn.hot span {{ color: #F94144; font-weight: 700; }}
.grid {{ display: contents; }}
.rl {{ height: {cell}px; display: flex; align-items: center; gap: 6px; font-size: 13.5px; font-weight: 600; }}
.rl .logo {{ width: 18px; height: 18px; object-fit: contain; }}
.rl.hot span {{ color: #F94144; }}
.c {{ height: {cell}px; border: 1px solid #0D1117; background: #161A21; font-size: 10px; font-weight: 600;
  display: flex; align-items: center; justify-content: center; letter-spacing: -.02em; }}
.c.own {{ background: repeating-linear-gradient(45deg, #1C1F26 0 3px, #2D3748 3px 5px); }}
.c.band {{ background-color: #1E2633; }}
.c.v.one {{ opacity: .72; }}
.c.star {{ outline: 3px solid #F0F3F5; outline-offset: -1px; position: relative; z-index: 2; font-size: 12px; font-weight: 700;
  box-shadow: 0 0 0 6px rgba(249,65,68,.35), 0 0 22px rgba(249,65,68,.6); }}
.scale {{ display: flex; align-items: center; gap: 10px; }}
.scale .bar {{ width: 220px; height: 12px; border-radius: 3px;
  background: linear-gradient(90deg, {paste(ppg_col(seq(0, 40, 2)), collapse = ",")}); }}
.scale .ticks {{ display: flex; justify-content: space-between; width: 220px; font-size: 11px; letter-spacing: 0; }}
.legend .sw {{ width: 18px; height: 14px; display: inline-block; vertical-align: -2px; margin-right: 6px; border-radius: 2px; }}
.low {{ margin-top: 22px; }}
.low h2 {{ font-size: 17px; letter-spacing: .2em; text-transform: uppercase; color: #6FB1FC; font-weight: 600; margin-bottom: 10px; }}
.low h2 span {{ color: #8B98A9; letter-spacing: .06em; text-transform: none; font-weight: 400; margin-left: 8px; }}
.chips {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; }}
.chip {{ background: #1C1F26; border: 1px solid #2D3748; border-radius: 8px; padding: 8px 12px; display: grid;
  grid-template-columns: 34px 1fr; column-gap: 10px; align-items: center; }}
.chip.first {{ border-color: #F94144; box-shadow: 0 0 0 1px #F94144; }}
.chip .logo {{ width: 34px; height: 34px; object-fit: contain; grid-row: span 2; }}
.chip b {{ font-size: 15px; line-height: 1.15; }}
.chip div {{ font-size: 13px; color: #8B98A9; line-height: 1.2; }}
.chip em {{ font-style: normal; color: #F94144; font-weight: 700; }}
{sep_css}
')

chip <- function(i) {
  r <- lowest3[i, ]
  glue('<div class="chip{if (i == 1) " first" else ""}">{logo(r$team)}<b>{r$team} at {r$label}</b>
        <div><em>{r$pts} pts</em> in {r$g} games · {sprintf("%.1f", r$ppg)}/g</div></div>')
}

road_body <- glue('
  <div class="kicker">NFL · Points scored on the road · Since 2002</div>
  <h1>The Bills have scored <em class="red">{star$pts} points</em> at Lambeau Field.<br><em>In {c("one","two","three","four")[star$g]} games.</em></h1>
  <div class="dek">Every team&rsquo;s points at every road stadium since 2002. Buffalo has visited Green Bay
    {star$g} times and scored {paste(buf_gb$pts, collapse = ", ")} ({paste(buf_gb$season, collapse = ", ")}).
    That&rsquo;s <b>{sprintf("%.1f", star$ppg)} points a game</b>, the lowest of all <b>{fmt(n_pairs3)}</b> team-and-stadium
    pairs with at least three games. The NFL average on the road is {sprintf("%.1f", league_ppg)}.</div>
  <div class="legend">
    <span class="scale"><span>Points per game</span>
      <span><span class="bar" style="display:block"></span>
      <span class="ticks"><span>0</span><span>10</span><span>21</span><span>30</span><span>40+</span></span></span></span>
    <span><b style="color:#F0F3F5">612</b> Total points scored there</span>
    <span><i class="sw" style="background:#3A4250;opacity:.72"></i>Faded = one game</span>
    <span><i class="sw" style="background:repeating-linear-gradient(45deg,#1C1F26 0 3px,#2D3748 3px 5px)"></i>Team&rsquo;s own home</span>
  </div>
  <div class="wrap">
    <div></div>{host_hdr}
    <div></div>{name_hdr}
    <div class="grid">{grid_rows}</div>
  </div>
  <div class="low"><h2>Worst road scoring at one stadium <span>minimum three games</span></h2>
    <div class="chips">{paste(map_chr(seq_len(nrow(lowest3)), chip), collapse = "")}</div></div>
  <div class="credit"><span>Regular season and playoffs, 2002 through {last_txt}. Road is every game a team played as the designated
    visitor outside its own stadium, including neutral-site Super Bowls and International Series games. Columns grouped by the team that plays there; former stadiums sit next to the current one, labeled by
    their final names. Shared stadiums (MetLife, SoFi) appear once. &ldquo;Elsewhere abroad&rdquo; is Madrid, Dublin, Paris and Melbourne.</span>
    <span>Data: <b>nflfastR</b> · Graphic: <b>@McCadeP8</b></span></div>')

road_w <- 48 * 2 + 72 + nrow(cols) * cell
writeLines(page(road_w, css_road, road_body), "road_stadiums.html")
shoot("road_stadiums", road_w, 1800)
