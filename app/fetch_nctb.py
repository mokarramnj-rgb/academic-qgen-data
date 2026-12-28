#!/usr/bin/env python3
"""Download NCTB textbooks from nctb.cloud (2025 catalogue).

Usage:
  python3 app/fetch_nctb.py --list-only                 # catalogue, no downloads
  python3 app/fetch_nctb.py --class 4                   # Bangla version only
  python3 app/fetch_nctb.py --class 3,4,5 --versions bn,en
  python3 app/fetch_nctb.py --classes 3-10              # everything (large!)

PDFs go to data/books/<year>/<level>/class-<n>/ (gitignored, never committed).
A manifest.csv in data/books/ records title/version/url/file/size/status.
"""
import argparse, csv, html, os, re, subprocess, sys, urllib.request

BASE = "https://nctb.cloud/textbooks/{year}/{level}/class-{n}/"
LEVELS = {1:"primary",2:"primary",3:"primary",4:"primary",5:"primary",
          6:"secondary",7:"secondary",8:"secondary",9:"secondary",10:"secondary"}
# class-9 page covers 9-10; check both slugs
SLUGS = {9:["class-9"], 10:["class-9"]}

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent":"academic-qgen/1.0"})
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8","replace")

def parse_page(html_text, cls, level, year):
    """Links: <a href="...uc?export=download&amp;id=...">... Download<span class="sr-only">Bangla version<!-- --> of <!-- -->TITLE</span></a>"""
    out, seen = [], set()
    pat = r'href="(https://drive\.google\.com/uc\?export=download[^"]+)"[^>]*>.*?Download<span class="sr-only">(Bangla|English) version(?:<!-- -->)? of (?:<!-- -->)?([^<]+)</span>'
    for href, ver, title in re.findall(pat, html_text, flags=re.S):
        ver, title, href = ver.lower(), html.unescape(title.strip()), html.unescape(href)
        if href in seen: continue
        seen.add(href)
        gid = re.search(r"[?&]id=([\w-]+)", href)
        out.append(dict(year=year, level=level, class_=cls, title=title,
                        version="bn" if ver=="bangla" else "en",
                        drive_id=gid.group(1) if gid else "", url=href))
    return out

def catalogue(classes, year):
    books = []
    for cls in classes:
        for slug in SLUGS.get(cls, [f"class-{cls}"]):
            found = []
            for y in dict.fromkeys([year, "2024"]):  # 2025 catalogue lacks class-9 page
                url = BASE.format(year=y, level=LEVELS[cls], n=slug.split("-")[1])
                try:
                    page = fetch(url)
                except Exception as e:
                    print(f"WARN cannot fetch {url}: {e}", file=sys.stderr); continue
                found = parse_page(page, cls, LEVELS[cls], y)
                if found: break
            if not found: print(f"WARN no books for class {cls} (tried {year}, 2024)", file=sys.stderr)
            books += found
    # dedupe by drive_id+version (class 9 and 10 share a page)
    uniq, seen = [], set()
    for b in books:
        k = (b["drive_id"], b["version"])
        if k not in seen: seen.add(k); uniq.append(b)
    return uniq

def slugify(title):
    s = re.sub(r"[^\w\sÀ-ÿऀ-ॿ]", " ", title, flags=re.UNICODE)
    return re.sub(r"\s+", "-", s).strip("-")[:80] or "book"

def download(book, root):
    d = os.path.join(root, str(book["year"]), book["level"], f"class-{book['class_']}")
    os.makedirs(d, exist_ok=True)
    fname = os.path.join(d, f"{slugify(book['title'])}-{book['version']}-{book['drive_id'][:8]}.pdf")
    if os.path.exists(fname) and open(fname,"rb").read(4) == b"%PDF":
        return fname, os.path.getsize(fname), "exists"
    url = f"https://drive.google.com/uc?export=download&confirm=t&id={book['drive_id']}"
    r = subprocess.run(["curl","-sL","-o",fname,url], capture_output=True, text=True)
    if r.returncode or not os.path.exists(fname) or open(fname,"rb").read(4) != b"%PDF":
        return fname, 0, f"FAILED rc={r.returncode} {r.stderr[:120]}"
    return fname, os.path.getsize(fname), "ok"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--classes", default="4", help="e.g. 4 or 3-10 or 3,4,5")
    ap.add_argument("--year", default="2025")
    ap.add_argument("--versions", default="bn", help="bn,en or both")
    ap.add_argument("--list-only", action="store_true")
    a = ap.parse_args()
    if "-" in a.classes and "," not in a.classes:
        lo, hi = map(int, a.classes.split("-")); classes = list(range(lo, hi+1))
    else:
        classes = [int(x) for x in a.classes.split(",") if x.strip()]
    want = set(a.versions.split(","))
    books = [b for b in catalogue(classes, a.year) if b["version"] in want]
    print(f"{len(books)} books for classes {classes} ({a.year}, versions={sorted(want)})")
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "books")
    rows = []
    for i, b in enumerate(books, 1):
        label = f"[{i}/{len(books)}] class {b['class_']} {b['version']} {b['title']}"
        if a.list_only:
            print(label, "->", b["url"]); rows.append({**b, "file":"", "bytes":0, "status":"listed"}); continue
        path, size, status = download(b, root)
        print(f"{label}  {size/1e6:.1f} MB {status}", flush=True)
        rows.append({**b, "file": os.path.relpath(path, root), "bytes": size, "status": status})
    if a.list_only:
        return
    os.makedirs(root, exist_ok=True)
    man = os.path.join(root, "manifest.csv")
    mode = "a" if os.path.exists(man) else "w"
    with open(man, mode, newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year","level","class_","title","version","drive_id","url","file","bytes","status"])
        if mode == "w": w.writeheader()
        w.writerows(rows)
    print("manifest:", man)

if __name__ == "__main__":
    main()
