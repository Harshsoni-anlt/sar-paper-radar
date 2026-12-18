#!/usr/bin/env python3
"""SAR paper radar: one Markdown digest a day of new arXiv papers on synthetic aperture radar.

  python3 radar.py               fetch, then write digests/YYYY/YYYY-MM-DD.md and the README's latest section
  python3 radar.py --selftest    no network: parse a saved response, a made-up day, an empty day

The day is India time (UTC+5:30). A paper is new if arXiv first published it in the last WINDOW_DAYS days and no
earlier digest lists it. Title, authors and the first sentence of the abstract are arXiv's own text, unchanged apart
from whitespace; nothing is summarised or rewritten. A day with nothing new still gets its file, saying so and
giving the query. Exit 0 = the day's file is written (or already up to date); 1 = the run failed. When arXiv could
not be read, nothing was written.

Standard library only, no key.
"""
import datetime, hashlib, html, os, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
DIGESTS = os.path.join(ROOT, "digests")
README = os.path.join(ROOT, "README.md")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
API = "https://export.arxiv.org/api/query"
UA = "sar-paper-radar/1.0 (a daily digest; one query a day)"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}

CATEGORIES = ("eess.IV", "cs.CV", "physics.geo-ph", "eess.SP")
TERMS = ('"synthetic aperture radar"', "SAR", "InSAR", "PolSAR", '"Sentinel-1"')
QUERY = "(" + " OR ".join(f"cat:{c}" for c in CATEGORIES) + ") AND (" + " OR ".join(f"ti:{t} OR abs:{t}" for t in TERMS) + ")"
PAGE = 100          # results per request, newest submission first
MAX_PAGES = 3       # stop after this many pages even if they are all inside the window
WINDOW_DAYS = 7     # arXiv lists nothing at weekends and its API can lag a day; the digests remove repeats
LATEST_ITEMS = 5    # titles shown in the README's latest section

# Words a listed paper may not carry, as SHA-256 digests of the lower-case word. A paper's title, abstract, comment,
# authors and affiliations are lower-cased and split into runs of letters and digits, and each word is looked up.
BLOCKED_SHA256 = {"4bba6306ccd09e984651d9f9b131192cdfe5ef0d997c4ca003d9458e4dfc397c"}

MARK_START, MARK_END = "<!-- latest:start -->", "<!-- latest:end -->"


def fetch(start):
    """One page of results, as text. Three tries, because arXiv's API answers 503 or an empty feed now and then."""
    url = API + "?" + urllib.parse.urlencode({"search_query": QUERY, "sortBy": "submittedDate", "sortOrder": "descending",
                                              "start": start, "max_results": PAGE})
    for wait in (0, 10, 30):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                text = r.read().decode("utf-8")
            # The query matches well over a thousand papers in all; a total of 0, or a page with no entries, is the
            # API failing quietly, and would otherwise overwrite a good day with an empty one.
            feed = ET.fromstring(text)
            if int(feed.findtext("o:totalResults", "0", NS)) > 0 and feed.find("a:entry", NS) is not None:
                return text
        except (OSError, ET.ParseError, ValueError):
            pass
    raise RuntimeError("arXiv's API did not answer with results after three tries")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def save(path, text):
    Path(path).write_text(text, encoding="utf-8")


def words(s):
    return " ".join(s.split())


def first_sentence(abstract):
    """The abstract's first sentence: up to the first '.', '!' or '?' that is followed by a space and a capital, digit,
    bracket or quote, and that does not close a known abbreviation or a single capital (an initial, "U.S."). The whole
    abstract, if no such stop is found."""
    text = words(abstract)
    for m in re.finditer(r"[.!?](?=\s+[A-Z0-9(\[\"\u201c])", text):
        if not re.search(r"(?:\b(?:e\.g|i\.e|et al|al|Figs?|Eqs?|Refs?|vs|cf|Dr|Prof|approx|resp|No)|(?:^|[\s.(])[A-Z])$", text[:m.start()]):
            return text[:m.end()]
    return text


def parse(feed_text):
    """Papers from one page of the API's Atom feed: id (without version), title, authors, affiliations, published
    date (UTC), primary category, abstract and comment."""
    papers = []
    for e in ET.fromstring(feed_text).findall("a:entry", NS):
        raw_id = e.findtext("a:id", "", NS).strip()
        m = re.search(r"arxiv\.org/abs/(.+?)(v\d+)?$", raw_id)
        if not m:
            continue
        authors = [words(a.findtext("a:name", "", NS)) for a in e.findall("a:author", NS)]
        affiliations = [words(x.text or "") for a in e.findall("a:author", NS) for x in a.findall("x:affiliation", NS)]
        prim = e.find("x:primary_category", NS)
        papers.append({
            "id": m.group(1),
            "title": words(e.findtext("a:title", "", NS)),
            "authors": [a for a in authors if a],
            "affiliations": [a for a in affiliations if a],
            "published": datetime.datetime.strptime(e.findtext("a:published", "", NS).strip(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc),
            "category": prim.get("term", "") if prim is not None else "",
            "abstract": words(e.findtext("a:summary", "", NS)),
            "comment": words(e.findtext("x:comment", "", NS)),
        })
    return papers


def blocked(paper, digests=BLOCKED_SHA256):
    """True if a word of the paper has a listed digest (see BLOCKED_SHA256 above)."""
    text = " ".join([paper["title"], paper["abstract"], paper["comment"], *paper["authors"], *paper["affiliations"]])
    return any(hashlib.sha256(w.encode()).hexdigest() in digests for w in re.findall(r"[a-z0-9]+", text.lower()))


def listed_before(today):
    """arXiv ids in every digest before today's."""
    seen = set()
    for year in sorted(os.listdir(DIGESTS)) if os.path.isdir(DIGESTS) else []:
        for name in sorted(os.listdir(os.path.join(DIGESTS, year))):
            if name.endswith(".md") and name[:-3] < today.isoformat():
                seen |= set(re.findall(r"arxiv\.org/abs/([^\s)]+)", read(os.path.join(DIGESTS, year, name))))
    return seen


def select(papers, today, seen, digests=BLOCKED_SHA256):
    """New papers for the day, newest first, each once: inside the window, in no earlier digest, carrying no listed word."""
    since = datetime.datetime.combine(today - datetime.timedelta(days=WINDOW_DAYS), datetime.time(), IST)
    out, ids = [], set()
    for p in sorted(papers, key=lambda p: p["published"], reverse=True):
        if p["published"] >= since and p["id"] not in seen and p["id"] not in ids and not blocked(p, digests):
            ids.add(p["id"])
            out.append(p)
    return out


def md(s):
    """Text made safe for Markdown: no tag can open, and brackets, emphasis and backticks print as written."""
    return re.sub(r"([\\`*_\[\]])", r"\\\1", html.escape(s, quote=False))


def digest(today, papers):
    day = today.strftime("%-d %b %Y")
    lines = [f"# New SAR papers on arXiv, {day}", ""]
    if not papers:
        lines += ["No new papers matched.", ""]
    else:
        lines += [f"{len(papers)} new on arXiv. Titles, authors and the first sentence of each abstract are arXiv's own text.", ""]
        for p in papers:
            names = ", ".join(p["authors"][:6]) + (f" and {len(p['authors']) - 6} more" if len(p["authors"]) > 6 else "")
            lines += [f"## [{md(p['title'])}](https://arxiv.org/abs/{p['id']})", "",
                      f"{md(names)}. First submitted {p['published']:%Y-%m-%d} (UTC), {p['category']}.", "",
                      f"> {md(first_sentence(p['abstract']))}", ""]
    lines += ["---", "", f"Query, run {datetime.datetime.now(IST):%Y-%m-%d %H:%M} India time: `{QUERY}`, newest first; "
              f"a paper counts if arXiv first published it in the last {WINDOW_DAYS} days and no earlier digest lists it.", ""]
    return "\n".join(lines)


def latest(today, papers, path):
    rel = os.path.relpath(path, os.path.dirname(README))
    head = f"[{today.isoformat()}]({rel}): " + (f"{len(papers)} new paper{'s' if len(papers) != 1 else ''}." if papers else "no new papers matched.")
    items = [f"- [{md(p['title'])}](https://arxiv.org/abs/{p['id']})" for p in papers[:LATEST_ITEMS]]
    more = [f"- and {len(papers) - LATEST_ITEMS} more in the digest"] if len(papers) > LATEST_ITEMS else []
    return "\n".join([MARK_START, head, *([""] + items + more if items else []), MARK_END])


def write(today, papers):
    path = os.path.join(DIGESTS, today.strftime("%Y"), today.isoformat() + ".md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    old = read(path) if os.path.exists(path) else None
    new = digest(today, papers)
    # A second run on the same day changes the file only if it found something new; the time stamp alone is no news.
    if old is not None and re.sub(r"run \S+ \S+ India", "", old) == re.sub(r"run \S+ \S+ India", "", new):
        return path, False
    readme = read(README)
    start, end = readme.index(MARK_START), readme.index(MARK_END) + len(MARK_END)   # before any write: no markers, no files
    save(path, new)
    save(README, readme[:start] + latest(today, papers, path) + readme[end:])
    return path, True


def run():
    today = datetime.datetime.now(IST).date()
    papers, start = [], 0
    for _ in range(MAX_PAGES):
        page = parse(fetch(start))
        papers += page
        cutoff = datetime.datetime.combine(today - datetime.timedelta(days=WINDOW_DAYS), datetime.time(), IST)
        if len(page) < PAGE or min(p["published"] for p in page) < cutoff:
            break
        start += PAGE
        time.sleep(3)   # arXiv asks for at most one request every three seconds
    chosen = select(papers, today, listed_before(today))
    path, changed = write(today, chosen)
    print(f"{os.path.relpath(path, ROOT)}: {len(chosen)} new" + ("" if changed else ", unchanged since the last run today"))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"message=Digest {today.isoformat()}: " + (f"{len(chosen)} new paper{'s' if len(chosen) != 1 else ''}" if chosen else "no new papers matched") + "\n")


def selftest():
    import tempfile
    global DIGESTS, README
    feed = read(os.path.join(ROOT, "tests", "arxiv-response.xml"))
    papers = parse(feed)
    assert [p["id"] for p in papers] == ["2612.00004", "2612.00003", "2612.00002", "2612.00001", "2611.00009"], [p["id"] for p in papers]
    a = papers[0]
    assert a["title"] == "Coherence-aware phase unwrapping for Sentinel-1 InSAR time series" and a["category"] == "eess.IV"
    assert a["authors"] == ["A. Rao", "B. Ortiz"] and a["affiliations"] == ["Example University"]
    assert first_sentence(a["abstract"]) == "Phase unwrapping fails where coherence drops, e.g. over vegetation and water."
    assert first_sentence("One sentence only") == "One sentence only"
    assert first_sentence("Results follow Smith et al. Then more. And more.") == "Results follow Smith et al. Then more."
    assert first_sentence("Data from the U.S. Geological Survey and J. Doe agree. Next.") == "Data from the U.S. Geological Survey and J. Doe agree."
    assert first_sentence("We test Dr. Who's method. 3D results follow.") == "We test Dr. Who's method."
    assert md("A <b>[x]</b> *y*") == "A &lt;b&gt;\\[x\\]&lt;/b&gt; \\*y\\*"

    # Blocked words, with a decoy set: whole words, in any field.
    decoy = {hashlib.sha256(b"qzvdecoy").hexdigest()}
    planted = papers[2]
    assert planted["affiliations"] == ["QZVdecoy Institute"]
    assert blocked(planted, decoy) and not blocked(planted) and not blocked(papers[0], decoy)
    assert blocked({**papers[0], "title": "QZVDECOY's speckle filter"}, decoy)
    assert not blocked({**planted, "affiliations": ["QZVdecoyx Labs"]}, decoy)                     # whole words only
    assert BLOCKED_SHA256 and all(re.fullmatch(r"[0-9a-f]{64}", d) for d in BLOCKED_SHA256)

    # Selection, the files and the empty day, in a scratch copy of the repository layout.
    with tempfile.TemporaryDirectory() as tmp:
        DIGESTS, README = os.path.join(tmp, "digests"), os.path.join(tmp, "README.md")
        save(README, f"intro\n\n{MARK_START}\nold\n{MARK_END}\n\nrest\n")
        os.makedirs(os.path.join(DIGESTS, "2026"))
        save(os.path.join(DIGESTS, "2026", "2026-12-17.md"), "## [Old](https://arxiv.org/abs/2612.00001)\n")
        today = datetime.date(2026, 12, 18)
        chosen = select(papers, today, listed_before(today), decoy)
        # 00004 and 00003 are new; 00002 carries a decoy word; 00001 is in yesterday's digest; 2611.00009 is older than the window.
        assert [p["id"] for p in chosen] == ["2612.00004", "2612.00003"], [p["id"] for p in chosen]
        path, changed = write(today, chosen)
        text = read(path)
        assert changed and "## [Coherence-aware phase unwrapping" in text and "arxiv.org/abs/2612.00002" not in text and QUERY in text
        assert "[2026-12-18](digests/2026/2026-12-18.md): 2 new papers." in read(README) and "rest" in read(README)
        assert write(today, chosen) == (path, False)                            # a second run with nothing new: no change
        empty_day = datetime.date(2026, 12, 19)
        path, changed = write(empty_day, [])
        assert changed and "No new papers matched." in read(path) and QUERY in read(path)
        assert "no new papers matched." in read(README)
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    try:
        run()
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {e}")
        sys.exit(1)
