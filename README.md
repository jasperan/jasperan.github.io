# [jasperan.github.io](https://jasperan.github.io/)

Nacho Martinez's portfolio. Every project, talk, article and course on the page is stored as a row of 256 numbers, and the page can be asked about them: it embeds your question in the browser and sorts itself by cosine similarity.

![The page after being asked about agents that forget](assets/screenshots/hero.webp)

![Oracle Vector Agent](assets/screenshots/recent.webp)

![After Hours](assets/screenshots/after-hours.webp)

![Projects](assets/screenshots/projects.webp)

![Courses](assets/screenshots/courses.webp)

![Talks](assets/screenshots/talks.webp)

## Run it

```bash
git clone https://github.com/jasperan/jasperan.github.io.git
cd jasperan.github.io
python3 -m http.server 8000
# Open http://localhost:8000
```

It is plain HTML, CSS and JavaScript in one file. Pushes to `main` are served by GitHub Pages.

## Add a project, talk or article

1. Copy a neighbouring row in `index.html`. Give it its own `data-m` id, and set `data-kind`, `data-title` and `data-meta`. `data-about` adds words for the search that the page does not show.
2. Update the counts in the copy. The tests name any you miss.
3. Rebuild the vectors and run the tests:

```bash
uv run tools/build_memory.py
python3 -m unittest discover -s tests
```

## Structure

| Path | Purpose |
|------|---------|
| `index.html` | The live page, with its vectors inside |
| `tools/build_memory.py` | Reads `index.html`, embeds each item with [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) and writes the vectors back |
| `assets/memory/` | The word table the browser uses to embed a question, loaded when you first type one |
| `assets/img/`, `assets/fonts/` | Pictures, the After Hours loop and the two typefaces (SIL Open Font License) |
| `v1/`, `old/`, `index-v2.html`, `index-original.html` | Earlier versions, kept as an archive |

## License

MIT, see [LICENSE](LICENSE). Third-party files, such as the fonts and the theme and plugins under `old/`, keep their own licenses.
