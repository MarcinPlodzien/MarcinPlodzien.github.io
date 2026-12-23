#!/usr/bin/env python3
"""Build the personal website into docs/ (served by GitHub Pages).

Usage:  python3 build.py            build, fetching metadata only for new papers
        python3 build.py --offline  build without any network access
        python3 build.py --refresh  re-fetch abstracts and BibTeX for all papers

Text lives in site_content.py, the look in assets/style.css. Publications are read from the
LaTeX list used for the CV; abstracts and BibTeX are fetched once (doi.org, Crossref, arXiv)
and cached in data/pubmeta.json, which you can also edit by hand.
"""
import csv
import html
import importlib.util
import json
import re
import shutil
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import site_content as C

HERE = Path(__file__).resolve().parent
OUT = HERE / "docs"
META = HERE / "data" / "pubmeta.json"
UA = {"User-Agent": "personal-website-builder/1.0"}

# reuse the group site's LaTeX helpers (tex2html, body, hide, HIDE_PUBS, CV paths)
_spec = importlib.util.spec_from_file_location("qusml_build", C.GROUP_DIR / "build.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


# ---------------------------------------------------------------- publications
ABBR = [  # (text in the venue, badge)
    ("Phys. Rev. Lett.", "PRL"), ("Phys. Rev. X", "PRX"), ("Phys. Rev. Res.", "PRR"),
    ("Phys. Rev. A", "PRA"), ("Phys. Rev. B", "PRB"), ("SciPost", "SciPost"),
    ("Scientific Reports", "Sci. Rep."), ("Reports on Progress", "Rep. Prog. Phys."),
    ("Quantum Science and Technology", "QST"), ("New Journal of Physics", "NJP"),
    ("Machine Learning: Science", "MLST"), ("Eur. Phys. J. Spec", "EPJ ST"), ("EPL", "EPL"),
    ("Communications Physics", "Commun. Phys."), ("Acta Physica Polonica", "APPA"),
]
NOT_UNDER_REVIEW = G.NOT_UNDER_REVIEW


def plain(s):
    return re.sub(r"<[^>]+>", "", html.unescape(s)).strip()


def short_authors(a, n=8):
    """Long author lists: first three, me, last."""
    names = [x.strip() for x in a.split(",")]
    if len(names) <= n:
        return a
    me = next((i for i, x in enumerate(names) if "<b>" in x), None)
    keep = names[:3] + ["…"] + ([names[me], "…"] if me is not None and 3 <= me < len(names) - 1 else []) + names[-1:]
    return ", ".join(keep) + f" ({len(names)} authors)"


def parse_publications():
    """Structured entries from the LaTeX list, newest first within each section."""
    b = G.hide(G.body(G.PUB_TEX.read_text(encoding="utf-8")))
    pubs = []
    for sec, block in re.findall(r"\\section\*\{([^}]*)\}(.*?)(?=\\section\*|$)", b, flags=re.S):
        for label, raw in re.findall(r"\\item\[\{\[([^\]]+)\]\}\]\s*(.*?)(?=\\item\[|\\end\{itemize\})", block, flags=re.S):
            if label in G.HIDE_PUBS:
                continue
            lines = [l.strip() for l in re.split(r"\\\\\s*\n", raw.strip()) if l.strip()]
            url = (re.search(r"\\href\{([^}]*)\}", lines[0]) or [None, ""])[1]
            title = plain(G.tex2html(re.sub(r"^\\href\{[^}]*\}", "", lines[0]))).strip("{} ")
            title = re.sub(r"[{}]", "", title)
            authors = G.tex2html(lines[1]) if len(lines) > 1 else ""
            rest = lines[2:]
            status = next((plain(G.tex2html(l)).replace("Status:", "").strip() for l in rest if "Status:" in l), "")
            publisher = next((l for l in rest if l.startswith("\\textbf{Publisher:}")), "")
            venue_l = [l for l in rest if "Status:" not in l and not l.startswith("\\textbf{Publisher:}")]
            venue = G.tex2html(venue_l[0]).rstrip(". ") if venue_l else ""
            art = re.search(r"Article No\.:\}\s*([A-Za-z]?\d+)", raw)
            if art and art[1] not in venue:  # "16(2) (2026)" -> "16, 021002 (2026)"
                venue = re.sub(r"(</b>)\s*\(\d+\)", rf"\1, {art[1]}", venue, count=1)
            authors = short_authors(authors)
            arxiv = (re.search(r"arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5})", raw) or [None, ""])[1]
            doi = (re.search(r"(10\.\d{4,9}/[^\s}]+)", url) or [None, ""])[1]
            if not doi:
                doi = (re.search(r"DOI:\}\s*(10\.\S+)", raw) or [None, ""])[1]
            year = (re.findall(r"\b(19|20)(\d\d)\b", raw) or [("", "")])[-1]
            year = "".join(year)
            if sec.startswith("Books"):
                cat, badge = "Books", "Book"
                pub_name = re.sub(r"\\quad.*", "", publisher.replace("\\textbf{Publisher:}", "")).strip()
                venue = G.tex2html(pub_name).replace("(under contract)", "(to appear)")
            elif sec.startswith("Preprints") and "Accepted" not in status:
                cat, badge = "Preprints", "arXiv"
                venue = f"arXiv:{arxiv} ({year})"
                if status and not any(a in arxiv for a in NOT_UNDER_REVIEW) and re.search(r"Under review|Submitted", status):
                    venue += " · under review"  # the journal is not named
            else:
                cat = "Published"
                badge = next((a for k, a in ABBR if k in venue), "Journal")
            pubs.append(dict(label=label, cat=cat, badge=badge, title=title, authors=authors,
                             venue=venue, year=year, url=url, doi=doi, arxiv=arxiv))
    return pubs


# ---------------------------------------------------------------- metadata (abstracts, BibTeX)
def fetch(url, accept=None, tries=2):
    headers = dict(UA)
    if accept:
        headers["Accept"] = accept
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            if k == tries - 1:
                print(f"  ! {url}: {e}")
            time.sleep(3)
    return None


def norm(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", t)


ATOM = "{http://www.w3.org/2005/Atom}"


def arxiv_entries(query):
    xml = fetch("https://export.arxiv.org/api/query?" + query)
    time.sleep(3)  # arXiv API etiquette
    if not xml:
        return []
    out = []
    for e in ET.fromstring(xml).findall(ATOM + "entry"):
        aid = re.sub(r"v\d+$", "", e.findtext(ATOM + "id", "").rsplit("/abs/", 1)[-1])
        out.append(dict(id=aid, title=" ".join(e.findtext(ATOM + "title", "").split()),
                        abstract=" ".join(e.findtext(ATOM + "summary", "").split())))
    return out


def arxiv_bibtex(p, aid):
    authors = " and ".join(plain(a) for a in re.split(r",\s*", plain(p["authors"])))
    key = norm(plain(p["authors"]).split(",")[0].split()[-1]) + p["year"] + norm(p["title"].split()[0])
    return (f"@misc{{{key},\n  title = {{{p['title']}}},\n  author = {{{authors}}},\n  year = {{{p['year']}}},\n"
            f"  eprint = {{{aid}}},\n  archivePrefix = {{arXiv}},\n  url = {{https://arxiv.org/abs/{aid}}}\n}}")


def update_meta(pubs, refresh=False):
    meta = json.loads(META.read_text()) if META.exists() else {}
    for p in pubs:
        key = p["label"]
        m = {} if refresh else meta.get(key, {})
        if m.get("done") and m.get("title") == p["title"]:
            continue
        print("metadata:", key, p["title"][:60])
        m = {"title": p["title"]}
        if p["doi"]:
            bib = fetch("https://doi.org/" + urllib.parse.quote(p["doi"], safe="/"), "application/x-bibtex")
            if bib and bib.lstrip().startswith("@"):
                m["bibtex"] = bib.strip()
            cr = fetch("https://api.crossref.org/works/" + urllib.parse.quote(p["doi"], safe="/"))
            if cr:
                try:
                    msg = json.loads(cr)["message"]
                    if msg.get("article-number"):
                        m["article"] = msg["article-number"]
                    ab = msg.get("abstract", "")
                    ab = re.sub(r"<jats:title>.*?</jats:title>", "", ab)
                    m["abstract"] = " ".join(plain(ab).split())
                except (ValueError, KeyError):
                    pass
        aid = p["arxiv"]
        if not aid:  # look for the arXiv version by exact title
            q = urllib.parse.quote(f'ti:"{re.sub(r"[^A-Za-z0-9 -]", " ", p["title"])}"')
            hits = [e for e in arxiv_entries(f"search_query={q}&max_results=5") if norm(e["title"]) == norm(p["title"])]
            if hits:
                aid = hits[0]["id"]
                m["arxiv"] = aid
                if not m.get("abstract"):
                    m["abstract"] = hits[0]["abstract"]
        elif not m.get("abstract"):
            hits = arxiv_entries(f"id_list={aid}")
            if hits:
                m["abstract"] = hits[0]["abstract"]
        if aid and "bibtex" not in m:
            m["bibtex"] = arxiv_bibtex(p, aid)
        m["done"] = True
        meta[key] = m
        META.parent.mkdir(exist_ok=True)
        META.write_text(json.dumps(meta, indent=1, ensure_ascii=False))  # save as we go
    return meta


def fill_article_numbers(pubs, meta):
    """Venue lines with only an issue number, "16(2) (2026)", get the article number from the BibTeX."""
    for p in pubs:
        m = meta.get(p["label"], {})
        pg = re.search(r"pages\s*=\s*\{([A-Za-z]?\d+)", m.get("bibtex", ""))
        num = m.get("article") or (pg[1] if pg else None)
        if num and re.search(r"</b>\s*\(\d+\)", p["venue"]):
            p["venue"] = re.sub(r"(</b>)\s*\(\d+\)", rf"\1, {num}", p["venue"], count=1)


def tidy_bibtex(b):
    """doi.org returns BibTeX on one line; put one field per line."""
    if "\n" in b.strip():
        return b
    b = re.sub(r",\s*(\w+)\s*=\s*", r",\n  \1 = ", b, count=0)
    return re.sub(r"\}\s*$", "\n}", b)


# ---------------------------------------------------------------- HTML pieces
ICONS = {  # 24x24 single-path icons, drawn with currentColor
    "scholar": '<path d="M12 3 1 9l11 6 9-4.9V17h2V9L12 3zm-6.8 9.6V16c0 1.9 3 4 6.8 4s6.8-2.1 6.8-4v-3.4L12 16.3l-6.8-3.7z"/>',
    "arxiv": '<path d="M6 2h9l5 5v15H6zm8 1.5V8h4.5zM8.5 11v1.6h9V11zm0 3.4V16h9v-1.6zm0 3.4v1.6h6v-1.6z"/>',
    "orcid": '<path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM8.3 7.2a.9.9 0 1 1 0 1.8.9.9 0 0 1 0-1.8zM7.6 10h1.4v7H7.6zm3.2 0h3c2.6 0 3.9 1.8 3.9 3.5 0 1.9-1.4 3.5-3.9 3.5h-3zm1.4 1.3v4.4h1.5c1.8 0 2.5-1.2 2.5-2.2 0-1.1-.7-2.2-2.5-2.2z"/>',
    "github": '<path d="M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.6 2.4 1.1 3 .9.1-.7.4-1.1.6-1.4-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.8 1a9.6 9.6 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2z"/>',
    "linkedin": '<path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 9.5h4V21H3zm7 0h3.8v1.6h.1c.5-1 1.8-2 3.8-2 4 0 4.8 2.6 4.8 6V21h-4v-5.2c0-1.2 0-2.9-1.8-2.9s-2 1.4-2 2.8V21h-4z"/>',
    "mail": '<path d="M3 5h18a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zm1 2.3V17h16V7.3l-8 5.4zM5.2 7 12 11.6 18.8 7z"/>',
    "sun": '<path d="M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM11 1h2v3h-2zm0 19h2v3h-2zM1 11h3v2H1zm19 0h3v2h-3zM4.2 2.8l2.1 2.1-1.4 1.4-2.1-2.1zm14.9 14.9 2.1 2.1-1.4 1.4-2.1-2.1zM2.8 19.8l2.1-2.1 1.4 1.4-2.1 2.1zM17.7 4.9l2.1-2.1 1.4 1.4-2.1 2.1z"/>',
    "moon": '<path d="M20 15.3A8.5 8.5 0 0 1 8.7 4 8.5 8.5 0 1 0 20 15.3z"/>',
}


def icon(name, cls="ico"):
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">{ICONS[name]}</svg>'


ART = {  # small line drawings for the research overview, coloured by CSS variables
    "chain": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <line x1="20" y1="60" x2="200" y2="60" class="a-line"/>
  """ + "".join(f'<circle cx="{20 + 36 * i}" cy="60" r="7" class="a-node"/>'
                f'<line x1="{20 + 36 * i}" y1="{60 + 22 * (1 if i % 2 else -1) * (0.4 if i in (2, 3) else 1)}" x2="{20 + 36 * i}" y2="60" class="a-spin"/>'
                f'<circle cx="{20 + 36 * i}" cy="{60 + 22 * (1 if i % 2 else -1) * (0.4 if i in (2, 3) else 1)}" r="3" class="a-tip"/>'
                for i in range(6)) + """
  <path d="M56 92 q18 16 36 0 q18 16 36 0" class="a-wave"/>
</svg>""",
    "lattice": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <path d="M20 50 q15 40 30 0 q15 40 30 0 q15 40 30 0 q15 40 30 0 q15 40 30 0 q15 40 30 0" class="a-line"/>
  <circle cx="35" cy="62" r="7" class="a-tipnode"/><circle cx="65" cy="62" r="7" class="a-tipnode"/><circle cx="95" cy="62" r="7" class="a-tipnode"/><circle cx="125" cy="62" r="7" class="a-node"/><circle cx="155" cy="62" r="7" class="a-tipnode"/><circle cx="185" cy="62" r="7" class="a-tipnode"/>
  <path d="M95 40 q15 -14 30 0" class="a-wave"/>
  <path d="M30 100 H190" class="a-faint"/><path d="M30 106 H190" class="a-faint"/>
</svg>""",
    "open": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <circle cx="70" cy="60" r="24" class="a-line"/>
  <line x1="70" y1="60" x2="82" y2="44" class="a-spin"/><circle cx="82" cy="44" r="3.5" class="a-tip"/>
  <path d="M98 50 q8 -8 16 0 t16 0" class="a-wave"/><path d="M98 70 q8 8 16 0 t16 0" class="a-wave"/>
  <circle cx="150" cy="30" r="3" class="a-tipnode"/><circle cx="166" cy="38" r="3" class="a-tipnode"/><circle cx="182" cy="30" r="3" class="a-tipnode"/><circle cx="198" cy="38" r="3" class="a-tipnode"/><circle cx="150" cy="50" r="3" class="a-tipnode"/><circle cx="166" cy="58" r="3" class="a-tipnode"/><circle cx="182" cy="50" r="3" class="a-tipnode"/><circle cx="198" cy="58" r="3" class="a-tipnode"/><circle cx="150" cy="70" r="3" class="a-tipnode"/><circle cx="166" cy="78" r="3" class="a-tipnode"/><circle cx="182" cy="70" r="3" class="a-tipnode"/><circle cx="198" cy="78" r="3" class="a-tipnode"/>
</svg>""",
    "metro": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <line x1="20" y1="100" x2="200" y2="100" class="a-faint"/>
  <path d="M20 100 L20 99.9 L22 99.8 L24 99.8 L26 99.7 L28 99.6 L30 99.5 L32 99.4 L34 99.3 L36 99.1 L38 98.9 L40 98.7 L42 98.4 L44 98.0 L46 97.7 L48 97.2 L50 96.7 L52 96.1 L54 95.4 L56 94.7 L58 93.8 L60 92.9 L62 91.9 L64 90.8 L66 89.5 L68 88.2 L70 86.8 L72 85.3 L74 83.7 L76 82.0 L78 80.3 L80 78.6 L82 76.8 L84 75.0 L86 73.2 L88 71.4 L90 69.7 L92 68.0 L94 66.5 L96 65.1 L98 63.8 L100 62.7 L102 61.7 L104 61.0 L106 60.4 L108 60.1 L110 60.0 L112 60.1 L114 60.4 L116 61.0 L118 61.7 L120 62.7 L122 63.8 L124 65.1 L126 66.5 L128 68.0 L130 69.7 L132 71.4 L134 73.2 L136 75.0 L138 76.8 L140 78.6 L142 80.3 L144 82.0 L146 83.7 L148 85.3 L150 86.8 L152 88.2 L154 89.5 L156 90.8 L158 91.9 L160 92.9 L162 93.8 L164 94.7 L166 95.4 L168 96.1 L170 96.7 L172 97.2 L174 97.7 L176 98.0 L178 98.4 L180 98.7 L182 98.9 L184 99.1 L186 99.3 L188 99.4 L190 99.5 L192 99.6 L194 99.7 L196 99.8 L198 99.8 L200 99.9" class="a-faint" style="opacity:.6"/>
  <path d="M20 100 L20 100.0 L22 100.0 L24 100.0 L26 100.0 L28 100.0 L30 100.0 L32 100.0 L34 100.0 L36 100.0 L38 100.0 L40 100.0 L42 100.0 L44 100.0 L46 100.0 L48 100.0 L50 100.0 L52 100.0 L54 100.0 L56 100.0 L58 100.0 L60 100.0 L62 100.0 L64 100.0 L66 100.0 L68 100.0 L70 100.0 L72 100.0 L74 100.0 L76 100.0 L78 99.9 L80 99.8 L82 99.7 L84 99.3 L86 98.5 L88 97.2 L90 95.0 L92 91.6 L94 86.5 L96 79.5 L98 70.6 L100 60.0 L102 48.7 L104 37.7 L106 28.4 L108 22.2 L110 20.0 L112 22.2 L114 28.4 L116 37.7 L118 48.7 L120 60.0 L122 70.6 L124 79.5 L126 86.5 L128 91.6 L130 95.0 L132 97.2 L134 98.5 L136 99.3 L138 99.7 L140 99.8 L142 99.9 L144 100.0 L146 100.0 L148 100.0 L150 100.0 L152 100.0 L154 100.0 L156 100.0 L158 100.0 L160 100.0 L162 100.0 L164 100.0 L166 100.0 L168 100.0 L170 100.0 L172 100.0 L174 100.0 L176 100.0 L178 100.0 L180 100.0 L182 100.0 L184 100.0 L186 100.0 L188 100.0 L190 100.0 L192 100.0 L194 100.0 L196 100.0 L198 100.0 L200 100.0" class="a-line"/>
  <line x1="110" y1="14" x2="110" y2="100" class="a-wave"/>
</svg>""",
    "sound": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <line x1="20" y1="60" x2="200" y2="60" class="a-faint"/>
  <path d="M20 60 L20 60.0 L21 59.7 L22 59.5 L23 59.1 L24 58.8 L25 58.4 L26 58.0 L27 57.7 L28 57.4 L29 57.1 L30 56.9 L31 56.7 L32 56.7 L33 56.8 L34 57.0 L35 57.3 L36 57.8 L37 58.5 L38 59.2 L39 60.1 L40 61.2 L41 62.3 L42 63.4 L43 64.6 L44 65.8 L45 66.9 L46 67.8 L47 68.7 L48 69.3 L49 69.7 L50 69.8 L51 69.6 L52 69.0 L53 68.2 L54 67.0 L55 65.4 L56 63.6 L57 61.6 L58 59.3 L59 56.9 L60 54.5 L61 52.0 L62 49.7 L63 47.6 L64 45.7 L65 44.2 L66 43.0 L67 42.4 L68 42.2 L69 42.6 L70 43.5 L71 44.9 L72 46.8 L73 49.2 L74 51.9 L75 54.9 L76 58.2 L77 61.5 L78 64.8 L79 68.0 L80 71.0 L81 73.7 L82 76.0 L83 77.8 L84 79.1 L85 79.8 L86 79.9 L87 79.4 L88 78.4 L89 76.9 L90 74.9 L91 72.6 L92 69.9 L93 67.1 L94 64.1 L95 61.2 L96 58.3 L97 55.6 L98 53.2 L99 51.1 L100 49.3 L101 48.0 L102 47.1 L103 46.6 L104 46.5 L105 46.9 L106 47.6 L107 48.6 L108 49.8 L109 51.3 L110 52.9 L111 54.6 L112 56.3 L113 58.0 L114 59.6 L115 61.1 L116 62.5 L117 63.7 L118 64.7 L119 65.5 L120 66.1 L121 66.5 L122 66.7 L123 66.7 L124 66.6 L125 66.3 L126 65.8 L127 65.3 L128 64.6 L129 63.8 L130 63.0 L131 62.0 L132 61.1 L133 60.1 L134 59.1 L135 58.1 L136 57.2 L137 56.3 L138 55.5 L139 54.8 L140 54.2 L141 53.8 L142 53.5 L143 53.4 L144 53.5 L145 53.8 L146 54.2 L147 54.9 L148 55.7 L149 56.6 L150 57.7 L151 58.8 L152 60.1 L153 61.3 L154 62.5 L155 63.7 L156 64.8 L157 65.8 L158 66.6 L159 67.2 L160 67.6 L161 67.7 L162 67.7 L163 67.4 L164 66.9 L165 66.3 L166 65.4 L167 64.4 L168 63.3 L169 62.1 L170 61.0 L171 59.8 L172 58.6 L173 57.6 L174 56.6 L175 55.8 L176 55.1 L177 54.7 L178 54.4 L179 54.2 L180 54.3 L181 54.5 L182 54.9 L183 55.4 L184 56.0 L185 56.6 L186 57.3 L187 58.1 L188 58.8 L189 59.6 L190 60.2 L191 60.8 L192 61.4 L193 61.8 L194 62.2 L195 62.4 L196 62.6 L197 62.6 L198 62.6 L199 62.5 L200 62.3" class="a-line"/>
</svg>""",
    "bloch": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  <circle cx="70" cy="60" r="40" class="a-line"/>
  <ellipse cx="70" cy="60" rx="40" ry="12" class="a-faint"/>
  <line x1="70" y1="60" x2="96" y2="30" class="a-spin"/><circle cx="96" cy="30" r="4" class="a-tip"/>
  <circle cx="150" cy="60" r="40" class="a-line"/>
  <ellipse cx="150" cy="60" rx="40" ry="12" class="a-faint"/>
  <line x1="150" y1="60" x2="124" y2="90" class="a-spin"/><circle cx="124" cy="90" r="4" class="a-tip"/>
  <path d="M96 30 C 115 5, 135 115, 124 90" class="a-wave"/>
</svg>""",
    "network": """<svg viewBox="0 0 220 120" class="art" aria-hidden="true">
  """ + "".join(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="a-faint"/>'
                for x1, ys1, x2, ys2 in [(40, (30, 60, 90), 110, (20, 47, 73, 100)), (110, (20, 47, 73, 100), 180, (40, 80))]
                for y1 in ys1 for y2 in ys2) + "".join(
        f'<circle cx="{x}" cy="{y}" r="7" class="{c}"/>'
        for x, ys, c in [(40, (30, 60, 90), "a-node"), (110, (20, 47, 73, 100), "a-node"), (180, (40, 80), "a-tipnode")] for y in ys) + """
</svg>""",
}


def paper_html(p, meta, open_links=True):
    m = meta.get(p["label"], {})
    aid = p["arxiv"] or m.get("arxiv", "")
    pid = "p-" + p["label"]
    links = []
    if m.get("abstract"):
        links.append(f'<button class="tag" data-toggle="{pid}-abs" aria-expanded="false">abstract</button>')
    if aid:
        links.append(f'<a class="tag" href="https://arxiv.org/abs/{aid}">arXiv</a>')
    if p["doi"]:
        links.append(f'<a class="tag" href="https://doi.org/{p["doi"]}">journal</a>')
    elif p["url"] and not aid:
        links.append(f'<a class="tag" href="{p["url"]}">link</a>')
    if m.get("bibtex"):
        links.append(f'<button class="tag" data-toggle="{pid}-bib" aria-expanded="false">bibtex</button>')
    href = p["url"] or (f"https://arxiv.org/abs/{aid}" if aid else "")
    title = f'<a href="{href}">{html.escape(p["title"])}</a>' if href else html.escape(p["title"])
    panels = ""
    if m.get("abstract"):
        panels += f'<div class="panel" id="{pid}-abs" hidden><p>{html.escape(m["abstract"])}</p></div>'
    if m.get("bibtex"):
        panels += (f'<div class="panel bib" id="{pid}-bib" hidden><button class="copy" type="button">copy</button>'
                   f'<pre>{html.escape(tidy_bibtex(m["bibtex"]))}</pre></div>')
    return (f'<li class="paper" data-search="{html.escape(norm(p["title"] + plain(p["authors"]) + p["venue"]), quote=True)}">'
            f'<span class="badge b-{norm(p["badge"])}">{p["badge"]}</span>'
            f'<div class="pbody"><div class="ptitle">{title}</div>'
            f'<div class="authors">{p["authors"]}</div><div class="venue">{p["venue"]}</div>'
            f'<div class="tags">{"".join(links)}</div>{panels}</div></li>')


def page(fn, title, body, math=False):
    nav = "".join(
        f'<a href="{f}"{" class=here aria-current=page" if f == fn else ""}>{label}</a>' for label, f in C.NAV)
    mj = ("<script>window.MathJax={tex:{inlineMath:[['$','$'],['\\\\(','\\\\)']]}};</script>\n"
          '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>') if math else ""
    full = f"{C.NAME} · {title}" if title != "about" else C.NAME
    desc = plain(C.TAGLINE)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full}</title>
<meta name="description" content="{C.NAME}: {desc}">
<meta property="og:title" content="{full}">
<meta property="og:description" content="{desc}">
<meta property="og:image" content="{C.SITE_URL}{C.PHOTO}">
<link rel="icon" href="assets/img/favicon.svg">
<link rel="stylesheet" href="assets/style.css">
<script>document.documentElement.dataset.theme = localStorage.getItem("theme") || "light";</script>
{mj}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap bar">
  <a class="brand" href="index.html">{C.NAME}</a>
  <nav>{nav}<button id="theme" type="button" aria-label="Switch light/dark theme">{icon("moon", "ico moon")}{icon("sun", "ico sun")}</button></nav>
</div></header>
<main id="main" class="wrap">
{body}
</main>
<footer class="wrap foot">
  <span>© {date.today().year} {C.NAME} · <a href="{C.GROUP_URL}">QuSML group</a> · updated {date.today():%Y-%m-%d}</span>
  <span class="icons">{"".join(f'<a href="{u}" aria-label="{n}">{icon(i)}</a>' for n, u, i in C.LINKS)}</span>
</footer>
<script src="assets/site.js"></script>
</body>
</html>
"""


def area_id(t):
    return norm(t)[:40]


# ---------------------------------------------------------------- pages
def cvlist(items):
    return "".join(f'<li><span class="yr">{y}</span><span>{x}</span></li>' for y, x in items)


def build_index(pubs, meta):
    links = "".join(f'<a class="pill" href="{u}">{icon(i)}<span>{n}</span></a>' for n, u, i in C.LINKS)
    cards = "".join(
        f'<a class="card" href="research.html#{area_id(target)}">{ART[a]}<h3>{t}</h3><p>{txt}</p></a>'
        for t, a, txt, target in C.RESEARCH_OVERVIEW)
    st, stxt, surl = C.SONIFICATION
    sono = f'<div class="card wide"><a href="{surl}" tabindex="-1">{ART["sound"]}</a><div><h3><a href="{surl}">{st}</a></h3><p>{stxt}</p></div></div>'
    news = "".join(f'<li><span class="date">{d}</span><span>{t}</span></li>' for d, t in C.NEWS)
    by = {p["label"]: p for p in pubs}
    sel = "".join(paper_html(by[k], meta) for k in C.SELECTED if k in by)
    return f"""
<section class="hero">
  <div class="intro">
    <h1>{C.NAME}</h1>
    <p class="tagline">{C.TAGLINE}</p>
    <p class="position">{C.POSITION}</p>
    <div class="bio">{C.BIO}</div>
    <div class="pills">{links}</div>
  </div>
  <figure class="portrait"><img src="{C.PHOTO}" alt="Portrait of {C.NAME}" width="360" height="414"></figure>
</section>

<section class="career">
  <div><h3>Employment</h3><ul class="cv">{cvlist(C.EMPLOYMENT)}</ul></div>
  <div><h3>Education</h3><ul class="cv">{cvlist(C.EDUCATION)}</ul></div>
</section>

<section><h2>Research</h2><div class="cards">{cards}</div>
{sono}
<p class="more"><a href="research.html">All research topics →</a></p></section>

<section><h2>News</h2><ul class="news">{news}</ul></section>

<section id="selected"><h2>Selected papers</h2><ol class="papers">{sel}</ol>
<p class="more"><a href="publications.html">All publications: arXiv, Google Scholar, ORCID →</a></p></section>

<section class="group">
  <a href="{C.GROUP_URL}"><img src="assets/img/qusml_logo.svg" alt="QuSML logo"></a>
  <p>I lead the <a href="{C.GROUP_URL}">Quantum Systems and Machine Learning group</a> at the Jagiellonian University.
  Thesis projects for Bachelor's, Master's and PhD students are described on the
  <a href="{C.GROUP_URL}join.html">group website</a>.</p>
</section>

<section><h2>Outside physics</h2>{C.HOBBIES}</section>
"""


def build_research():
    by = {t: (d, refs) for t, d, refs in C.RESEARCH}
    toc, out = [], []
    for pillar, topics in C.PILLARS:
        toc.append(f'<li><a href="#{area_id(pillar)}">{pillar}</a></li>')
        out.append(f'<h2 id="{area_id(pillar)}">{pillar}</h2>')
        for t in topics:
            d, refs = by[t]
            items = "".join(f"<li>{r}</li>" for r in refs)
            out.append(f'<article class="topic" id="{area_id(t)}"><h3>{t}</h3><p>{d.strip()}</p>'
                       f'<details><summary>Selected papers</summary><ul class="refs">{items}</ul></details></article>')
    return (f"<h1>Research</h1><ul class='toc'>{''.join(toc)}</ul>" + "".join(out)
            + f"<h2>Methods</h2>{C.METHODS}"
            + f"<h2 id='sonification'>Art and science: {C.SONIFICATION[0].lower()}</h2><p>{C.SONIFICATION[1]}</p>")


def build_publications():
    """Short page: buttons to the full, always up-to-date lists elsewhere."""
    by = {n: (u, i) for n, u, i in C.LINKS}
    cards = "".join(
        f'<a class="linkcard" href="{by[n][0]}">{icon(by[n][1], "ico big")}<span><b>{n}</b><br>{d}</span></a>'
        for n, d in C.PUBLICATION_LINKS if n in by)
    return (f"<h1>Publications</h1><p class='lead'>{C.PUBLICATIONS_TEXT}</p><div class='linkcards'>{cards}</div>"
            "<p class='more'><a href='index.html#selected'>Selected papers →</a></p>")


def build_teaching():
    def course(t, when, d, past=False):
        fl = "" if past or t not in C.FLYERS else (
            f'<a class="flyer" href="{C.FLYERS[t][1][0][1]}"><img src="assets/img/{Path(C.FLYERS[t][0]).name}" alt="Course flyer"></a>')
        return f'<article class="course">{fl}<div><h3>{t}</h3><p class="when">{when}</p><p>{d.strip()}</p></div></article>'
    cur = "".join(course(*c) for c in C.TEACHING_CURRENT)
    past = "".join(course(*c, past=True) for c in C.TEACHING_PAST)
    feat = "".join(
        f'<div class="res"><a href="{u}" tabindex="-1"><img src="assets/img/{Path(img).name}" alt=""></a>'
        f'<div><h3><a href="{u}">{t}</a></h3><p>{d}</p></div></div>'
        for img, u, t, d in C.LEARNING_FEATURED)
    return (f"<h1>Teaching</h1><h2>Current courses</h2>{cur}"
            f"<h2>Lecture notes, tutorials and course websites</h2><div class='resources'>{feat}</div>"
            f"<h2>Past courses</h2>{past}")


def build_code():
    sw = "".join(
        f'<div class="res"><a href="{C.GH}{r}" tabindex="-1">'
        + (f'<img src="{img}" alt="">' if img else f'<span class="ph">{r[0]}</span>')
        + f'</a><div><h3><a href="{C.GH}{r}">{r}</a></h3><p>{d}</p></div></div>' for r, img, d in C.SOFTWARE)
    rest = []
    shown = {r for r, _, _ in C.SOFTWARE}
    for head, repos in C.CODE:
        items = "".join(f'<li><a href="{C.GH}{r}">{r}</a> – {d}</li>' for r, d in repos if r not in shown)
        if items:
            rest.append(f"<h2>{head}</h2><ul class='repos'>{items}</ul>")
    return (f"<h1>Code</h1><p class='lead'>Everything is open source on <a href='https://github.com/MarcinPlodzien'>GitHub</a>; "
            f"most papers come with the code that reproduces their figures.</p><h2>Software</h2>"
            f"<div class='resources'>{sw}</div>" + "".join(rest))


# ---------------------------------------------------------------- genealogy
GEN = HERE / "genealogy"   # genealogy.json and the figures drawn from it by genealogy/render.py

GEN_JS = """(()=>{
const ME='plodzien',KINDS=['phd','master','postdoc','mentor'],COST={phd:1,master:1.2,postdoc:2.5,mentor:3};
const c=document.getElementById('gen-canvas'),sel=document.getElementById('gen-view'),says=document.getElementById('gen-path');
const boxes=[...document.querySelectorAll('.gen-legend input')];
let svg,init,box,drag=null,moved=0,nodes,edges;
const set=()=>svg.setAttribute('viewBox',box.join(' '));
const isCo=id=>{const n=nodes.get(id);return !!n&&(n.classList.contains('co')||n.classList.contains('via'))};
const off=k=>boxes.some(b=>b.dataset.k===k&&!b.checked&&!b.disabled);
function load(){c.replaceChildren(document.getElementById(sel.value).content.cloneNode(true));svg=c.querySelector('svg');
init=svg.getAttribute('viewBox').split(/[ ,]+/).map(Number);svg.removeAttribute('width');svg.removeAttribute('height');
nodes=new Map();svg.querySelectorAll('g.node').forEach(g=>nodes.set(g.dataset.id,g));
const r=c.getBoundingClientRect(),w=Math.min(r.width,init[2]),h=w*r.height/r.width,me=nodes.get(ME).getBBox(),
tr=(svg.querySelector('g.graph').getAttribute('transform').match(/translate\\(([-\\d.]+)[ ,]+([-\\d.]+)\\)/)||[0,0,0]).map(Number);
box=[me.x+me.width/2+tr[1]-w/2,Math.max(init[1],me.y+me.height/2+tr[2]-h*.4),w,h];set();
edges=[...svg.querySelectorAll('g.edge')].map(g=>({g,a:g.dataset.a,b:g.dataset.b,k:KINDS.find(k=>g.classList.contains(k))}));
boxes.forEach(b=>{b.disabled=b.dataset.k==='co'?![...nodes.keys()].some(isCo):!edges.some(e=>e.k===b.dataset.k)});
apply()}
function links(){const m=new Map();const add=(x,y,e)=>{if(!m.has(x))m.set(x,[]);m.get(x).push([y,e])};
edges.forEach(e=>{if(e.on){add(e.a,e.b,e);add(e.b,e.a,e)}});return m}
function apply(){edges.forEach(e=>{e.on=!off(e.k)&&!(off('co')&&(isCo(e.a)||isCo(e.b)))});
const m=links(),seen=new Set([ME]),q=[ME];while(q.length)for(const [n] of m.get(q.pop())||[])if(!seen.has(n)){seen.add(n);q.push(n)}
nodes.forEach((g,id)=>g.classList.toggle('off',!seen.has(id)));
edges.forEach(e=>{e.on=e.on&&seen.has(e.a)&&seen.has(e.b);e.g.classList.toggle('off',!e.on)});clear()}
function clear(){svg.classList.remove('tracing');svg.querySelectorAll('.hl').forEach(g=>g.classList.remove('hl'));says.textContent=''}
function trace(id){clear();if(id===ME||!nodes.has(id))return;
const m=links(),from=new Map([[id,null]]),d=new Map([[id,0]]),done=new Set();
for(;;){let x=null;d.forEach((v,k)=>{if(!done.has(k)&&(x===null||v<d.get(x)))x=k});if(x===null||x===ME)break;done.add(x);
for(const [n,e] of m.get(x)||[]){const v=d.get(x)+COST[e.k];if(!d.has(n)||v<d.get(n)){d.set(n,v);from.set(n,[x,e])}}}
if(!from.has(ME))return;const names=[];let x=ME;
while(x!==null){nodes.get(x).classList.add('hl');names.unshift(nodes.get(x).dataset.name);
const s=from.get(x);if(s){s[1].g.classList.add('hl');x=s[0]}else x=null}
svg.classList.add('tracing');says.textContent=names.join(' \\u2192 ')}
function zoom(f,x=.5,y=.5){const w=box[2]*f,h=box[3]*f;if(w<60||w>init[2]*4)return;box=[box[0]+(box[2]-w)*x,box[1]+(box[3]-h)*y,w,h];set()}
document.getElementById('gen-in').onclick=()=>zoom(.75);document.getElementById('gen-out').onclick=()=>zoom(1.33);
document.getElementById('gen-fit').onclick=()=>{box=init.slice();set()};sel.onchange=load;boxes.forEach(b=>b.onchange=apply);
c.addEventListener('wheel',e=>{e.preventDefault();const r=c.getBoundingClientRect();zoom(e.deltaY>0?1.12:.89,(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height)},{passive:false});
c.addEventListener('pointerdown',e=>{drag={x:e.clientX,y:e.clientY,b:box.slice()};moved=0;c.setPointerCapture(e.pointerId);c.classList.add('drag')});
c.addEventListener('pointermove',e=>{if(!drag)return;moved=Math.max(moved,Math.abs(e.clientX-drag.x)+Math.abs(e.clientY-drag.y));
const r=c.getBoundingClientRect();box=[drag.b[0]-(e.clientX-drag.x)*drag.b[2]/r.width,drag.b[1]-(e.clientY-drag.y)*drag.b[3]/r.height,drag.b[2],drag.b[3]];set()});
c.addEventListener('pointerup',e=>{const was=drag;drag=null;c.classList.remove('drag');if(!was||moved>4)return;
const hit=document.elementFromPoint(e.clientX,e.clientY),g=hit&&hit.closest('g.node');g?trace(g.dataset.id):clear()});
c.addEventListener('pointercancel',()=>{drag=null;c.classList.remove('drag')});
window.genealogy={trace,clear};load()})();"""


def genealogy_public():
    """genealogy.json reduced to the people some figure shows (see genealogy/render.py)."""
    spec = importlib.util.spec_from_file_location("genealogy_render", GEN / "render.py")
    sys.path.insert(0, str(GEN))
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    return render.public(json.loads((GEN / "genealogy.json").read_text(encoding="utf-8")))


def build_genealogy(g):
    who = {p["id"]: p["name"] for p in g["people"]}
    src = {s["id"]: s for s in g["sources"]}
    drawn = [r for r in g["relationships"] if r["status"] not in ("uncertain", "unknown")]

    def refs(ids):
        out = []
        for i in ids:
            s = src.get(i)
            if s and s["url"].startswith("http"):
                out.append(f'<a href="{html.escape(s["url"])}" title="{html.escape(s["title"])}">{i}</a>')
            elif s:
                out.append(f'<span title="{html.escape(s["title"])}">{i}</span>')
        return " ".join(out)

    order = {p["id"]: n for n, p in enumerate(g["people"])}
    degs = sorted(g["degrees"], key=lambda d: (order[d["person_id"]], d["year"] or "9999"))
    deg_rows = "".join(
        f'<tr><td>{who[d["person_id"]]}</td><td>{html.escape(d["degree_label"])}</td><td>{d["year"] or "–"}</td>'
        f'<td>{html.escape(d["institution"])}</td><td><i>{html.escape(d["title_original"])}</i></td>'
        f'<td>{html.escape(d["advisor"])}</td><td class="refs">{refs(d["source_ids"])}</td></tr>' for d in degs)
    rel_rows = "".join(
        f'<tr><td>{who[r["from"]]}</td><td>{who[r["to"]]}</td><td>{html.escape(r["label"])}</td>'
        f'<td class="refs">{refs(r["source_ids"])}</td></tr>'
        for r in drawn if r["kind"] in ("postdoc", "mentor", "praeses"))
    with open(GEN / "coauthors.csv", encoding="utf-8", newline="") as f:
        co_rows = "".join(
            f'<tr><td>{html.escape(c["name"])}</td><td>{c["joint_papers"]}</td>'
            f'<td>{c["first_year"] if c["first_year"] == c["last_year"] else c["first_year"] + "–" + c["last_year"]}</td></tr>'
            for c in csv.DictReader(f))

    def svg(stem):
        t = (GEN / f"{stem}.svg").read_text(encoding="utf-8")
        return t[t.index("<svg"):]

    files = ["genealogy.json", "people.csv", "degrees.csv", "relationships.csv", "sources.csv",
             "coauthors.csv", "genealogy_phd.svg", "genealogy_phd.png", "genealogy_full.svg", "genealogy_full.png",
             "genealogy_coauthors.svg", "genealogy_coauthors.png"]
    data = " · ".join(f'<a href="genealogy/{f}">{f}</a>' for f in files)
    return f"""<h1>Academic lineage</h1>
<blockquote class="gen-quote"><p>“If I have seen further it is by standing on the shoulders of Giants.”</p>
<footer>Isaac Newton, letter to Robert Hooke, 1675</footer></blockquote>
<p class="lead">Scientific discoveries grow out of the work of many generations of researchers, each trained by the one before.
This page acknowledges the teachers and mentors behind my own research, traced back through doctoral supervision and postdoctoral mentoring.</p>
<div class="gen-panel"><div class="gen-tools">
<select id="gen-view" aria-label="View"><option value="gen-phd">PhD supervision only</option><option value="gen-full">PhD, MSc and postdoctoral mentoring</option><option value="gen-co">All of these, with my students and co-authors</option></select>
<button type="button" id="gen-in" aria-label="Zoom in">+</button><button type="button" id="gen-out" aria-label="Zoom out">−</button>
<button type="button" id="gen-fit">Fit</button><span class="gen-hint">scroll to zoom, drag to move</span></div>
<div class="gen-legend">
<label><input type="checkbox" data-k="phd" checked><svg width="44" height="10"><line x1="0" y1="5" x2="36" y2="5" stroke="#0072B2" stroke-width="2"/><path d="M36 1 L44 5 L36 9 Z" fill="#0072B2"/></svg>PhD supervision</label>
<label><input type="checkbox" data-k="master" checked><svg width="44" height="10"><line x1="0" y1="5" x2="36" y2="5" stroke="#8E5EA2" stroke-width="2" stroke-dasharray="2 3"/><path d="M36 1 L44 5 L36 9 Z" fill="#8E5EA2"/></svg>MSc supervision</label>
<label><input type="checkbox" data-k="postdoc" checked><svg width="44" height="10"><line x1="0" y1="5" x2="36" y2="5" stroke="#008F6B" stroke-width="2" stroke-dasharray="7 4"/><path d="M36 1 L44 5 L36 9 Z" fill="#008F6B"/></svg>postdoctoral mentoring</label>
<label><input type="checkbox" data-k="mentor" checked><svg width="44" height="10"><line x1="0" y1="5" x2="36" y2="5" stroke="#6B7280" stroke-width="1"/><path d="M36 1.5 L43 5 L36 8.5 Z" fill="#fff" stroke="#6B7280"/></svg>teacher, tutor or historical <i>praeses</i></label>
<label><input type="checkbox" data-k="co" checked><b class="gen-co">co-author</b>number of joint papers in brackets after the name</label>
<span><b class="gen-nobel">★ Nobel Prize</b>laureate</span>
<span class="gen-note">Arrows point from mentor to student. Line labels give years. Untick a line type to hide it, with everyone it alone connects to me. Click a person to trace the line to me.</span></div>
<div class="gen-path" id="gen-path" aria-live="polite"></div>
<div class="gen-canvas" id="gen-canvas" tabindex="0"></div></div>
<template id="gen-phd">{svg("genealogy_phd")}</template><template id="gen-full">{svg("genealogy_full")}</template><template id="gen-co">{svg("genealogy_coauthors")}</template>
<script>{GEN_JS}</script>
<h2>Sources</h2>
<p>Compiled in December 2026 from CVs, university records, biographies and the Mathematics Genealogy Project. Unconfirmed relations are not drawn.
The third view adds the students I supervised and those of my co-authors (at least two joint papers, counted from my publication list and arXiv) whose own supervisors belong to this tree.</p>
<details><summary>Degrees and theses</summary><div class="gen-table"><table>
<thead><tr><th>Person</th><th>Degree</th><th>Year</th><th>Institution</th><th>Thesis</th><th>Advisor</th><th>Sources</th></tr></thead>
<tbody>{deg_rows}</tbody></table></div></details>
<details><summary>Postdoctoral mentoring and other teachers</summary><div class="gen-table"><table>
<thead><tr><th>Mentor</th><th>Student</th><th>Relation</th><th>Sources</th></tr></thead>
<tbody>{rel_rows}</tbody></table></div></details>
<details><summary>Co-authors</summary><div class="gen-table"><table>
<thead><tr><th>Co-author</th><th>Joint papers</th><th>Years</th></tr></thead>
<tbody>{co_rows}</tbody></table></div></details>
<p class="gen-data">Data and figures: {data}</p>"""


def main():
    offline, refresh = "--offline" in sys.argv, "--refresh" in sys.argv
    pubs = parse_publications()
    meta = json.loads(META.read_text()) if META.exists() else {}
    if not offline:
        meta = update_meta(pubs, refresh)
    fill_article_numbers(pubs, meta)
    gen = genealogy_public()
    pages = {
        "index.html": ("about", build_index(pubs, meta), True),
        "research.html": ("research", build_research(), False),
        "publications.html": ("publications", build_publications(), False),
        "teaching.html": ("teaching", build_teaching(), False),
        "code.html": ("code", build_code(), False),
        "genealogy.html": ("academic lineage", build_genealogy(gen), False),
    }
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(HERE / "assets", OUT / "assets")
    shutil.copytree(GEN, OUT / "genealogy", ignore=shutil.ignore_patterns("*.py", "__pycache__", "arxiv_papers.json"))
    (OUT / "genealogy" / "genealogy.json").write_text(json.dumps(gen, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cv = C.GROUP_DIR / G.CV_PDF
    if cv.exists():
        (OUT / C.CV_PDF).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cv, OUT / C.CV_PDF)
    for d in C.FLYERS.values():  # course flyer PDFs
        for _, pdf in d[1]:
            (OUT / pdf).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(C.GROUP_DIR / pdf, OUT / pdf)
    (OUT / ".nojekyll").write_text("")
    for fn, (title, body, math) in pages.items():
        (OUT / fn).write_text(page(fn, title, body, math), encoding="utf-8")
    n_abs = sum(1 for p in pubs if meta.get(p["label"], {}).get("abstract"))
    n_bib = sum(1 for p in pubs if meta.get(p["label"], {}).get("bibtex"))
    print(f"built {len(pages)} pages into docs/; {len(pubs)} publications, {n_abs} with abstract, {n_bib} with BibTeX")


if __name__ == "__main__":
    main()
