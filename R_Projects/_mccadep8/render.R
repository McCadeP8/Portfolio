# Render one or more notebooks into ../docs (the GitHub Pages folder).
#   Rscript _mccadep8/render.R Voronoi_Example.Rmd Octopus.Rmd
# Run from R_Projects. Uses the pandoc bundled with RStudio/Positron if none is on PATH.
if (!rmarkdown::pandoc_available()) {
  for (p in c("C:/Program Files/Positron/resources/app/quarto/bin/tools",
              "C:/Program Files/RStudio/resources/app/bin/quarto/bin/tools")) {
    if (file.exists(file.path(p, "pandoc.exe"))) { Sys.setenv(RSTUDIO_PANDOC = p); break }
  }
}
files <- commandArgs(trailingOnly = TRUE)
for (f in files) {
  message("Rendering ", f)
  rmarkdown::render(f, output_dir = "../docs", envir = new.env(), quiet = TRUE)
}
