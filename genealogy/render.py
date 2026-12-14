#!/usr/bin/env python3
"""Draw the academic-genealogy figures from genealogy.json (English data).

Usage:  python3 genealogy/render.py

Writes, next to this script: genealogy_phd.svg/.png (PhD line), genealogy_full.svg/.png
(all established relations connected to Marcin Płodzień) and four CSV tables. Needs the
Graphviz `dot` executable. Run it after editing genealogy.json, then run build.py, which
puts the page genealogy.html together from the JSON and these files.

Relations with status "uncertain" or "unknown" stay in the JSON but are not drawn.
"""
import csv
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ME = "plodzien"
HIDDEN = ("uncertain", "unknown")
FONT = "DejaVu Sans"
STYLE = {  # kind: (line style, colour, pen width, arrow head, legend text)
    "master": ("dotted", "#8E5EA2", 1.8, "normal", "MSc supervision (dotted)"),
    "phd": ("solid", "#0072B2", 1.8, "normal", "PhD supervision (solid)"),
    "postdoc": ("dashed", "#008F6B", 1.8, "normal", "postdoctoral mentoring (dashed)"),
    "mentor": ("solid", "#6B7280", 1.0, "onormal", "other teacher or mentor, historical praeses (thin, open arrow)"),
}
STYLE["praeses"] = STYLE["mentor"]
TINTS = ["#e6f2ef", "#e8eef6", "#f4ecdf", "#eeeaf4", "#e9f1e4", "#f5e9e5"]


def year(value):
    found = re.findall(r"(?<!\d)(?:1\d{3}|20\d{2})(?!\d)", str(value or ""))
    return "–".join(dict.fromkeys(found))


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def wrap(text, width):
    out = []
    for para in str(text or "").splitlines():
        line, n = [], 0
        for w in para.split():
            if line and n + len(w) + 1 > width:
                out.append(esc(" ".join(line)))
                line, n = [], 0
            line.append(w)
            n += len(w) + (len(line) > 1)
        out.append(esc(" ".join(line)))
    return '<BR ALIGN="LEFT"/>'.join(out)


def visible(data):
    return [e for e in data["relationships"] if e.get("status") not in HIDDEN]


def phd_line(data):
    """Doctoral ancestors of Marcin Płodzień, nobody else."""
    incoming = defaultdict(list)
    for e in visible(data):
        if e["kind"] == "phd":
            incoming[e["to"]].append(e)
    ids, queue, edges = {ME}, [ME], []
    while queue:
        for e in incoming[queue.pop()]:
            edges.append(e)
            if e["from"] not in ids:
                ids.add(e["from"])
                queue.append(e["from"])
    return ids, edges, ("phd",)


def connected(data):
    """Everyone linked to Marcin Płodzień through drawn relations."""
    edges = visible(data)
    nb = defaultdict(set)
    for e in edges:
        nb[e["from"]].add(e["to"])
        nb[e["to"]].add(e["from"])
    ids, queue = {ME}, [ME]
    while queue:
        for n in nb[queue.pop()] - ids:
            ids.add(n)
            queue.append(n)
    return ids, [e for e in edges if e["from"] in ids and e["to"] in ids], ("master", "phd", "postdoc", "mentor")


def node(person, degrees, awards, tint, kinds):
    rows = [f'<TR><TD ALIGN="LEFT" BGCOLOR="{tint}" CELLPADDING="10"><FONT POINT-SIZE="15"><B>'
            f'{wrap(person["name"], 40)}</B></FONT></TD></TR>']
    for a in awards:
        rows.append(f'<TR><TD ALIGN="LEFT" BGCOLOR="#fff1bb" CELLPADDING="6"><FONT POINT-SIZE="11" COLOR="#785400">'
                    f'<B>★ Nobel Prize in {esc(a["category"])} {a["year"]}</B></FONT></TD></TR>')
    shown = [d for d in degrees if d.get("year") or d.get("title_original")]
    for d in shown:
        cell = f'<FONT POINT-SIZE="11"><B>{wrap(" · ".join(x for x in (d.get("degree_label"), d.get("year")) if x), 52)}</B></FONT>'
        if d.get("title_original"):
            cell += f'<BR ALIGN="LEFT"/><FONT POINT-SIZE="11"><I>{wrap(d["title_original"], 54)}</I></FONT>'
        if d.get("institution"):
            cell += f'<BR ALIGN="LEFT"/><FONT POINT-SIZE="10" COLOR="#5d646d">{wrap(d["institution"], 60)}</FONT>'
        rows.append(f'<TR><TD ALIGN="LEFT" BALIGN="LEFT" CELLPADDING="8">{cell}</TD></TR>')
    if not shown and person.get("note"):
        rows.append(f'<TR><TD ALIGN="LEFT" CELLPADDING="8"><FONT POINT-SIZE="10" COLOR="#5d646d">{wrap(person["note"], 54)}</FONT></TD></TR>')
    return '<TABLE BORDER="1" COLOR="#b9c9cd" CELLBORDER="0" CELLSPACING="0" BGCOLOR="#ffffff">' + "".join(rows) + "</TABLE>"


def dot(data, view, title, raster=False):
    ids, edges, kinds = view
    degrees = defaultdict(list)
    for d in data["degrees"]:
        degrees[d["person_id"]].append(d)
    for ds in degrees.values():
        ds.sort(key=lambda d: d.get("year") or "9999")
    awards = defaultdict(list)
    for a in data["awards"]:
        awards[a["person_id"]].append(a)
    branches = list(dict.fromkeys(p.get("branch", "") for p in data["people"]))
    tint = {b: TINTS[i % len(TINTS)] for i, b in enumerate(branches)}
    legend_kinds = ("phd",) if kinds == ("phd",) else ("master", "phd", "postdoc", "mentor")
    legend = " · ".join(f'<FONT COLOR="{STYLE[k][1]}">{STYLE[k][4]}</FONT>' for k in legend_kinds)
    head = f'<FONT POINT-SIZE="20"><B>{esc(title)}</B></FONT><BR/>' if title else ""
    label = f'{head}<FONT POINT-SIZE="11">Arrows point from mentor to student<BR/>{legend}</FONT>'

    out = ["digraph genealogy {",
           f'graph [rankdir=BT, bgcolor="#ffffff", pad="0.35", nodesep="0.65", ranksep="1.0", splines=ortho, '
           f'outputorder=edgesfirst, fontname="{FONT}", labelloc=t, label=<{label}>];',
           f'node [shape=plain, fontname="{FONT}"];',
           f'edge [fontname="{FONT}", fontsize=10, arrowsize=0.8];']
    if raster:
        out.append('graph [size="20,27", dpi=110];')
    for p in data["people"]:
        if p["id"] in ids:
            ds = [d for d in degrees[p["id"]] if kinds != ("phd",) or d["degree_type"] == "phd"]
            out.append(f'"{p["id"]}" [label=<{node(p, ds, awards[p["id"]], tint[p.get("branch", "")], kinds)}>, '
                       f'tooltip="{esc(p["name"])}"];')
    placement = data.get("edge_labels", {})
    for e in edges:
        style, colour, width, head, _ = STYLE[e["kind"]]
        opts = placement.get(e["id"], {}) if kinds != ("phd",) else {}
        # the line style already says PhD / MSc / postdoc, so the label keeps only the rest
        text = re.sub(r"^(PhD|MSc|postdoc)\s*[·,]?\s*", "", opts.get("text") or e.get("label", ""))
        text = wrap(text, 28)
        where = opts.get("placement", "xlabel")
        extra = (f', labeldistance="{opts.get("label_distance", 5)}", labelangle="{opts.get("label_angle", 25)}"'
                 if where != "xlabel" else "")
        out.append(f'"{e["from"]}" -> "{e["to"]}" [style={style}, color="{colour}", fontcolor="{colour}", '
                   f'penwidth={width}, arrowhead={head}, weight={3 if e["kind"] in ("phd", "master") else 1}, '
                   f'{where}=<{text}>{extra}];')
    out.append("}")
    return "\n".join(out)


def graphviz(text, fmt):
    r = subprocess.run(["dot", "-T" + fmt], input=text.encode(), capture_output=True, check=True)
    if r.stderr.strip():
        print(r.stderr.decode().strip())
    return r.stdout


def main():
    data = json.loads((HERE / "genealogy.json").read_text(encoding="utf-8"))
    views = {"genealogy_phd": (phd_line(data), ""),
             "genealogy_full": (connected(data), "")}
    for stem, (view, title) in views.items():
        svg = graphviz(dot(data, view, title), "svg").decode()
        # browsers without DejaVu Sans fall back to a narrower sans-serif, never to a serif font
        svg = svg.replace(f'font-family="{FONT}"', f'font-family="{FONT}, Helvetica, Arial, sans-serif"')
        (HERE / f"{stem}.svg").write_text(svg, encoding="utf-8")
        (HERE / f"{stem}.png").write_bytes(graphviz(dot(data, view, title, raster=True), "png"))
    tables = {"people": ["id", "name", "orcid"],
              "degrees": ["person_id", "degree_type", "degree_label", "year", "institution", "title_original",
                          "title_language", "advisor", "status", "source_ids"],
              "relationships": ["id", "from", "to", "kind", "label", "status", "source_ids"],
              "sources": ["id", "title", "url"]}
    for name, cols in tables.items():
        with open(HERE / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for row in data[name]:
                w.writerow([";".join(row.get(c) or []) if c == "source_ids" else row.get(c, "") for c in cols])
    for stem, (view, _) in views.items():
        print(f"{stem}: {len(view[0])} people, {len(view[1])} relations")


if __name__ == "__main__":
    main()
