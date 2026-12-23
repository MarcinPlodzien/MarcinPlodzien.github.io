# marcinplodzien.github.io

Personal website of Marcin Płodzień, served by GitHub Pages from the `docs/` folder.

## Edit

| What | Where |
|---|---|
| Bio, tagline, links, news, selected papers, hobbies | `site_content.py` |
| Colours, fonts, layout (light and dark theme) | `assets/style.css`, the variables at the top |
| Publications | the LaTeX list used for the CV: `../WWW_UJ_ZOA_materials/CV_and_other_materials_english/09_Marcin_Plodzien_List_of_Publications.tex` |
| Research topics, teaching, code list | shared with the QuSML group site: `../WWW_UJ_ZOA_materials/www_QuSML/content.py` |
| CV PDF | copied from the group site (`www_QuSML/documents/CV/`) |
| Photo | `assets/img/profile.jpg` |
| Academic lineage: people, degrees, relations, sources | `genealogy/genealogy.json`; then `python3 genealogy/render.py` (needs Graphviz) |
| Co-authors in the lineage figure | counted from the LaTeX list and arXiv (`python3 genealogy/coauthors.py --refresh`); who is drawn: `MIN_JOINT`, `SKIP`, `ONLY_TREE` at the top of `genealogy/render.py` |
| An abstract or BibTeX entry | `data/pubmeta.json` (keyed by the label in the LaTeX list, e.g. `A43`) |

Selected papers on the home page are given by their labels in the LaTeX list (`SELECTED` in `site_content.py`).

## Build and preview

```bash
python3 build.py              # fetches abstracts/BibTeX only for new papers
python3 build.py --offline    # no network
python3 build.py --refresh    # re-fetch metadata for all papers
python3 -m http.server -d docs 8000   # open http://localhost:8000
```

## Publish

```bash
./deploy.sh                    # build, commit, push
./deploy.sh "Add new paper"    # with your own commit message
./deploy.sh --offline          # build without fetching abstracts/BibTeX
```

GitHub Pages is set to serve the `main` branch, folder `/docs`. The site appears at
https://marcinplodzien.github.io/ about a minute after the push.
