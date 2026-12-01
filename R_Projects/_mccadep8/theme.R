# McCadeP8 notebook theme, v2 ------------------------------------------------
# Shared by every R notebook in R_Projects: colors, ggplot2 theme, gt table
# theme and caption helper. Source it from a setup chunk:
#   source("_mccadep8/theme.R")

suppressPackageStartupMessages({
  library(ggplot2)
  library(ggtext)
  library(showtext)
  library(sysfonts)
  library(gt)
})

# COLORS ---------------------------------------------------------------------
p8 <- list(
  bg      = "#0D1117",  # page background
  panel   = "#141923",  # chart and table background (one step up from the page)
  card    = "#1C1F26",
  text    = "#F0F3F5",
  muted   = "#9AAABD",
  faint   = "#5B6B80",
  grid    = "#252D3A",
  border  = "#3E92CC",
  lighter = "#C3DDFD",
  light   = "#6FB1FC",
  medium  = "#326DA8",
  dark    = "#1D3557",
  red     = "#F94144",
  gold    = "#F9C74F",
  teal    = "#43AA8B",
  orange  = "#F3722C",
  purple  = "#9B7BD4"
)

McCadeP8_palette <- c("#6FB1FC", "#F94144", "#F9C74F", "#43AA8B", "#9B7BD4",
                      "#F3722C", "#C3DDFD", "#277DA1", "#577590")

# Kept so older code that indexes these names still works.
McCadeP8_theme_colors <- c(background = p8$bg, text = p8$text, panel = p8$panel,
                           border = p8$border, strip_text = p8$bg, lighter = p8$lighter,
                           light = p8$light, medium = p8$medium, dark = p8$dark)

# FONTS ----------------------------------------------------------------------
# Charts are drawn at 96 dpi x retina 2 in every notebook, so showtext renders at 192.
if (!"Barlow Semi Condensed" %in% sysfonts::font_families()) {
  sysfonts::font_add_google("Barlow Semi Condensed", "Barlow Semi Condensed",
                            regular.wt = 500, bold.wt = 700)
}
showtext::showtext_auto()
showtext::showtext_opts(dpi = 192)
p8_font <- "Barlow Semi Condensed"

# CAPTION ---------------------------------------------------------------------
p8_caption <- function(source) {
  paste0("<span style='color:", p8$light, "'>**@McCadeP8**</span>",
         "<span style='color:", p8$faint, "'> &nbsp;|&nbsp; </span>Data: ", source)
}

# Colored inline text for markdown titles: hl("Keller", "#6FB1FC")
hl <- function(text, color) paste0("<span style='color:", color, "'>", text, "</span>")

# GGPLOT THEME -----------------------------------------------------------------
theme_McCadeP8 <- function(base_size = 15, grid = "y", McCadeP8_font = TRUE, ...) {
  family <- if (McCadeP8_font) p8_font else "sans"
  grid_x <- if (grepl("x", grid)) element_line(color = p8$grid, linewidth = 0.35) else element_blank()
  grid_y <- if (grepl("y", grid)) element_line(color = p8$grid, linewidth = 0.35) else element_blank()

  theme_minimal(base_size = base_size, base_family = family) +
    theme(
      plot.background   = element_rect(fill = p8$panel, color = NA),
      panel.background  = element_rect(fill = NA, color = NA),
      panel.border      = element_blank(),
      panel.grid.major.x = grid_x,
      panel.grid.major.y = grid_y,
      panel.grid.minor  = element_blank(),

      text          = element_text(color = p8$text, family = family),
      plot.title    = element_markdown(size = rel(1.75), face = "bold", hjust = 0,
                                       lineheight = 1.05, margin = margin(b = 6)),
      plot.subtitle = element_textbox_simple(size = rel(1.02), color = p8$muted, halign = 0,
                                             lineheight = 1.2, margin = margin(b = 16)),
      plot.caption  = element_markdown(size = rel(0.78), color = p8$muted, hjust = 1,
                                       margin = margin(t = 14)),
      plot.title.position   = "plot",
      plot.caption.position = "plot",
      plot.margin   = margin(22, 26, 16, 22),

      axis.text     = element_text(color = p8$muted, size = rel(0.85)),
      axis.title    = element_text(color = p8$muted, size = rel(0.85)),
      axis.title.x  = element_text(margin = margin(t = 10)),
      axis.title.y  = element_text(margin = margin(r = 10)),
      axis.ticks    = element_blank(),

      legend.position   = "top",
      legend.justification = "left",
      legend.background = element_blank(),
      legend.key        = element_blank(),
      legend.text       = element_text(color = p8$muted, size = rel(0.85)),
      legend.title      = element_text(color = p8$text, size = rel(0.85), face = "bold"),

      strip.background = element_rect(fill = p8$card, color = NA),
      strip.text       = element_text(color = p8$lighter, face = "bold", size = rel(0.95),
                                      hjust = 0, margin = margin(6, 8, 6, 8)),
      panel.spacing    = unit(1.2, "lines"),
      ...
    )
}

# Same look with axes and gridlines removed (courts, Venn diagrams).
theme_McCadeP8_void <- function(base_size = 15, ...) {
  theme_McCadeP8(base_size = base_size, grid = "") +
    theme(axis.text = element_blank(), axis.title = element_blank(),
          axis.title.x = element_blank(), axis.title.y = element_blank(),
          legend.position = "none", ...)
}

# Continuous scales: sky blue to navy, as before.
scale_fill_McCadeP8_c  <- function(...) scale_fill_gradient(..., low = p8$dark, high = p8$light)
scale_color_McCadeP8_c <- function(...) scale_color_gradient(..., low = p8$dark, high = p8$light)
scale_fill_McCadeP8_d  <- function(...) scale_fill_manual(..., values = McCadeP8_palette)
scale_color_McCadeP8_d <- function(...) scale_color_manual(..., values = McCadeP8_palette)
scale_colour_McCadeP8_d <- scale_color_McCadeP8_d
scale_colour_McCadeP8_c <- scale_color_McCadeP8_c

# GT TABLE THEME -----------------------------------------------------------------
gt_theme_McCadeP8 <- function(data) {
  data |>
    opt_table_font(font = list(google_font("Barlow Semi Condensed"), "sans-serif")) |>
    tab_options(
      table.background.color = p8$panel,
      table.font.color = p8$text,
      table.font.size = px(16),
      table.width = pct(100),
      table.border.top.style = "hidden",
      table.border.bottom.style = "hidden",
      heading.align = "left",
      heading.title.font.size = px(26),
      heading.title.font.weight = "bold",
      heading.subtitle.font.size = px(16),
      heading.padding = px(6),
      heading.border.bottom.style = "hidden",
      column_labels.background.color = p8$bg,
      column_labels.font.weight = "bold",
      column_labels.font.size = px(13),
      column_labels.text_transform = "uppercase",
      column_labels.padding = px(9),
      column_labels.border.top.style = "hidden",
      column_labels.border.bottom.color = p8$border,
      column_labels.border.bottom.width = px(2),
      column_labels.vlines.style = "hidden",
      table_body.hlines.color = p8$grid,
      table_body.hlines.width = px(1),
      table_body.border.top.style = "hidden",
      table_body.border.bottom.color = p8$border,
      table_body.border.bottom.width = px(2),
      table_body.vlines.style = "hidden",
      data_row.padding = px(8),
      source_notes.font.size = px(13),
      source_notes.border.bottom.style = "hidden",
      source_notes.padding = px(10),
      row.striping.include_table_body = FALSE
    ) |>
    tab_style(style = cell_text(color = p8$text, font = google_font("Barlow Semi Condensed")),
              locations = cells_title("title")) |>
    tab_style(style = cell_text(color = p8$muted), locations = cells_title("subtitle")) |>
    tab_style(style = cell_text(color = p8$muted), locations = cells_column_labels()) |>
    tab_style(style = cell_text(color = p8$lighter, weight = "bold"), locations = cells_column_spanners()) |>
    tab_style(style = cell_text(color = p8$muted), locations = cells_source_notes())
}

p8_source_note <- function(source) {
  html(paste0("<span style='color:", p8$light, ";font-weight:700'>@McCadeP8</span>",
              "&nbsp;&nbsp;|&nbsp;&nbsp;Data: ", source))
}
