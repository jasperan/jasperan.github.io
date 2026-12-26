# jasperan.github.io

Personal portfolio site: one static `index.html` (own CSS and JS, no framework), GitHub Pages, no build step to serve it.
Tests: `python3 -m unittest discover -s tests`.
After adding or rewording any `[data-m]` item: `uv run tools/build_memory.py` (rewrites the vector block in `index.html` and `assets/memory/`).
Only `index.html` is live; `v1/`, `old/`, `index-v2.html` and `index-original.html` are archives, leave them untouched.
