"""Pull fresh data into data/generated/. Every source is optional: a failure keeps the last good file.

  SERPAPI_KEY   (repo secret, optional)  Google Scholar via SerpAPI, the reliable path
  without it    falls back to the `scholarly` scraper, which Google sometimes blocks
  GITHUB_TOKEN  (provided by Actions)    GitHub stars and the profile README
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "data" / "generated"
GEN.mkdir(parents=True, exist_ok=True)
CV = yaml.safe_load((ROOT / "data" / "cv.yml").read_text())
GH = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"} if os.environ.get("GITHUB_TOKEN") else {}


def save(name, obj):
    (GEN / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    print(f"updated {name}")


def scholar_serpapi(sid, key):
    papers, start = [], 0
    while True:
        r = requests.get("https://serpapi.com/search.json", params={
            "engine": "google_scholar_author", "author_id": sid, "api_key": key,
            "num": 100, "start": start, "sort": "pubdate"}, timeout=60)
        r.raise_for_status()
        j = r.json()
        for a in j.get("articles", []):
            papers.append({"title": a.get("title"), "authors": a.get("authors"), "venue": a.get("publication"),
                           "year": a.get("year"), "cited_by": (a.get("cited_by") or {}).get("value") or 0,
                           "link": a.get("link")})
        if len(j.get("articles", [])) < 100:
            break
        start += 100
    table = {k: v for row in j.get("cited_by", {}).get("table", []) for k, v in row.items()}
    totals = {"citations": table.get("citations", {}).get("all"), "h_index": table.get("h_index", {}).get("all")}
    return {"papers": papers, "totals": totals}


def _scrape(sid, q):
    try:
        from scholarly import scholarly
        a = scholarly.fill(scholarly.search_author_id(sid), sections=["basics", "indices", "publications"])
        papers = [{"title": p["bib"].get("title"), "authors": "", "venue": p["bib"].get("citation"),
                   "year": p["bib"].get("pub_year"), "cited_by": p.get("num_citations", 0)} for p in a["publications"]]
        q.put({"papers": papers, "totals": {"citations": a.get("citedby"), "h_index": a.get("hindex")}})
    except Exception as e:
        q.put(e)


def scholar_scrape(sid, limit=120):
    """Fallback without SERPAPI_KEY. Google often blocks CI runners, so it runs in a
    separate process that is killed after `limit` seconds."""
    import multiprocessing as mp
    q = mp.Queue()
    proc = mp.Process(target=_scrape, args=(sid, q), daemon=True)
    proc.start()
    proc.join(limit)
    if proc.is_alive():
        proc.kill()
        raise TimeoutError("scholarly took too long (Google probably blocked the runner)")
    r = q.get(timeout=5)
    if isinstance(r, Exception):
        raise r
    return r


def sync_scholar():
    sid = CV["links"].get("scholar_id")
    if not sid:
        print("scholar: no scholar_id in cv.yml, skipped")
        return
    key = os.environ.get("SERPAPI_KEY")
    try:
        data = scholar_serpapi(sid, key) if key else scholar_scrape(sid)
    except Exception as e:  # keep yesterday's numbers rather than failing the build
        print(f"scholar: failed ({e}); keeping previous data", file=sys.stderr)
        return
    if data["papers"]:
        save("scholar.json", data)


def sync_github():
    stars = {}
    for r in CV.get("repos", []):
        if not r.get("repo"):
            continue
        try:
            j = requests.get(f"https://api.github.com/repos/{r['repo']}", headers=GH, timeout=30).json()
            if "stargazers_count" not in j:
                print(f"github: {r['repo']} not found ({j.get('message')})", file=sys.stderr)
                continue
            stars[r["repo"]] = j["stargazers_count"]
        except Exception as e:
            print(f"github: {r['repo']} failed ({e})", file=sys.stderr)
    if stars:
        save("github.json", stars)


def sync_about():
    """Use the text between <!-- about:start --> and <!-- about:end --> in the profile README."""
    user = CV["links"]["github"].rstrip("/").rsplit("/", 1)[-1]
    try:
        r = requests.get(f"https://raw.githubusercontent.com/{user}/{user}/HEAD/README.md", timeout=30)
        m = re.search(r"<!--\s*about:start\s*-->(.*?)<!--\s*about:end\s*-->", r.text, re.S)
    except Exception as e:
        print(f"about: failed ({e})", file=sys.stderr)
        return
    if not m:
        print("about: no markers in profile README, using cv.yml")
        return
    text = re.sub(r"<[^>]+>|[*_`#>]", "", m.group(1))
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if paras:
        save("about.json", {"paragraphs": paras})


def sync_assets():
    """Keep images topped up without hand work.

    - A publication with an arXiv link but no `image:` gets the paper's first figure
      saved to assets/img/auto/<arxiv-id>.<ext>.
    - Any item with `logo_domain: example.com` but no `logo:` gets that site's icon
      saved to assets/logos/auto/<domain>.png.
    Files are committed back to the repo, so each is fetched once and you can replace it later.
    """
    found = {}
    auto_img = ROOT / "assets" / "img" / "auto"
    auto_logo = ROOT / "assets" / "logos" / "auto"
    auto_img.mkdir(parents=True, exist_ok=True)
    auto_logo.mkdir(parents=True, exist_ok=True)
    for p in CV.get("publications", []):
        arx = next((u for u in (p.get("links") or {}).values() if "arxiv.org/abs/" in str(u)), None)
        if p.get("image") or not arx:
            continue
        aid = arx.rstrip("/").rsplit("/", 1)[-1]
        have = list(auto_img.glob(f"{aid}.*"))
        if not have:
            try:
                html = requests.get(f"https://arxiv.org/html/{aid}", timeout=60).text
                m = re.search(r'(?:src|data)="([^"]+?\.(png|jpg|svg))"', re.sub(r'(?:src|data)="https?://static[^"]+"', "", html))
                if m:
                    base = f"https://arxiv.org/html/{aid}/" if not m.group(1).startswith(aid) else "https://arxiv.org/html/"
                    blob = requests.get(base + m.group(1), timeout=60).content
                    dest = auto_img / f"{aid}.{m.group(2)}"
                    dest.write_bytes(blob)
                    have = [dest]
            except Exception as e:
                print(f"assets: arXiv {aid} failed ({e})", file=sys.stderr)
        if have:
            found[p["title"]] = str(have[0].relative_to(ROOT))
    def walk(x):
        if isinstance(x, dict):
            d = x.get("logo_domain")
            if d and not x.get("logo"):
                dest = auto_logo / f"{d}.png"
                if not dest.exists():
                    try:
                        dest.write_bytes(requests.get(f"https://www.google.com/s2/favicons?domain={d}&sz=128", timeout=30).content)
                    except Exception as e:
                        print(f"assets: logo {d} failed ({e})", file=sys.stderr)
                if dest.exists():
                    found["logo:" + d] = str(dest.relative_to(ROOT))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(CV)
    save("assets.json", found)


if __name__ == "__main__":
    # fast, reliable sources first; Scholar last because it is the one that gets blocked
    for step in (sync_assets, sync_github, sync_about, sync_scholar):
        try:
            step()
        except Exception as e:
            print(f"{step.__name__}: failed ({e})", file=sys.stderr)
    save("synced.json", {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")})
