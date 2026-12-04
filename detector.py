"""Assignment Similarity Detector
Usage:  python detector.py submissions
        python detector.py submissions --template question.txt
"""
import argparse, html, re, sys, zipfile
from itertools import combinations
from pathlib import Path

CHUNK = 5        # number of words in a row that counts as a match
MIN_WORDS = 30   # files with fewer words are not scored
TOP = 30         # how many pairs get highlighted text
TYPES = {".txt", ".md", ".py", ".java", ".c", ".cpp", ".js", ".docx", ".pdf"}


def read_file(path):
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader             # installed from requirements.txt
        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if path.suffix.lower() == ".docx":          # a .docx is a zip with XML inside
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        xml = xml.replace("</w:p>", "\n")
        return html.unescape(re.sub(r"<[^>]+>", "", xml))
    return path.read_text(encoding="utf-8-sig", errors="replace")


def split_words(text):
    """Each word as (lowercase word, start position, end position)."""
    return [(m.group().lower(), m.start(), m.end()) for m in re.finditer(r"\w+", text)]


def chunks(words, size=CHUNK):
    w = [x[0] for x in words]
    return [tuple(w[i:i + size]) for i in range(len(w) - size + 1)]


def matched_positions(doc_chunks, shared, size=CHUNK):
    """Indexes of the words that belong to any shared chunk."""
    found = set()
    for i, c in enumerate(doc_chunks):
        if c in shared:
            found.update(range(i, i + size))
    return found


def load(folder, template, size=CHUNK, min_words=MIN_WORDS):
    docs, skipped = [], []
    for path in sorted(Path(folder).rglob("*")):
        if not path.is_file():
            continue
        name = str(path.relative_to(folder))
        if path.suffix.lower() not in TYPES:
            skipped.append((name, "unsupported file type, check by hand"))
            continue
        try:
            text = read_file(path)
        except ModuleNotFoundError:
            skipped.append((name, "PDF reader missing, run: pip install pypdf"))
            continue
        except Exception as e:
            skipped.append((name, f"could not be read ({type(e).__name__})"))
            continue
        words = split_words(text)
        all_chunks = chunks(words, size)
        # words copied from the assignment question should not count
        usable = len(words) - len(matched_positions(all_chunks, template, size))
        if not words and path.suffix.lower() == ".pdf":
            skipped.append((name, "no readable text (scanned or blank PDF), check by hand"))
        elif not words:
            skipped.append((name, "empty file"))
        elif usable < min_words:
            skipped.append((name, f"too short to judge ({usable} usable words)"))
        else:
            docs.append({"name": name, "text": text, "words": words, "chunks": all_chunks,
                         "usable": usable, "size": size, "set": set(all_chunks) - template})
    return docs, skipped


def compare(a, b):
    shared = a["set"] & b["set"]
    pa = matched_positions(a["chunks"], shared, a["size"])
    pb = matched_positions(b["chunks"], shared, b["size"])
    score = 100 * (len(pa) + len(pb)) / (a["usable"] + b["usable"])
    return {"a": a, "b": b, "pa": pa, "pb": pb, "score": min(score, 100)}


def highlight(doc, positions):
    text, words, out, last = doc["text"], doc["words"], [], 0
    order = sorted(positions)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and order[j + 1] == order[j] + 1:
            j += 1
        start, end = words[order[i]][1], words[order[j]][2]
        out += [html.escape(text[last:start]), "<mark>", html.escape(text[start:end]), "</mark>"]
        last, i = end, j + 1
    out.append(html.escape(text[last:]))
    return "".join(out)


def report(pairs, skipped, count):
    e = html.escape
    h = ["""<!doctype html><meta charset="utf-8"><title>Similarity Report</title><style>
body{font-family:sans-serif;max-width:1100px;margin:auto;padding:16px;background:#fff;color:#222}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:8px;text-align:left}
.cols{display:flex;gap:12px;flex-wrap:wrap}.cols>div{flex:1;min-width:280px}
pre{white-space:pre-wrap;background:#f6f8fa;padding:12px;max-height:400px;overflow:auto}
mark{background:#ffe066}summary{cursor:pointer;padding:8px 0}</style><h1>Similarity Report</h1>"""]
    h.append(f"<p>{count} files compared, {len(pairs)} pairs. A high score means "
             "<b>please review</b>; it is not proof of copying.</p>")
    h.append("<table><tr><th>Rank</th><th>File A</th><th>File B</th><th>Similarity</th></tr>")
    for n, p in enumerate(pairs, 1):
        h.append(f"<tr><td>{n}</td><td>{e(p['a']['name'])}</td><td>{e(p['b']['name'])}</td>"
                 f"<td>{p['score']:.1f}%</td></tr>")
    h.append("</table><h2>Matching passages (click to open)</h2>")
    shown = [p for p in pairs[:TOP] if p["score"] > 0]
    if not shown:
        h.append("<p>No matching passages found.</p>")
    for p in shown:
        h.append(f"<details><summary>{e(p['a']['name'])} vs {e(p['b']['name'])} "
                 f"({p['score']:.1f}%)</summary><div class='cols'>")
        for k in ("a", "b"):
            h.append(f"<div><h3>{e(p[k]['name'])}</h3>"
                     f"<pre>{highlight(p[k], p['p' + k])}</pre></div>")
        h.append("</div></details>")
    h.append("<h2>Files not scored</h2><ul>")
    h += [f"<li>{e(n)}: {e(r)}</li>" for n, r in skipped] or ["<li>None</li>"]
    h.append("</ul>")
    return "\n".join(h)


def main():
    ap = argparse.ArgumentParser(description="Rank similar submissions")
    ap.add_argument("folder")
    ap.add_argument("--template", help="text every student was given; ignored in matching")
    args = ap.parse_args()
    if not Path(args.folder).is_dir():
        sys.exit(f"Folder not found: {args.folder}")
    template = set(chunks(split_words(read_file(Path(args.template))))) if args.template else set()
    docs, skipped = load(args.folder, template)
    pairs = sorted((compare(a, b) for a, b in combinations(docs, 2)),
                   key=lambda p: p["score"], reverse=True)
    for p in pairs:
        print(f"{p['score']:5.1f}%  {p['a']['name']}  <->  {p['b']['name']}")
    for name, why in skipped:
        print(f"not scored: {name} - {why}")
    if len(docs) < 2:
        print("Need at least 2 long enough files to compare.")
    Path("report.html").write_text(report(pairs, skipped, len(docs)), encoding="utf-8")
    print("Open report.html in your browser.")


if __name__ == "__main__":
    main()
