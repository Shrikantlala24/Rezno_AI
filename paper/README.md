# Paper: "The Agent That Forgot What It Found"

IEEE conference format (IEEEtran). Files:

- `rezno_ieee.tex`, `refs.bib`: the paper source. Compile with `tectonic rezno_ieee.tex`
  (or `pdflatex` + `bibtex` + `pdflatex` x2, or upload the folder to Overleaf).
- `rezno_ieee.pdf`: compiled output.
- `make_figures.py`: draws every figure in `figures/` from `data/*.json` (per-run results copied from `evals_aarri/runs`).
- `data/`: per-run `summary.json` files with the pytest output trimmed.

Placeholders to fill before submission: author affiliation and e-mail in the title block.
