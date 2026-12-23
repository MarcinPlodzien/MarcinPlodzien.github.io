#!/usr/bin/env python3
"""Draw the academic-genealogy figures from genealogy.json (English data).

Usage:  python3 genealogy/render.py

Writes, next to this script: genealogy_phd.svg/.png (PhD line), genealogy_full.svg/.png
(all established relations connected to Marcin Płodzień), genealogy_coauthors.svg/.png (the
full lineage plus his students and his co-authors) and five CSV tables.
Co-authors come from the LaTeX publication list (coauthors.py); people with the branch
"Co-authors" or "Supervisors of co-authors" in genealogy.json appear only in the co-author figure; his own students are in every figure. Needs the
Graphviz `dot` executable. Run it after editing genealogy.json, then run build.py, which
puts the page genealogy.html together from the JSON and these files.

Relations with status "uncertain" or "unknown" stay in the JSON but are not drawn.
"""
import csv
import html
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from coauthors import coauthors, key

HERE = Path(__file__).resolve().parent
CO_BRANCH = "Co-authors"   # people who are in the data only because they are co-authors
ST_BRANCH = "Students of Marcin Płodzień"
VIA_BRANCH = "Supervisors of co-authors"   # people who link a co-author to the tree
EXTRA = (CO_BRANCH, ST_BRANCH, VIA_BRANCH)   # drawn in compact boxes
ONLY_CO = (CO_BRANCH, VIA_BRANCH)            # drawn only in the co-author figure; his students are in every figure
ST_TINT, VIA_TINT = "#e9f1e4", "#eef0f2"
CO_TINT, CO_BAND, CO_TEXT = "#fdf1e6", "#fde3cc", "#8a3d00"
MIN_JOINT = 2              # a co-author is drawn from this number of joint papers on
ALWAYS = set()   # names drawn below the threshold too
# co-authors left out of the figure (author, 2026-12-23); their records stay in genealogy.json
SKIP = {"Maciej M. Maśka", "Timo Hyart", "Katarzyna Roszak", "Alba Cervera-Lierta",
        "Arnau Riera", "Andrés N. Cáliz",   # these two: Qilimanjaro
        "Timothy Heightman", "Marcin M. Wysokiński",
        "Mažena Mackoit-Sinkevičienė", "Michał Eckstein", "Julia Osęka-Lenart",
        "Wojciech Bruzda", "Ravindra W. Chhajlany", "Giedrius Žlabys", "Antonio Acín", "Enrique Rico",
        "Michał Tomza", "Anna Dawid", "Jessica O. de Almeida", "Mohit Lal Bera", "Tymoteusz Salamon",
        "Tobias Grass",
        "Jan Major"}
NOWHERE = {"Bogdan Damski"}   # left out of every figure and of the published data (author, 2026-12-23)
SKIP |= NOWHERE
ONLY_TREE = True   # draw a co-author only when drawn relations link them to Marcin Płodzień's tree
GRID_COLUMNS = 8           # co-authors without an established lineage link are set in a grid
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
    """Doctoral ancestors of Marcin Płodzień and his own PhD students, nobody else."""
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
    for e in visible(data):
        if e["kind"] == "phd" and e["from"] == ME:
            edges.append(e)
            ids.add(e["to"])
    return ids, edges, ("phd",)


def connected(data, with_coauthors=False):
    """Everyone linked to Marcin Płodzień through drawn relations."""
    only_co = set() if with_coauthors else {p["id"] for p in data["people"] if p.get("branch") in ONLY_CO}
    only_co |= {p["id"] for p in data["people"] if p["name"] in NOWHERE}
    edges = [e for e in visible(data) if e["from"] not in only_co and e["to"] not in only_co]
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


def with_coauthors(data):
    """The data plus every co-author, and the view that shows them all.

    Returns (data, view, joint, grid): joint maps a person id to the co-author record, grid is
    the list of co-authors that have no drawn relation at all. A co-author whose line of
    supervisors does not reach Marcin Płodzień's tree forms a small tree of its own.
    """
    data = dict(data, people=list(data["people"]))
    by_key = {key(p["name"]): p["id"] for p in data["people"]}
    skipped = {p["id"] for p in data["people"] if p["name"] in SKIP}
    joint = {}
    for c in coauthors():
        pid = by_key.get(key(c["name"]))   # people who are in the data anyway keep their count
        if c["name"] in SKIP or pid in skipped:
            continue
        if pid is None and c["n"] < MIN_JOINT and c["name"] not in ALWAYS:
            continue
        if pid is None:
            pid = c["id"]
            data["people"].append({"id": pid, "name": c["name"], "branch": CO_BRANCH})
        joint[pid] = c
    edges = [e for e in visible(data) if e["from"] not in skipped and e["to"] not in skipped]
    nb = defaultdict(set)
    for e in edges:
        nb[e["from"]].add(e["to"])
        nb[e["to"]].add(e["from"])
    ids, queue = {ME} | set(joint), [ME] + list(joint)
    while queue:
        for n in nb[queue.pop()] - ids:
            ids.add(n)
            queue.append(n)
    if ONLY_TREE:
        ids, queue = {ME}, [ME]
        while queue:
            for n in nb[queue.pop()] - ids:
                ids.add(n)
                queue.append(n)
        left_out = sorted(c["name"] for pid, c in joint.items() if pid not in ids)
        if left_out:
            print("co-authors not linked to the tree, not drawn:", ", ".join(left_out))
        joint = {pid: c for pid, c in joint.items() if pid in ids}
    # a supervisor of co-authors stays only while a drawn co-author descends from them
    via = {p["id"] for p in data["people"] if p.get("branch") == VIA_BRANCH}
    while True:
        idle = {v for v in via & ids if not any(e["from"] == v and e["to"] in ids for e in edges)}
        if not idle:
            break
        ids -= idle
    edges = [e for e in edges if e["from"] in ids and e["to"] in ids]
    grid = [pid for pid in joint if not nb[pid]]
    return data, (ids, edges, ("master", "phd", "postdoc", "mentor")), joint, grid


def papers(c):
    span = c["first"] if c["first"] == c["last"] else f'{c["first"]}–{c["last"]}'
    return f'co-author · {span}'


def count(c):
    """Number of joint papers, in brackets after the name."""
    return f' ({c["n"]})' if c else ""


def small_node(person, degrees, awards, c):
    """Compact box of a person who is in the figure as a co-author or as a student."""
    student = person.get("branch") == ST_BRANCH
    head = {ST_BRANCH: ST_TINT, VIA_BRANCH: VIA_TINT}.get(person.get("branch"), CO_TINT)
    rows = [f'<TR><TD ALIGN="LEFT" BGCOLOR="{head}" CELLPADDING="7"><FONT POINT-SIZE="13"><B>'
            f'{wrap(person["name"], 24)}{count(c)}</B></FONT></TD></TR>']
    for a in awards:
        rows.append(f'<TR><TD ALIGN="LEFT" BGCOLOR="#fff1bb" CELLPADDING="5"><FONT POINT-SIZE="10" COLOR="#785400">'
                    f'<B>★ Nobel Prize in {esc(a["category"])} {a["year"]}</B></FONT></TD></TR>')
    if c:
        rows.append(f'<TR><TD ALIGN="LEFT" BGCOLOR="{CO_BAND}" CELLPADDING="5"><FONT POINT-SIZE="10" COLOR="{CO_TEXT}">'
                    f'<B>{esc(papers(c))}</B></FONT></TD></TR>')
    for d in degrees:
        if d["degree_type"] not in ("phd", "master") or not (d.get("year") or d.get("institution")):
            continue
        kind = "PhD" if d["degree_type"] == "phd" else "MSc"
        cell = f'<FONT POINT-SIZE="10"><B>{kind + " · " + d["year"] if d.get("year") else kind}</B></FONT>'
        if d.get("institution"):
            cell += f'<BR ALIGN="LEFT"/><FONT POINT-SIZE="9" COLOR="#5d646d">{wrap(d["institution"], 34)}</FONT>'
        if d.get("advisor") and not student:
            cell += f'<BR ALIGN="LEFT"/><FONT POINT-SIZE="9" COLOR="#5d646d">{wrap("supervisor: " + d["advisor"], 34)}</FONT>'
        rows.append(f'<TR><TD ALIGN="LEFT" BALIGN="LEFT" CELLPADDING="6">{cell}</TD></TR>')
    return ('<TABLE BORDER="1" COLOR="#e0b48c" CELLBORDER="0" CELLSPACING="0" BGCOLOR="#ffffff" WIDTH="190">'
            + "".join(rows) + "</TABLE>")


def node(person, degrees, awards, tint, kinds, c=None):
    if person.get("branch") in EXTRA:
        return small_node(person, degrees, awards, c)
    rows = [f'<TR><TD ALIGN="LEFT" BGCOLOR="{tint}" CELLPADDING="10"><FONT POINT-SIZE="15"><B>'
            f'{wrap(person["name"], 40)}{count(c)}</B></FONT></TD></TR>']
    if c:
        rows.append(f'<TR><TD ALIGN="LEFT" BGCOLOR="{CO_BAND}" CELLPADDING="6"><FONT POINT-SIZE="11" COLOR="{CO_TEXT}">'
                    f'<B>{esc(papers(c))}</B></FONT></TD></TR>')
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


def dot(data, view, title, raster=False, joint=None, grid=()):
    joint = joint or {}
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
    tint = {b: TINTS[i % len(TINTS)] for i, b in enumerate(b for b in branches if b not in EXTRA)}
    tint[ST_BRANCH], tint[VIA_BRANCH] = ST_TINT, VIA_TINT
    tint[CO_BRANCH] = CO_TINT
    legend_kinds = ("phd",) if kinds == ("phd",) else ("master", "phd", "postdoc", "mentor")
    legend = " · ".join(f'<FONT COLOR="{STYLE[k][1]}">{STYLE[k][4]}</FONT>' for k in legend_kinds)
    # the legend is on the web page; a title is drawn only when one is given
    label = f'label=<<FONT POINT-SIZE="20"><B>{esc(title)}</B></FONT>>' if title else 'label=""'

    out = ["digraph genealogy {",
           f'graph [rankdir=BT, bgcolor="#ffffff", pad="0.35", nodesep="0.65", ranksep="1.0", splines=ortho, '
           f'outputorder=edgesfirst, fontname="{FONT}", labelloc=t, {label}];',
           f'node [shape=plain, fontname="{FONT}"];',
           f'edge [fontname="{FONT}", fontsize=10, arrowsize=0.8];']
    if raster:
        out.append('graph [size="20,27", dpi=110];')
    for p in data["people"]:
        if p["id"] in ids:
            ds = [d for d in degrees[p["id"]] if kinds != ("phd",) or d["degree_type"] == "phd"]
            out.append(f'"{p["id"]}" [label=<{node(p, ds, awards[p["id"]], tint[p.get("branch", "")], kinds, joint.get(p["id"]))}>, '
                       f'tooltip="{esc(p["name"])}"];')
    placement = data.get("edge_labels", {})
    mine = {e["to"] for e in edges if e["from"] == ME}   # his students stay right above him
    # his MSc students stand in one column, the earliest nearest to him
    column = [e["to"] for e in sorted((e for e in edges if e["from"] == ME and e["kind"] == "master"),
                                      key=lambda e: year(e.get("label")))]
    out += [f'"{a}" -> "{b}" [style=invis, weight=40];' for a, b in zip(column, column[1:])]
    stacked = set(column[1:])
    # the same for any supervisor with three or more co-authors as PhD students and nobody above them
    branch = {p["id"]: p.get("branch") for p in data["people"]}
    parents, children = defaultdict(list), defaultdict(list)
    for e in edges:
        parents[e["to"]].append(e)
        children[e["from"]].append(e)
    for sup, es in list(children.items()):
        leaves = [e for e in es if e["kind"] == "phd" and branch[e["to"]] in EXTRA
                  and len(parents[e["to"]]) == 1 and not children[e["to"]]]
        if sup != ME and len(leaves) >= 3:
            col = [e["to"] for e in sorted(leaves, key=lambda e: year(e.get("label")))]
            out += [f'"{a}" -> "{b}" [style=invis, weight=40];' for a, b in zip(col, col[1:])]
            stacked |= set(col[1:])
    for e in edges:
        style, colour, width, head, _ = STYLE[e["kind"]]
        opts = placement.get(e["id"], {}) if kinds != ("phd",) else {}
        # the line style already says PhD / MSc / postdoc, so the label keeps only the rest
        text = re.sub(r"^(PhD|MSc|postdoctoral|postdoc)\b\s*[·,]?\s*", "", opts.get("text") or e.get("label", ""))
        text = wrap(text, 28)
        where = opts.get("placement", "xlabel")
        extra = (f', labeldistance="{opts.get("label_distance", 5)}", labelangle="{opts.get("label_angle", 25)}"'
                 if where != "xlabel" else "")
        out.append(f'"{e["from"]}" -> "{e["to"]}" [style={style}, color="{colour}", fontcolor="{colour}", '
                   f'penwidth={width}, arrowhead={head}, weight={pull(e, mine)}, '
                   f'{"constraint=false, " if e["to"] in stacked and len(parents[e["to"]]) == 1 else ""}'
                   f'{where}=<{text}>{extra}];')
    if grid:
        # the grid is a block of its own, apart from the tree (above Marcin Płodzień there are only
        # his students); invisible edges keep its rows and columns in place
        rows = [grid[i:i + GRID_COLUMNS] for i in range(0, len(grid), GRID_COLUMNS)]
        out.append('subgraph cluster_coauthors { style="rounded,dashed"; color="#e0b48c"; margin=18; '
                   f'fontname="{FONT}"; fontsize=14; fontcolor="{CO_TEXT}"; labelloc=t; '
                   'label="Co-authors whose supervisors are not established";')
        for row in rows:
            out.append("{rank=same; " + " -> ".join(f'"{pid}"' for pid in row) + " [style=invis];}"
                       if len(row) > 1 else f'"{row[0]}";')
        out.append("}")
        for lower, upper in zip(rows, rows[1:]):
            out += [f'"{a}" -> "{b}" [style=invis, weight=20];' for a, b in zip(lower, upper)]
    out.append("}")
    return "\n".join(out)


def tag(svg, data, view):
    """Mark the boxes and lines in the SVG so that the web page can switch them on and off.

    A box gets its person id (data-id) and a role class: me, st (his student), co (co-author),
    via (supervisor of a co-author); and the name (data-name); a line gets its kind (phd, master, postdoc, mentor) and
    its two ends (data-a, data-b).
    """
    ids, edges, _ = view
    role = {CO_BRANCH: "co", ST_BRANCH: "st", VIA_BRANCH: "via"}
    cls = {p["id"]: "me" if p["id"] == ME else role.get(p.get("branch"), "lin") for p in data["people"]}
    name = {p["id"]: p["name"] for p in data["people"]}
    kinds = defaultdict(list)
    for e in edges:
        kinds[(e["from"], e["to"])].append("mentor" if e["kind"] == "praeses" else e["kind"])

    def a_node(m):
        pid = html.unescape(m[2])
        return f'{m[1]} class="node {cls.get(pid, "lin")}" data-id="{esc(pid)}" data-name="{esc(name.get(pid, pid))}">\n<title>{m[2]}</title>'

    def an_edge(m):
        a, b = html.unescape(m[2]).split("->")
        k = kinds[(a, b)].pop(0) if kinds[(a, b)] else "mentor"
        return f'{m[1]} class="edge {k}" data-a="{esc(a)}" data-b="{esc(b)}">\n<title>{m[2]}</title>'
    svg = re.sub(r'(<g id="node\d+") class="node">\n<title>(.*?)</title>', a_node, svg)
    return re.sub(r'(<g id="edge\d+") class="edge">\n<title>(.*?)</title>', an_edge, svg)


def pull(e, mine):
    """How strongly an edge keeps its two boxes in one column."""
    if e["from"] == ME:
        return 60 if e["kind"] == "phd" else 4   # a PhD student straight above him
    if e["to"] in mine:
        return 0
    return 3 if e["kind"] in ("phd", "master") else 1


def graphviz(text, fmt):
    r = subprocess.run(["dot", "-T" + fmt], input=text.encode(), capture_output=True, check=True)
    if r.stderr.strip():
        print(r.stderr.decode().strip())
    return r.stdout


def public(data):
    """The part of the data that some figure shows: what the website publishes and lists.

    Co-authors, their supervisors and students who are in genealogy.json but in no figure (skipped,
    or without a link to the tree) are left out, and so are the working notes on degrees.
    """
    views = [phd_line(data), connected(data), with_coauthors(data)[1]]
    ids = set().union(*(v[0] for v in views))
    ids |= {p["id"] for p in data["people"] if p.get("branch") not in EXTRA}   # the lineage data stays whole
    ids -= {p["id"] for p in data["people"] if p["name"] in NOWHERE}
    rel = {r["id"] for r in data["relationships"] if r["from"] in ids and r["to"] in ids}
    out = dict(data)
    out["people"] = [p for p in data["people"] if p["id"] in ids]
    out["degrees"] = [{k: v for k, v in d.items() if k != "note"} for d in data["degrees"] if d["person_id"] in ids]
    out["relationships"] = [r for r in data["relationships"] if r["id"] in rel]
    out["awards"] = [a for a in data["awards"] if a["person_id"] in ids]
    used = {i for x in out["degrees"] + out["relationships"] for i in x.get("source_ids") or []}
    gone = {i for x in data["degrees"] + data["relationships"] for i in x.get("source_ids") or []} - used
    out["sources"] = [x for x in data["sources"] if x["id"] not in gone]
    out["edge_labels"] = {k: v for k, v in data.get("edge_labels", {}).items() if k in rel}
    return out


def main():
    data = json.loads((HERE / "genealogy.json").read_text(encoding="utf-8"))
    co_data, co_view, joint, grid = with_coauthors(data)
    views = {"genealogy_phd": (phd_line(data), ""),
             "genealogy_full": (connected(data), ""),
             "genealogy_coauthors": (co_view, "")}
    for stem, (view, title) in views.items():
        extra = dict(joint=joint, grid=grid) if stem == "genealogy_coauthors" else {}
        src = co_data if extra else data
        svg = graphviz(dot(src, view, title, **extra), "svg").decode()
        # browsers without DejaVu Sans fall back to a narrower sans-serif, never to a serif font
        svg = svg.replace(f'font-family="{FONT}"', f'font-family="{FONT}, Helvetica, Arial, sans-serif"')
        (HERE / f"{stem}.svg").write_text(tag(svg, src, view), encoding="utf-8")
        (HERE / f"{stem}.png").write_bytes(graphviz(dot(src, view, title, raster=True, **extra), "png"))
    tables = {"people": ["id", "name", "orcid"],
              "degrees": ["person_id", "degree_type", "degree_label", "year", "institution", "title_original",
                          "title_language", "advisor", "status", "source_ids"],
              "relationships": ["id", "from", "to", "kind", "label", "status", "source_ids"],
              "sources": ["id", "title", "url"]}
    shown = public(data)
    for name, cols in tables.items():
        with open(HERE / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for row in shown[name]:
                w.writerow([";".join(row.get(c) or []) if c == "source_ids" else row.get(c, "") for c in cols])
    with open(HERE / "coauthors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "joint_papers", "first_year", "last_year", "publications"])
        for pid, c in joint.items():
            w.writerow([pid, c["name"], c["n"], c["first"], c["last"], ";".join(c["papers"])])
    tree = connected(co_data, with_coauthors=True)[0]
    print(f"co-authors drawn: {len(joint)}; in the tree of Marcin Płodzień: {len(set(joint) & tree)}; "
          f"in a tree of their own: {len(set(joint) - tree) - len(grid)}; without any link: {len(grid)}")
    for stem, (view, _) in views.items():
        print(f"{stem}: {len(view[0])} people, {len(view[1])} relations")


if __name__ == "__main__":
    main()
