"""Build the site and the CV pages from data/cv.yml plus synced data.

  python scripts/build.py          -> writes _site/ (index.html, cv-en.html, cv-ko.html, assets)
  node scripts/pdf.mjs             -> turns _site/cv-*.html into _site/cv-en.pdf and _site/cv-ko.pdf

Synced inputs (all optional, written by the sync_*.py scripts):
  data/generated/scholar.json   citations per paper + totals from Google Scholar
  data/generated/github.json    stars per repo
  data/generated/about.json     About paragraphs from the GitHub profile README
"""
import datetime as dt
import json
import re
import shutil
from difflib import SequenceMatcher
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
GEN = ROOT / "data" / "generated"


def load_json(name):
    p = GEN / name
    return json.loads(p.read_text()) if p.exists() else None


def norm(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def same_title(a, b):
    return SequenceMatcher(None, norm(a), norm(b)).ratio() > 0.88


def merge_scholar(pubs, scholar):
    """Attach citation counts; add Scholar papers missing from cv.yml."""
    if not scholar:
        return pubs, None
    for p in pubs:
        for s in scholar.get("papers", []):
            if any(same_title(t, s["title"]) for t in (p["title"], p.get("title_ko")) if t):
                p["cited"] = s.get("cited_by", 0)
                s["_matched"] = True
                break
    for s in scholar.get("papers", []):
        if s.get("_matched") or not s.get("title"):
            continue
        pubs.append({
            "title": s["title"], "authors": s.get("authors", ""), "venue": s.get("venue") or "Google Scholar",
            "kind": "other", "date": f"{s.get('year') or dt.date.today().year}-01", "cited": s.get("cited_by", 0),
            "links": {"Scholar": s["link"]} if s.get("link") else {}, "auto": True,
        })
    pubs.sort(key=lambda p: str(p.get("date", "")), reverse=True)
    return pubs, scholar.get("totals")


def main():
    cv = yaml.safe_load((ROOT / "data" / "cv.yml").read_text())
    for p in cv["publications"]:
        p["date"] = str(p.get("date", ""))
        p.setdefault("links", {})
    pubs, totals = merge_scholar(cv["publications"], load_json("scholar.json"))
    cv["publications"] = pubs

    gh = load_json("github.json") or {}
    for r in cv.get("repos", []):
        if r.get("repo") and r["repo"] in gh:
            r["stars"] = gh[r["repo"]]

    # auto-fetched images and logos (see sync_assets), then warn about any broken paths
    auto = load_json("assets.json") or {}
    for p in cv["publications"]:
        if not p.get("image") and p["title"] in auto:
            p["image"] = auto[p["title"]]

    def fill_logos(x):
        if isinstance(x, dict):
            if x.get("logo_domain") and not x.get("logo") and "logo:" + x["logo_domain"] in auto:
                x["logo"] = auto["logo:" + x["logo_domain"]]
            for v in x.values():
                fill_logos(v)
        elif isinstance(x, list):
            for v in x:
                fill_logos(v)
    fill_logos(cv)

    def check_paths(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("image", "logo", "photo") and isinstance(v, str) and v and not (ROOT / v).exists():
                    print(f"warning: {k} file not found: {v}")
                check_paths(v)
        elif isinstance(x, list):
            for v in x:
                check_paths(v)
    check_paths(cv)

    about = load_json("about.json")
    if about and about.get("paragraphs"):
        cv["profile"]["about"]["en"] = about["paragraphs"]

    # yaml turns 2026-07 into a string but 2026 into an int; make dates strings everywhere
    def strdates(x):
        if isinstance(x, dict):
            return {k: strdates(v) for k, v in x.items()}
        if isinstance(x, list):
            return [strdates(v) for v in x]
        if isinstance(x, (int, dt.date)) and not isinstance(x, bool):
            return str(x)
        return x
    cv = strdates(cv)

    synced = load_json("synced.json") or {}
    site = {
        "cv": cv,
        "totals": totals,
        "synced": synced.get("at"),
        "scholar_url": f"https://scholar.google.com/citations?user={cv['links']['scholar_id']}" if cv["links"].get("scholar_id") else "",
    }

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT / "assets", OUT / "assets")
    if (ROOT / "files").exists():
        shutil.copytree(ROOT / "files", OUT / "files")

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))

    def tr(v, lang):
        if isinstance(v, dict) and ("en" in v or "ko" in v):
            return v.get(lang) or v.get("en") or ""
        return v if v is not None else ""
    env.filters["tr"] = tr

    data_json = json.dumps(site, ensure_ascii=False).replace("</", "<\\/")
    # index.html is plain HTML+JS (no Jinja), the data goes in as one JSON blob
    (OUT / "index.html").write_text((ROOT / "templates" / "index.html").read_text().replace("__DATA__", data_json))
    for lang in ("en", "ko"):
        html = env.get_template("cv.html").render(lang=lang, today=dt.date.today().isoformat(), **site)
        (OUT / f"cv-{lang}.html").write_text(html)
    (OUT / ".nojekyll").write_text("")
    print(f"built {OUT} with {len(pubs)} publications")


if __name__ == "__main__":
    main()
