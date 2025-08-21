
#!/usr/bin/env python3
import os, re, json, datetime as dt
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE = os.path.dirname(__file__)
AGENCIES = json.load(open(os.path.join(HERE, "agencies.json"), "r"))

HEADERS = {
    "User-Agent": "VanFinderBot/1.0 (+https://example.com)",
    "Accept-Language": "en-US,en;q=0.9",
}

VAN_KEYWORDS = ["van", "transit", "sprinter", "e-150", "e150", "e-250", "e250", "express 1500", "express 2500", "express 3500", "passenger van"]

def looks_like_van(text):
    t = (text or "").lower()
    return any(k in t for k in VAN_KEYWORDS)

def clean_space(s):
    import re
    return re.sub(r"\s+", " ", s or "").strip()

def to_float_price(s):
    if not s: return None
    import re
    m = re.search(r"\$?\s*([0-9][0-9,]*)(?:\.\d+)?", s.replace("\xa0"," "))
    if not m: return None
    try: return float(m.group(1).replace(",", ""))
    except: return None

def scrape_public_surplus(url, meta):
    # Parse Public Surplus list pages for auctions, filter to vans.
    out = []
    r = requests.get(url, headers=HEADERS, timeout=45)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "lxml")

    for a in soup.select("a[href*='/auction/view?auc=']"):
        title = clean_space(a.get_text(" ", strip=True))
        href = urljoin(url, a.get("href"))
        parent = a.find_parent("tr") or a.find_parent("div")
        block = clean_space(parent.get_text(" ", strip=True)) if parent else title
        if looks_like_van(block):
            price = to_float_price(block)
            city = meta.get("city","")
            end_time = ""
            m = re.search(r"(Ends[^|\n]+)", block, re.I)
            if m: end_time = m.group(1)
            out.append({
                "source": "Public Surplus",
                "state": meta.get("state",""),
                "city": city,
                "seller": meta.get("name",""),
                "title": title if title else block[:80],
                "price": price,
                "currency": "USD",
                "end_time": end_time,
                "url": url,
                "direct_url": href,
            })
    return out

def scrape_govdeals_list(url, meta):
    # Best-effort GovDeals list; skip gracefully if layout blocks scraping.
    out = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=45)
        r.raise_for_status()
    except Exception as e:
        print("GovDeals fetch failed:", e)
        return out
    soup = BeautifulSoup(r.text, "lxml")

    for a in soup.select("a[href*='/asset/'], a[href*='/listing/']"):
        title = clean_space(a.get_text(" ", strip=True))
        href = urljoin(url, a.get("href"))
        parent = a.find_parent("div")
        block = clean_space(parent.get_text(" ", strip=True)) if parent else title
        if looks_like_van(title) or looks_like_van(block):
            price = to_float_price(block)
            out.append({
                "source": "GovDeals",
                "state": meta.get("state",""),
                "city": meta.get("city",""),
                "seller": meta.get("name",""),
                "title": title or "GovDeals listing",
                "price": price,
                "currency": "USD",
                "end_time": "",
                "url": url,
                "direct_url": href,
            })
    return out

def build():
    items = []
    for a in AGENCIES:
        try:
            if a["platform"] == "public_surplus":
                items += scrape_public_surplus(a["url"], a)
            elif a["platform"] == "govdeals":
                items += scrape_govdeals_list(a["url"], a)
        except Exception as e:
            print("Error on", a["url"], e)
            continue

    # de-dupe by direct_url
    seen = set(); deduped = []
    for it in items:
        key = it.get("direct_url") or it.get("url")
        if key in seen: continue
        seen.add(key)
        deduped.append(it)

    data = { "generated_at": dt.datetime.utcnow().isoformat() + "Z",
             "count": len(deduped), "items": deduped }
    out_path = os.path.join(HERE, "..", "site", "vans.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(data, open(out_path, "w"), indent=2)
    print("Wrote", out_path, "with", len(deduped), "items")

if __name__ == "__main__":
    build()
