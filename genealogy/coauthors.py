#!/usr/bin/env python3
"""Co-authors of Marcin Płodzień: the LaTeX publication list used for the CV plus his arXiv listing.

coauthors() returns one record per person: id, name, papers (CV labels or arXiv ids), n, first
and last year. Spelling variants of one person ("M. Lewenstein", "Maciej Lewenstein") are merged.
An arXiv entry counts only when the CV list does not have the paper already (same arXiv id, or
nearly the same title, or the same authors and a similar title).

Usage:  python3 genealogy/coauthors.py            print the list
        python3 genealogy/coauthors.py --refresh  download the arXiv listing again into arxiv_papers.json
"""
import difflib
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUB_TEX = (HERE.parent.parent / "WWW_UJ_ZOA_materials" / "CV_and_other_materials_english"
           / "09_Marcin_Plodzien_List_of_Publications.tex")
ARXIV = HERE / "arxiv_papers.json"
PUBMETA = HERE.parent / "data" / "pubmeta.json"
ARXIV_QUERY = "https://export.arxiv.org/api/query?search_query=au:Plodzien&max_results=500&sortBy=submittedDate"
HIDE_PUBS = {"B3"}
ACCENT = {"'": "\u0301", "`": "\u0300", '"': "\u0308", "=": "\u0304", ".": "\u0307", "v": "\u030c",
          "^": "\u0302", "~": "\u0303", "c": "\u0327", "k": "\u0328"}
# spellings in the list that differ from the name the person publishes under
ALIASES = {"Jan Kolodynski": "Jan Kołodyński", "JRM Saavedra": "J. R. M. Saavedra",
           "G. Juzeliūnas": "Gediminas Juzeliūnas", "G. Žlabys": "Giedrius Žlabys",
           "M. Mackoit Sinkevičienė": "Mažena Mackoit-Sinkevičienė", "D. Burba": "Domantas Burba"}


def detex(s):
    s = re.sub(r"\\ifmmode.*?\\else\s*(.*?)\\fi(\{\})?", r"\1", s)
    s = s.replace("\\textbf", "")
    s = s.replace("\\l{}", "ł").replace("\\L{}", "Ł").replace("\\i", "ı")
    s = re.sub(r"\\l\b\s*", "ł", s)
    s = re.sub(r"\\l\{", "ł{", s)

    def acc(m):
        base = "i" if m[2] == "ı" else m[2]
        return unicodedata.normalize("NFC", base + ACCENT[m[1]])
    s = re.sub(r"""\\(['`"=.^~])\s*\{?([A-Za-zı])\}?""", acc, s)
    s = re.sub(r"\\([vck])\s*\{([A-Za-z])\}", acc, s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "").replace("~", " ")).strip()


def fold(s):
    s = s.replace("ł", "l").replace("Ł", "L")
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def key(name):
    parts = [p for p in re.split(r"[\s\-]+", fold(name)) if p]
    return parts[0][0] + " " + parts[-1]


def refresh_arxiv():
    req = urllib.request.Request(ARXIV_QUERY, headers={"User-Agent": "personal-website-builder/1.0"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        authors = [a.find("a:name", ns).text.strip() for a in e.findall("a:author", ns)]
        if not any(key(a) == "m plodzien" for a in authors):
            continue
        out.append({"id": re.sub(r"v\d+$", "", e.find("a:id", ns).text.split("/abs/")[-1]),
                    "year": e.find("a:published", ns).text[:4],
                    "title": " ".join(e.find("a:title", ns).text.split()), "authors": authors})
    if not out:
        raise SystemExit("arXiv returned no entries; arxiv_papers.json left as it was")
    ARXIV.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def letters(s):
    return re.sub(r"[^a-z0-9]", "", fold(re.sub(r"\\[a-zA-Z]+", "", s)))


def arxiv_only(cv):
    """arXiv entries that are not in the CV list; cv = [(label, title, author keys, arXiv id)]."""
    if not ARXIV.exists():
        return []
    have = {a for _, _, _, a in cv if a}
    out = []
    for e in json.loads(ARXIV.read_text(encoding="utf-8")):
        who = {key(a) for a in e["authors"]}
        t = letters(e["title"])
        same = e["id"] in have
        for _, title, authors, _ in cv:
            r = difflib.SequenceMatcher(None, t, letters(title)).ratio()
            same = same or r >= 0.85 or (r >= 0.65 and authors == who)
        if not same:
            out.append(e)
    return out


def add(people, label, year, names):
    for name in names:
        if key(name) == "m plodzien":
            continue
        p = people.setdefault(key(name), {"names": [], "papers": [], "years": []})
        p["names"].append(name)
        p["papers"].append(label)
        p["years"].append(year)


def coauthors():
    text = PUB_TEX.read_text(encoding="utf-8")
    meta = json.loads(PUBMETA.read_text(encoding="utf-8")) if PUBMETA.exists() else {}
    people, cv = {}, []
    for label, raw in re.findall(r"\\item\[\{\[([^\]]+)\]\}\]\s*(.*?)(?=\\item\[|\\end\{itemize\})", text, flags=re.S):
        lines = [l.strip() for l in re.split(r"\\\\\s*\n", raw.strip()) if l.strip()]
        years = re.findall(r"\b((?:19|20)\d\d)\b", raw)
        names = [ALIASES.get(n.strip(), n.strip()) for n in detex(lines[1]).split(",") if n.strip()]
        aid = (re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", raw) or [None, meta.get(label, {}).get("arxiv", "")])[1]
        cv.append((label, detex(re.sub(r"^\\href\{[^}]*\}", "", lines[0])), {key(n) for n in names}, aid))
        papers = [(label, years[-1] if years else "", names)] if label not in HIDE_PUBS else []
        for label_, year, names in papers:
            add(people, label_, year, names)
    for e in arxiv_only(cv):
        add(people, "arXiv:" + e["id"], e["year"], e["authors"])
    out = []
    for k, p in people.items():
        # the fullest spelling: most letters in the given names, then the most frequent
        name = max(p["names"], key=lambda n: (len(n.split()[0].rstrip(".")) > 1, n != n.upper() and n[-1].islower(),
                                              p["names"].count(n), len(n)))
        ys = sorted(y for y in p["years"] if y)
        out.append({"id": "co_" + re.sub(r"\W+", "_", k), "name": name, "variants": sorted(set(p["names"])),
                    "papers": p["papers"], "n": len(p["papers"]), "first": ys[0], "last": ys[-1]})
    return sorted(out, key=lambda c: (-c["n"], c["first"], fold(c["name"].split()[-1])))


if __name__ == "__main__":
    if "--refresh" in sys.argv:
        print(len(refresh_arxiv()), "arXiv entries saved")
    cs = coauthors()
    for c in cs:
        print(c["n"], c["name"], c["first"] + "-" + c["last"], "|", "; ".join(c["variants"]) if len(c["variants"]) > 1 else "")
    print(len(cs), "co-authors")
