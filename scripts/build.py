"""Build the site and the CV pages from data/cv.yml plus synced data.

  python scripts/build.py          -> writes _site/ (index.html, cv-en.html, cv-ko.html, assets)
  node scripts/pdf.mjs             -> turns _site/cv-*.html into _site/cv-en.pdf and _site/cv-ko.pdf

Synced inputs (all optional, written by the sync_*.py scripts):
  data/generated/scholar.json   citations per paper + totals from Google Scholar
  data/generated/github.json    stars per repo
  data/generated/about.json     About paragraphs from the GitHub profile README
"""
import datetime as dt
import html as htmlmod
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


def tr(v, lang):
    if isinstance(v, dict) and ("en" in v or "ko" in v):
        return v.get(lang) or v.get("en") or ""
    return v if v is not None else ""


def seo(site, lang):
    """<head> tags for search engines, link previews and AI crawlers, plus the robots/sitemap/llms.txt files."""
    cv = site["cv"]
    P, lk, cfg = cv["profile"], cv["links"], cv.get("site") or {}
    base = (cfg.get("url") or "https://daehuikim.github.io/").rstrip("/") + "/"
    page = base if lang == "en" else base + "ko.html"
    en, ko = P["name"]["en"], P["name"]["ko"]
    handle = cfg.get("handle") or ""
    org = tr(P["org"], "en").split(",")[0].strip()
    title = (f"{en} ({ko}) · {tr(P['role'], 'en')} at {org}" if lang == "en"
             else f"{ko} ({en}) · {org} {tr(P['role'], 'ko')}")
    desc = tr(P["lede"], lang)
    sameas = [u for u in (lk.get("github"), site.get("scholar_url"), lk.get("linkedin"), lk.get("acl")) if u]
    edu = cv.get("education") or []
    person = {
        "@type": "Person", "@id": base + "#person", "name": en,
        "alternateName": [x for x in (ko, handle) if x],
        "url": base, "image": base + P["photo"],
        "jobTitle": tr(P["role"], "en"), "description": tr(P["lede"], "en"),
        "worksFor": {"@type": "Organization", "name": tr(P["org"], "ko") if "Lab" in tr(P["org"], "ko") else tr(P["org"], "en"),
                     "parentOrganization": {"@type": "Organization", "name": "KT Corporation", "alternateName": ["KT", "케이티"],
                                            "url": "https://corp.kt.com/", "sameAs": "https://en.wikipedia.org/wiki/KT_Corporation"}},
        "alumniOf": [{"@type": "CollegeOrUniversity", "name": "POSTECH", "alternateName": "Pohang University of Science and Technology",
                      "url": "https://www.postech.ac.kr/"}] if edu else [],
        "address": {"@type": "PostalAddress", "addressLocality": "Seoul", "addressCountry": "KR"},
        "knowsAbout": tr(P.get("interests"), "en") or [],
        "knowsLanguage": ["ko", "en"],
        "sameAs": sameas,
    }
    works = [{"@type": "ScholarlyArticle", "headline": p["title"], "author": {"@id": base + "#person"},
              "datePublished": p["date"][:4], "publisher": p.get("venue"),
              **({"url": next(iter(p["links"].values()))} if p.get("links") else {})}
             for p in cv["publications"] if p.get("kind") in ("conference", "workshop", "journal") and p.get("site") is not False]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ProfilePage", "@id": page, "url": page, "name": title, "inLanguage": lang,
         "dateModified": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).replace(microsecond=0).isoformat(), "mainEntity": {"@id": base + "#person"}},
        person, *works]}
    e = lambda x: htmlmod.escape(str(x), quote=True)
    tags = [
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(desc)}">',
        f'<meta name="author" content="{e(en)}">',
        '<meta name="robots" content="index,follow,max-image-preview:large">',
        f'<link rel="canonical" href="{e(page)}">',
        f'<link rel="alternate" hreflang="en" href="{e(base)}">',
        f'<link rel="alternate" hreflang="ko" href="{e(base)}ko.html">',
        f'<link rel="alternate" hreflang="x-default" href="{e(base)}">',
        '<link rel="alternate" type="text/plain" title="LLM summary" href="llms.txt">',
        '<meta property="og:type" content="profile">',
        f'<meta property="og:site_name" content="{e(en)}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{e(page)}">',
        f'<meta property="og:image" content="{e(base + P["photo"])}">',
        f'<meta property="og:locale" content="{"en_US" if lang == "en" else "ko_KR"}">',
        f'<meta property="profile:first_name" content="{e(en.split()[0])}">',
        f'<meta property="profile:last_name" content="{e(en.split()[-1])}">',
        '<meta name="twitter:card" content="summary">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{e(base + P["photo"])}">',
    ]
    if cfg.get("google_site_verification"):
        tags.append(f'<meta name="google-site-verification" content="{e(cfg["google_site_verification"])}">')
    if cfg.get("naver_site_verification"):
        tags.append(f'<meta name="naver-site-verification" content="{e(cfg["naver_site_verification"])}">')
    tags.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return "\n".join(tags), base


def crawler_files(site, base):
    cv = site["cv"]
    P, lk = cv["profile"], cv["links"]
    today = dt.date.today().isoformat()
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}sitemap.xml\n")
    urls = ["", "ko.html", "cv-en.html", "cv-ko.html", "cv-en.pdf", "cv-ko.pdf", "llms.txt"]
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{base}{u}</loc><lastmod>{today}</lastmod></url>\n" for u in urls)
        + "</urlset>\n")
    en, ko = P["name"]["en"], P["name"]["ko"]
    handle = (cv.get("site") or {}).get("handle", "")
    L = [f"# {en} ({ko})", "",
         f"> {tr(P['lede'], 'en')}", "",
         f"{en} (Korean: {ko}; GitHub: {handle}) is a {tr(P['role'], 'en')} at {tr(P['org'], 'en')}, {tr(P['location'], 'en')}. "
         f"Korean: {ko}, {tr(P['org'], 'ko')} {tr(P['role'], 'ko')}.", ""]
    L += ["## About", ""] + [f"{x}\n" for x in tr(P["about"], "en")]
    L += ["## Research interests", "", ", ".join(tr(P["interests"], "en")), ""]
    L += ["## Experience", ""]
    for x in cv["experience"]:
        if x.get("site") is False:
            continue
        L.append(f"- {tr(x['title'], 'en')}, {tr(x['org'], 'en')} ({x.get('start', '')} to {x.get('end', '')})")
    L += ["", "## Education", ""]
    for x in cv["education"]:
        L.append(f"- {tr(x['degree'], 'en')}, {tr(x['school'], 'en')} ({str(x['start'])[:4]} to {str(x['end'])[:4]})")
    L += ["", "## Publications", ""]
    for p in cv["publications"]:
        if p.get("site") is False:
            continue
        link = next(iter((p.get("links") or {}).values()), "")
        L.append(f"- {p['title']}. {p.get('authors', '')}. {p.get('venue', '')}, {p['date'][:4]}." + (f" {link}" if link else ""))
    L += ["", "## Links", "", f"- Homepage (English): {base}", f"- Homepage (Korean): {base}ko.html",
          f"- CV: {base}cv-en.pdf (English), {base}cv-ko.pdf (Korean)"]
    for n, u in (("GitHub", lk.get("github")), ("Google Scholar", site.get("scholar_url")), ("LinkedIn", lk.get("linkedin")), ("ACL Anthology", lk.get("acl"))):
        if u:
            L.append(f"- {n}: {u}")
    (OUT / "llms.txt").write_text("\n".join(L) + "\n")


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

    env.filters["tr"] = tr

    data_json = json.dumps(site, ensure_ascii=False).replace("</", "<\\/")
    # index.html is plain HTML+JS (no Jinja), the data goes in as one JSON blob.
    # index.html opens in English, ko.html in Korean; scripts/prerender.mjs then bakes the rendered text into both.
    page = (ROOT / "templates" / "index.html").read_text()
    for lang, name in (("en", "index.html"), ("ko", "ko.html")):
        head, base = seo(site, lang)
        (OUT / name).write_text(page.replace("__HEAD__", head).replace("__LANG__", lang).replace("__DATA__", data_json))
    crawler_files(site, base)
    if (ROOT / "static").exists():   # e.g. a Search Console verification file, served at the site root
        for f in (ROOT / "static").iterdir():
            if f.is_file() and f.name != "README.md":
                shutil.copy(f, OUT / f.name)
    for lang in ("en", "ko"):
        html = env.get_template("cv.html").render(lang=lang, today=dt.date.today().isoformat(), **site)
        (OUT / f"cv-{lang}.html").write_text(html)
    (OUT / ".nojekyll").write_text("")
    print(f"built {OUT} with {len(pubs)} publications")


if __name__ == "__main__":
    main()
