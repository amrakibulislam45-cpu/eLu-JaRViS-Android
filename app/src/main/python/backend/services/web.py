"""
Internet search & information (all FREE, no API key required):
  - Web search: DuckDuckGo HTML endpoint
  - News: Google News RSS
  - Encyclopedia: Wikipedia REST API
  - Images: Openverse API (open-licensed images) + Wikimedia Commons
  - Videos: DuckDuckGo search restricted to youtube.com
  - Weather: Open-Meteo (no key)
  - Currency: open.er-api.com (no key)
  - Page reading: fetches a URL and extracts the readable text
"""
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser

import requests

UA = ("Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "bn-BD,bn;q=0.9,en;q=0.8"}
TIMEOUT = 20


class WebError(Exception):
    pass


def _get(url, **kw):
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, **kw)
    except requests.RequestException as e:
        raise WebError(f"ইন্টারনেট সংযোগ সমস্যা: {e}")
    if r.status_code >= 400:
        raise WebError(f"HTTP {r.status_code} from {url[:80]}")
    return r


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(re.sub(r"\s+", " ", s)).strip()


# ---------------- Web search ----------------
def search(query: str, max_results: int = 8):
    if not query.strip():
        return []
    r = None
    try:
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": "wt-wt"},
                          headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise WebError(f"ইন্টারনেট সংযোগ সমস্যা: {e}")
    text = r.text
    results = []
    blocks = re.split(r'<div class="result results_links', text)[1:]
    for b in blocks:
        m = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            continue
        href = html.unescape(m.group(1))
        if "uddg=" in href:
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0])
        if href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com/y.js" in href:  # ads
            continue
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', b, re.S)
        results.append({
            "title": _clean(m.group(2)),
            "url": href,
            "snippet": _clean(sn.group(1)) if sn else "",
            "source": urllib.parse.urlparse(href).netloc.replace("www.", ""),
        })
        if len(results) >= max_results:
            break
    if not results:
        try:
            results = bing_search(query, max_results)
        except WebError:
            results = []
    if not results:
        # last fallback: Wikipedia search so the user still gets something real
        try:
            results = wikipedia_search(query, max_results)
        except WebError:
            pass
    return results


def bing_search(query: str, max_results: int = 8):
    """Fallback engine when DuckDuckGo shows a bot-check page."""
    r = _get("https://www.bing.com/search", params={"q": query, "setlang": "en"})
    out = []
    for b in r.text.split('<li class="b_algo"')[1:]:
        links = [u for u in re.findall(r'href="(https?://[^"]+)"', b) if "bing.com" not in u and "microsoft.com" not in u]
        h2 = re.search(r"<h2[^>]*>(.*?)</h2>", b, re.S)
        if not links or not h2:
            continue
        p = re.search(r"<p[^>]*>(.*?)</p>", b, re.S)
        url = html.unescape(links[0])
        out.append({"title": _clean(h2.group(1)), "url": url, "snippet": _clean(p.group(1)) if p else "",
                    "source": urllib.parse.urlparse(url).netloc.replace("www.", "")})
        if len(out) >= max_results:
            break
    return out


def wikipedia_search(query: str, limit: int = 5, lang: str = None):
    lang = lang or ("bn" if re.search(r"[\u0980-\u09FF]", query) else "en")
    r = _get(f"https://{lang}.wikipedia.org/w/api.php",
             params={"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": limit})
    out = []
    for it in r.json().get("query", {}).get("search", []):
        title = it["title"]
        out.append({"title": title, "snippet": _clean(it.get("snippet", "")),
                    "url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                    "source": f"{lang}.wikipedia.org"})
    return out


def wikipedia_summary(title: str, lang: str = "en"):
    r = _get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}")
    d = r.json()
    return {"title": d.get("title"), "extract": d.get("extract"),
            "url": d.get("content_urls", {}).get("desktop", {}).get("page")}


# ---------------- News ----------------
def news(query: str = "", lang: str = "bn", max_results: int = 10):
    if lang == "bn":
        params = {"hl": "bn", "gl": "BD", "ceid": "BD:bn"}
    else:
        params = {"hl": "en-US", "gl": "US", "ceid": "US:en"}
    url = "https://news.google.com/rss"
    if query:
        url += "/search"
        params["q"] = query
    r = _get(url, params=params)
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        raise WebError("News feed পড়া যায়নি")
    items = []
    for item in root.iter("item"):
        src = item.find("source")
        items.append({
            "title": _clean(item.findtext("title", "")),
            "url": item.findtext("link", ""),
            "published": item.findtext("pubDate", ""),
            "source": src.text if src is not None else "",
        })
        if len(items) >= max_results:
            break
    return items


# ---------------- Images / Videos ----------------
def image_search(query: str, max_results: int = 12):
    out = []
    try:
        r = _get("https://api.openverse.org/v1/images/", params={"q": query, "page_size": max_results})
        for it in r.json().get("results", []):
            out.append({"title": it.get("title") or query, "thumb": it.get("thumbnail") or it.get("url"),
                        "url": it.get("url"), "page": it.get("foreign_landing_url"),
                        "license": it.get("license", ""), "source": it.get("source", "openverse")})
    except WebError:
        pass
    if not out:
        r = _get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": 6, "gsrlimit": max_results, "prop": "imageinfo",
            "iiprop": "url", "iiurlwidth": 320, "format": "json"})
        for p in (r.json().get("query", {}).get("pages", {}) or {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            out.append({"title": p.get("title", "").replace("File:", ""), "thumb": ii.get("thumburl"),
                        "url": ii.get("url"), "page": ii.get("descriptionurl"), "license": "", "source": "wikimedia"})
    return out


def video_search(query: str, max_results: int = 8):
    """Reads YouTube's public search results page (no API key)."""
    import json as _json
    vids = []
    try:
        r = requests.get("https://www.youtube.com/results", params={"search_query": query},
                         headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                  "Chrome/124.0 Safari/537.36", "Accept-Language": "en"}, timeout=TIMEOUT)
        m = re.search(r"var ytInitialData = (\{.*?\});</script>", r.text, re.S)
        data = _json.loads(m.group(1)) if m else {}
    except (requests.RequestException, ValueError):
        data = {}

    def walk(o):
        if isinstance(o, dict):
            if "videoRenderer" in o:
                yield o["videoRenderer"]
            for v in o.values():
                yield from walk(v)
        elif isinstance(o, list):
            for v in o:
                yield from walk(v)

    for v in walk(data):
        vid = v.get("videoId")
        if not vid:
            continue
        vids.append({
            "video_id": vid,
            "title": "".join(x.get("text", "") for x in v.get("title", {}).get("runs", [])),
            "channel": (v.get("ownerText", {}).get("runs") or [{}])[0].get("text", ""),
            "duration": v.get("lengthText", {}).get("simpleText", ""),
            "views": v.get("viewCountText", {}).get("simpleText", ""),
            "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={vid}", "source": "youtube.com"})
        if len(vids) >= max_results:
            break
    if not vids:  # fallback through the web search engine
        for r in search(f"{query} youtube", max_results=max_results * 2):
            m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", r["url"])
            if m:
                vid = m.group(1)
                vids.append({**r, "video_id": vid, "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                             "url": f"https://www.youtube.com/watch?v={vid}"})
    return vids[:max_results]


# ---------------- Page reading ----------------
class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "header", "footer", "nav", "form", "aside"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "tr", "section", "article"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.title, self._in_title = [], 0, "", False
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href and href.startswith("http"):
                self.links.append(href)
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def fetch_page(url: str, max_chars: int = 15000):
    if not re.match(r"^https?://", url):
        url = "https://" + url
    r = _get(url)
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        from . import documents
        text = documents.pdf_text_from_bytes(r.content)
        return {"url": url, "title": url.rsplit("/", 1)[-1], "text": text[:max_chars], "links": [], "type": "pdf"}
    p = _TextExtractor()
    p.feed(r.text)
    text = re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", "".join(p.parts))).strip()
    return {"url": url, "title": p.title.strip(), "text": text[:max_chars],
            "links": list(dict.fromkeys(p.links))[:40], "type": "html",
            "status": r.status_code, "size": len(r.content)}


# ---------------- Weather ----------------
WMO = {0: "পরিষ্কার আকাশ", 1: "প্রায় পরিষ্কার", 2: "আংশিক মেঘলা", 3: "মেঘলা", 45: "কুয়াশা", 48: "কুয়াশা",
       51: "হালকা গুঁড়ি বৃষ্টি", 53: "গুঁড়ি বৃষ্টি", 55: "ঘন গুঁড়ি বৃষ্টি", 61: "হালকা বৃষ্টি", 63: "বৃষ্টি",
       65: "ভারী বৃষ্টি", 71: "হালকা তুষার", 73: "তুষার", 75: "ভারী তুষার", 80: "হালকা ঝরো বৃষ্টি",
       81: "ঝরো বৃষ্টি", 82: "প্রবল ঝরো বৃষ্টি", 95: "বজ্রঝড়", 96: "শিলাসহ বজ্রঝড়", 99: "শিলাসহ প্রবল বজ্রঝড়"}


def geocode(city: str):
    r = _get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1, "language": "en"})
    res = r.json().get("results")
    if not res:
        raise WebError(f"'{city}' শহর খুঁজে পাওয়া যায়নি")
    g = res[0]
    return {"name": g["name"], "country": g.get("country", ""), "lat": g["latitude"], "lon": g["longitude"],
            "timezone": g.get("timezone", "auto")}


def weather(city: str = None, lat: float = None, lon: float = None):
    place = {"name": city or "", "country": ""}
    if lat is None or lon is None:
        place = geocode(city or "Dhaka")
        lat, lon = place["lat"], place["lon"]
    r = _get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "timezone": "auto",
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 5})
    d = r.json()
    cur = d.get("current", {})
    daily = d.get("daily", {})
    days = []
    for i, day in enumerate(daily.get("time", [])):
        days.append({"date": day, "max": daily["temperature_2m_max"][i], "min": daily["temperature_2m_min"][i],
                     "rain": (daily.get("precipitation_probability_max") or [None] * 10)[i],
                     "desc": WMO.get(daily["weather_code"][i], "")})
    return {"place": f"{place['name']}, {place['country']}".strip(", "),
            "temp": cur.get("temperature_2m"), "feels": cur.get("apparent_temperature"),
            "humidity": cur.get("relative_humidity_2m"), "wind": cur.get("wind_speed_10m"),
            "desc": WMO.get(cur.get("weather_code"), ""), "daily": days, "source": "open-meteo.com"}


# ---------------- Currency ----------------
def currency(amount: float, frm: str, to: str):
    frm, to = frm.upper(), to.upper()
    r = _get(f"https://open.er-api.com/v6/latest/{frm}")
    d = r.json()
    if d.get("result") != "success" or to not in d.get("rates", {}):
        raise WebError(f"{frm}->{to} রেট পাওয়া যায়নি")
    rate = d["rates"][to]
    return {"amount": amount, "from": frm, "to": to, "rate": rate, "result": round(amount * rate, 4),
            "updated": d.get("time_last_update_utc"), "source": "open.er-api.com"}


# ---------------- World time (offline, uses tz database) ----------------
CITY_TZ = {
    "dhaka": "Asia/Dhaka", "ঢাকা": "Asia/Dhaka", "kolkata": "Asia/Kolkata", "delhi": "Asia/Kolkata",
    "london": "Europe/London", "new york": "America/New_York", "tokyo": "Asia/Tokyo", "dubai": "Asia/Dubai",
    "riyadh": "Asia/Riyadh", "mecca": "Asia/Riyadh", "makkah": "Asia/Riyadh", "paris": "Europe/Paris",
    "berlin": "Europe/Berlin", "sydney": "Australia/Sydney", "singapore": "Asia/Singapore",
    "kuala lumpur": "Asia/Kuala_Lumpur", "beijing": "Asia/Shanghai", "moscow": "Europe/Moscow",
    "los angeles": "America/Los_Angeles", "toronto": "America/Toronto", "karachi": "Asia/Karachi",
    "doha": "Asia/Qatar", "istanbul": "Europe/Istanbul", "cairo": "Africa/Cairo", "seoul": "Asia/Seoul",
}


def world_time(city: str):
    from zoneinfo import ZoneInfo
    tzname = CITY_TZ.get(city.strip().lower())
    if not tzname and "/" in city:
        tzname = city.strip()
    if not tzname:
        try:
            tzname = geocode(city)["timezone"]
        except WebError:
            raise WebError(f"'{city}' এর টাইমজোন পাওয়া যায়নি")
    t = datetime.now(ZoneInfo(tzname))
    return {"city": city, "timezone": tzname, "time": t.strftime("%I:%M %p"), "date": t.strftime("%A, %d %B %Y"),
            "iso": t.isoformat()}
