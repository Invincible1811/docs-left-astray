"""Convert the final report (Word) into an ACM sigconf LaTeX document and compile it.

Usage:
    python docx_to_latex.py

Reads ../Docs Left Astray - Final Report.docx and writes main.tex, figures/ and
"Docs Left Astray - Final Report (LaTeX).pdf" in this folder. Requires python-docx and tectonic.
"""
import re
import shutil
import subprocess
from pathlib import Path

import docx
from docx.oxml.ns import qn

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "Docs Left Astray - Final Report.docx"
PDF_NAME = "Docs Left Astray - Final Report (LaTeX).pdf"
WIDE_EMU = 4.5 * 914400

ESCAPE = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
          "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
          "±": r"$\pm$", "−": r"$-$", "≤": r"$\leq$", "≥": r"$\geq$", "²": r"\textsuperscript{2}",
          "…": r"\ldots{}", "×": r"$\times$", "→": r"$\rightarrow$", "≈": r"$\approx$", "κ": r"$\kappa$",
          "\t": " "}
URL = re.compile(r"https?://[^\s)]+[^\s).,;]")


def esc(text):
    out, pos = [], 0
    for m in URL.finditer(text):
        out.append("".join(ESCAPE.get(c, c) for c in text[pos:m.start()]))
        out.append(r"\url{" + m.group(0).replace("%", r"\%").replace("#", r"\#") + "}")
        pos = m.end()
    out.append("".join(ESCAPE.get(c, c) for c in text[pos:]))
    return "".join(out)


def runs_tex(p, skip=0):
    parts = []
    for r in p.runs:
        t = r.text
        if skip:
            cut = min(skip, len(t))
            t, skip = t[cut:], skip - cut
        if not t:
            continue
        s = esc(t)
        if r.font.superscript and s.strip():
            s = r"\textsuperscript{" + s + "}"
        if r.font.subscript and s.strip():
            s = r"\textsubscript{" + s + "}"
        if r.bold and s.strip():
            s = r"\textbf{" + s + "}"
        if r.italic and s.strip():
            s = r"\textit{" + s + "}"
        parts.append(s)
    return re.sub(r"\}\\textbf\{", "", "".join(parts)).strip()


def outline_level(p):
    ppr = p._p.pPr
    if ppr is None:
        return None
    e = ppr.find(qn("w:outlineLvl"))
    return int(e.get(qn("w:val"))) if e is not None else None


def surnames(authors):
    if "," not in authors:
        return [authors.rstrip(".")]
    return [s.strip() for s in re.findall(r"(?:^|, (?:& )?|& )([A-Z][^,&]*?), (?:[A-Z]\.[\s-]?)+", authors)]


def parse_reference(text):
    m = re.match(r"^(.*?)\s\((\d{4}|n\.d\.)[^)]*\)\.", text)
    authors, year = m.group(1), m.group(2)
    names = surnames(authors)
    first = re.sub(r"[^a-z]", "", names[0].lower())
    if len(names) == 1:
        short = names[0]
    elif len(names) == 2:
        short = f"{names[0]} and {names[1]}"
    else:
        short = f"{names[0]} et~al."
    full = short if len(names) < 3 else ", ".join(names[:-1]) + f", and {names[-1]}"
    return dict(first=names[0], year=year, key=first + re.sub(r"\W", "", year), short=short, full=full)


class Citations:
    NAME = r"([A-Z][\w\-]+(?: [A-Z][\w\-]+)?)(?: et al\.| (?:and|\\&) [A-Z][\w\-]+)?"

    def __init__(self, refs):
        self.map = {(r["first"], r["year"]): r["key"] for r in refs}

    def key(self, name, year):
        return self.map.get((name, year))

    def __call__(self, tex):
        def paren(m):
            inner = m.group(1)

            def one(c):
                k = self.key(c.group(1), c.group(2))
                return rf"\citealp{{{k}}}" if k else c.group(0)
            new = re.sub(self.NAME + r", (\d{4}|n\.d\.)", one, inner)
            return f"({new})"

        def narrative(m):
            k = self.key(m.group(1), m.group(2))
            return rf"\citet{{{k}}}" if k else m.group(0)

        def possessive(m):
            k = self.key(m.group(1), m.group(2))
            return rf"\citeauthor{{{k}}}'s \citeyearpar{{{k}}}" if k else m.group(0)

        tex = re.sub(r"([A-Z][\w\-]+)'s \((\d{4})\)", possessive, tex)
        tex = re.sub(self.NAME + r" \((\d{4}|n\.d\.)\)", narrative, tex)
        return re.sub(r"\(([^()]*?(?:\d{4}|n\.d\.)[^()]*)\)", paren, tex)


def table_tex(tbl, caption, note, cite):
    rows = [[cite(esc(c.text.strip())) for c in r.cells] for r in tbl.rows]
    ncol = len(rows[0])
    longest = max(len(c.text) for r in tbl.rows for c in r.cells)
    wide = ncol >= 4 or longest > 60
    env = "table*" if wide else "table"
    width = r"\textwidth" if wide else r"\columnwidth"
    spec = "".join(r">{\raggedright\arraybackslash}X" for _ in range(ncol))
    lines = [rf"\begin{{{env}}}[{'!t' if wide else '!tb'}]", r"\centering\footnotesize", rf"\caption{{{caption}}}",
             rf"\begin{{tabularx}}{{{width}}}{{{spec}}}", r"\toprule",
             " & ".join(rf"\textbf{{{c}}}" for c in rows[0]) + r" \\", r"\midrule"]
    lines += [" & ".join(r) + r" \\" for r in rows[1:]]
    lines += [r"\bottomrule", r"\end{tabularx}"]
    if note:
        lines.append(rf"\par\smallskip\raggedright {note}")
    lines.append(rf"\end{{{env}}}")
    return "\n".join(lines)


def main():
    d = docx.Document(SOURCE)
    body = list(d.element.body.iterchildren())
    paras = {p._p: p for p in d.paragraphs}
    tables = {t._tbl: t for t in d.tables}
    texts = [p.text.strip() for p in d.paragraphs]

    ref_start = texts.index("References")
    refs = [parse_reference(t) for t in texts[ref_start + 1:] if t]
    cite = Citations(refs)

    front = [t for t in texts[:texts.index("Abstract")] if t]
    title, subtitle, kind, authors, course, university, instructor, when = front[:8]
    figdir = HERE / "figures"
    shutil.rmtree(figdir, ignore_errors=True)
    figdir.mkdir()

    out, items, pending_fig, state = [], [], None, "front"
    abstract, keywords, bib = [], "", []
    i = 0

    def flush_list():
        if items:
            out.append("\\begin{itemize}\n" + "\n".join(rf"\item {x}" for x in items) + "\n\\end{itemize}")
            items.clear()

    while i < len(body):
        el = body[i]
        i += 1
        if el.tag == qn("w:tbl"):
            continue
        p = paras.get(el)
        if p is None:
            continue
        text = p.text.strip()
        style = p.style.name.lower()
        if style.startswith("toc") or text == "Table of Contents":
            continue
        if state == "front":
            if text == "Abstract":
                state = "abstract"
            continue
        if state == "abstract":
            if text.startswith("Keywords"):
                keywords = re.sub(r"^Keywords:\s*", "", text).rstrip(".")
                state = "body"
            elif text:
                abstract.append(cite(runs_tex(p)))
            continue
        if state == "refs":
            if text:
                bib.append(runs_tex(p))
            continue

        blips = el.findall(".//" + qn("a:blip"))
        if blips:
            rid = blips[0].get(qn("r:embed"))
            ext = el.find(".//" + qn("wp:extent"))
            pending_fig = (d.part.related_parts[rid].blob, int(ext.get("cx")) >= WIDE_EMU)
            continue
        if not text:
            continue

        lvl = outline_level(p)
        if text == "References":
            flush_list()
            state = "refs"
            continue
        if lvl is not None:
            flush_list()
            name = esc(re.sub(r"^\d+(\.\d+)*\.?\s+", "", text))
            out.append((r"\section{" if lvl == 0 else r"\subsection{") + name + "}")
            continue

        m = re.match(r"^Table (\d+):\s*(.*)", text)
        if m and i < len(body) and body[i].tag == qn("w:tbl"):
            flush_list()
            tbl = tables[body[i]]
            i += 1
            note = ""
            if i < len(body) and paras.get(body[i]) is not None and paras[body[i]].text.strip().startswith("Note."):
                note = cite(runs_tex(paras[body[i]]))
                i += 1
            out.append(table_tex(tbl, esc(m.group(2)), note, cite))
            continue

        m = re.match(r"^Figure (\d+):\s*(.*)", text)
        if m and pending_fig:
            flush_list()
            blob, wide = pending_fig
            pending_fig = None
            name = f"figure{m.group(1)}.png"
            (figdir / name).write_bytes(blob)
            note = ""
            if i < len(body) and paras.get(body[i]) is not None and paras[body[i]].text.strip().startswith("Note."):
                note = cite(runs_tex(paras[body[i]]))
                i += 1
            env = "figure*" if wide else "figure"
            width = r"\textwidth" if wide else r"\columnwidth"
            fig = [rf"\begin{{{env}}}[{'!t' if wide else '!tb'}]", r"\centering", rf"\includegraphics[width={width}]{{figures/{name}}}",
                   rf"\caption{{{esc(m.group(2))}}}"]
            if note:
                fig.append(rf"\par\footnotesize\raggedright {note}")
            fig.append(rf"\end{{{env}}}")
            out.append("\n".join(fig))
            continue

        if text.startswith("•"):
            items.append(cite(runs_tex(p).lstrip("•").strip()))
            continue
        flush_list()
        out.append(cite(runs_tex(p)))
    flush_list()

    biblines = []
    for r, entry in zip(refs, bib):
        label = f"{r['short']}({r['year']}){r['full']}"
        biblines.append(rf"\bibitem[{{{label}}}]{{{r['key']}}}" + "\n" + entry)

    author_tex = "\n".join(
        rf"\author{{{esc(a.strip())}}}" + "\n"
        + rf"\affiliation{{\institution{{{esc(university.split(',')[0])}}}\city{{Peterborough}}\state{{Ontario}}\country{{Canada}}}}"
        for a in re.split(r",\s*|\s+and\s+", authors) if a.strip())

    doc = rf"""\documentclass[sigconf,nonacm]{{acmart}}
\citestyle{{acmauthoryear}}
\usepackage{{tabularx}}
\usepackage{{placeins}}
\renewcommand{{\topfraction}}{{0.9}}
\renewcommand{{\bottomfraction}}{{0.8}}
\renewcommand{{\textfraction}}{{0.07}}
\renewcommand{{\floatpagefraction}}{{0.85}}
\renewcommand{{\dbltopfraction}}{{0.9}}
\renewcommand{{\dblfloatpagefraction}}{{0.85}}
\setcounter{{topnumber}}{{3}}
\setcounter{{dbltopnumber}}{{3}}
\setcounter{{totalnumber}}{{5}}
\settopmatter{{printacmref=false,printfolios=true}}
\renewcommand\footnotetextcopyrightpermission[1]{{}}
\setlength{{\emergencystretch}}{{2em}}

\begin{{document}}
\title{{{esc(title)}}}
\subtitle{{{esc(subtitle)}\\[4pt]\normalfont\small {esc(kind)}, {esc(course)}, {esc(university)}\\ {esc(instructor)}, {esc(when)}}}
{author_tex}
\renewcommand{{\shortauthors}}{{{esc(authors)}}}

\begin{{abstract}}
{chr(10).join(abstract)}
\end{{abstract}}
\keywords{{{esc(keywords)}}}

\maketitle

{chr(10).join(x + chr(10) for x in out if x)}
\FloatBarrier
\begin{{thebibliography}}{{{len(biblines)}}}
{chr(10).join(biblines)}
\end{{thebibliography}}
\end{{document}}
"""
    (HERE / "main.tex").write_text(doc, encoding="utf-8")
    subprocess.run(["tectonic", "--keep-logs", "main.tex"], cwd=HERE, check=True)
    shutil.move(HERE / "main.pdf", HERE / PDF_NAME)
    print(f"Wrote main.tex and {PDF_NAME}")


if __name__ == "__main__":
    main()
