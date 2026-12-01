# -*- coding: utf-8 -*-
"""zh -- Chinese (zh-TW and zh-CN) versions of the English text inside the website's data files, from a phrase book.

Owner, 28 Nov 2026: "Ensure all other locale in the website are fully translate"; 29 Nov 2026: "Don't use a key": the
sentence patterns are translated once, here in the project, as a fixed phrase book (engine15/zh_phrases.json). Nothing
in this file calls a model or the network. A sentence the book does not know stays English (so do news headlines).

What it does, for one data file X.json (page.json, stocks.json, engine.json, ...):
  1. walks the JSON and collects every string that shows English words (names, dates, links and codes are left out);
  2. cuts each string into pieces (at "; ", " \u00b7 ", " | " and between sentences) and masks the numbers and tickers in
     each piece ("BTC leads by 6.7 pts" -> "[[0]] leads by [[1]] pts"), so one pattern serves every later number;
  3. looks each pattern up in the phrase book {"t": {pattern: {"zh-TW": ..., "zh-CN": ...}}};
  4. writes X.zh.json beside the file: {"schema": 1, "generated_utc", "source_md5", "strings", "translated",
     "zh-TW": {english: chinese}, "zh-CN": {...}} with only the strings whose every piece is known. The page looks a
     string up by its exact English; a string that is not in the map stays English (and the page shows its note line).

The data file itself is never touched, and nothing here runs inside the engine's step. Standard library only, so other
jobs (the books' files) can copy this file and the phrase book unchanged:

    python zh.py file IN.json [OUT.json] --phrases zh_phrases.json
"""
import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import sys
import tempfile
import time

LANGS = ("zh-TW", "zh-CN")
PHRASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zh_phrases.json")
BANNED = ("kro" "nos", "\u514b\u7f85\u8afe\u65af", "\u514b\u7f57\u8bfa\u65af", "\u30af\u30ed\u30ce\u30b9",
          "\u512a\u52e2", "\u4f18\u52bf")          # the model's old name; and the claim word "edge / advantage"

# keys whose values are never shown as prose (links, ids, times, codes)
SKIP_KEYS = {"url", "link", "href", "id", "uid", "src", "image", "img", "icon", "md5", "sha", "hash", "schema",
             "generated_utc", "as_of", "ts", "time", "t", "utc", "date", "since", "until", "opened", "closed",
             "entry_utc", "exit_utc", "next_open_utc", "sym", "symbol", "ticker", "asset", "code", "why_out",
             "side", "dir", "direction", "status", "kind", "type", "key", "voice_key", "book", "tf", "interval",
             "name", "names", "short_name", "label", "tag", "tags", "source", "sources", "site", "publisher",
             "news", "headlines"}
WORD = re.compile(r"[A-Za-z]{2,}")
LOWER_WORD = re.compile(r"\b[a-z]{2,}\b")
CAPS_WORD = re.compile(r"\b(?:HOLD|ENTER|EXIT|WAIT|STEP|ASIDE|LONG|SHORT|FLAT|BUY|SELL|UP|DOWN|MANDATE|AGAINST|NONE|MIXED)\b")   # plain English in capitals
ISO = re.compile(r"^\d{4}-\d\d-\d\d([ T]\d\d:\d\d(:\d\d)?(\.\d+)?(Z|[+-]\d\d:?\d\d)?)?$")
URLISH = re.compile(r"^(https?://|/|\./|\.\./)\S*$")
IDENT = re.compile(r"^[A-Za-z0-9]+(?:[_.][A-Za-z0-9]+)+$")          # field and book names: risk_to_all_stops_usd, b_trend30
SEP = re.compile(r"(; | \u00b7 | \| |(?<=[a-z)%\d])\. (?=[A-Z\d]))")
FINE = re.compile(r"(, |: )")                       # only for a piece the book does not hold whole (technical readings)
FINER = re.compile(r"( \+ | \()")                   # then brackets and sums: "resistance at 5 (round number + pivot zone)"
STACKED = re.compile(r"( and )")                    # only in a list of levels ("... levels stacked within 0.25 ATR")
SEP_OUT = {" and ": " / ", " + ": " + ", " (": "\uff08", "; ": "\uff1b", ". ": "\u3002", ", ": "\uff0c", ": ": "\uff1a"}
# a number with its sign, currency, thousands, decimals and a short unit glued to it: -1.4%, $108k, 6.7, 15m, 2x, 1R
NUM = (r"(?<![A-Za-z0-9\[])[-+\u2212]?\$?\d+(?:,\d{3})*(?:\.\d+)?(?:%|bp|(?:st|nd|rd|th)(?![A-Za-z])|[kKMBxR](?![A-Za-z])|[mhdw](?![A-Za-z]))?(?![\w\]])")
TICKER = r"\b(?:BTCUSDT|ETHUSDT|XAUUSD|XAGUSD|USDJPY|BRENT|BTC|ETH|WTI|SPX)\b"
# dates and weekdays are values too ("Wed 09 Dec", "26 Nov 2026", "Oct 2020", "Friday"): written the Chinese way by value()
_MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_WD = {"Mon": "\u4e00", "Tue": "\u4e8c", "Wed": "\u4e09", "Thu": "\u56db", "Fri": "\u4e94", "Sat": "\u516d", "Sun": "\u65e5"}
_M = "(?:%s)" % "|".join(_MON)
DATE = (r"\b(?:(?:%s) )?\d{1,2} %s(?: \d{4})?\b|\b%s \d{4}\b|\b%s \d{1,2}\b(?!:)|\b(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b"
        % ("|".join(_WD), _M, _M, _M))
MODEL_ID = r"\bm\d_\d{8}T\d{6}Z\b"                    # the RL agents' model names (a new one each day)
TOKEN = re.compile(MODEL_ID + "|" + DATE + "|" + NUM + "|" + TICKER)
MARK = re.compile(r"\[\[(\d+)\]\]")
# the pages show the model's old name as the brand (the Mind 15 page replaces it in page.json's text before reading it):
# the map's keys are written the same way, so they match what the page holds, and the banned word never reaches the map
OLD_NAME = re.compile("kro" + "nos", re.I)
BRAND = "AlphaPrediction AI"


# ---------------------------------------------------------------- what gets translated

def wants(s):
    """True for a string a reader sees as English words (not a date, link, code or number)."""
    if not isinstance(s, str):
        return False
    t = s.strip()
    if len(t) < 2 or not WORD.search(t) or ISO.match(t) or URLISH.match(t) or IDENT.match(t):
        return False
    return bool(LOWER_WORD.search(t)) or bool(CAPS_WORD.search(t)) or len(WORD.findall(t)) >= 2 and not re.fullmatch(r"[A-Z0-9/=.&_\-+ ]+", t) \
        or bool(re.fullmatch(r"[A-Z][a-z]+", t))


def collect(doc):
    """Every string worth translating in a parsed JSON document (a set)."""
    out = set()

    def walk(x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                if str(k).lower() not in SKIP_KEYS:
                    walk(v, str(k).lower())
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif wants(x):
            out.add(OLD_NAME.sub(BRAND, x))
    walk(doc)
    return out


def pieces(s):
    """[(piece or separator, is_separator)] for one string."""
    return [(p, i % 2 == 1) for i, p in enumerate(SEP.split(s)) if p != ""]      # (split keeps the separators at odd places)


def mask(piece):
    """(pattern, values): the piece with each number and ticker replaced by [[i]]."""
    nums = []

    def sub(m):
        nums.append(m.group(0))
        return "[[%d]]" % (len(nums) - 1)
    return TOKEN.sub(sub, piece), nums


def core_of(piece):
    """(lead, core, dot, trail): the piece without its outer spaces and its final full stop."""
    core = piece.strip()
    lead, trail = piece[:len(piece) - len(piece.lstrip())], piece[len(piece.rstrip()):]
    dot = core.endswith(".") and not core.endswith("..") and len(core) > 1
    return lead, (core[:-1] if dot else core), dot, trail


ORDINAL = re.compile(r"^(\d+)(?:st|nd|rd|th)$")      # "87th" is shown as 87 in Chinese


DATE_ONE = re.compile(DATE)


def value(v, lang=None):
    """One masked value as the Chinese text shows it: 87th -> 87, "Wed 09 Dec" -> 12 月 9 日週三; others unchanged."""
    if lang is None:
        return v
    if not DATE_ONE.fullmatch(v):
        return ORDINAL.sub(r"\1", v)
    week = "\u9031" if lang == "zh-TW" else "\u5468"
    if v.endswith("day"):
        return week + _WD[v[:3]]
    wd, day, mon, year = "", "", "", ""
    for x in v.split():
        if x in _WD:
            wd = week + _WD[x]
        elif x in _MON:
            mon = "%d \u6708" % (_MON.index(x) + 1)
        elif len(x) == 4:
            year = x + " \u5e74 "
        else:
            day = " %d \u65e5" % int(x)
    return year + mon + day + wd


def unmask(pattern, nums, lang=None):
    return MARK.sub(lambda m: value(nums[int(m.group(1))], lang) if int(m.group(1)) < len(nums) else m.group(0), pattern)


PAPER_BOOK = {"zh-TW": "模擬帳本", "zh-CN": "模拟账本"}


def good(en, zh, lang=None):
    """A translation is kept only when it keeps every mark once, is not empty, has Chinese in it (or equals the
    English for a name), and has no banned word. Book money (review of 28 Nov, H3): the Mind 15 page scales "N USD",
    "$N paper book" and "$Nk" by 15, so "USD" must stay as often as in the English, and each "$[[n]] paper book" must
    come back as "$[[n]] 模擬帳本" (zh-TW) / "$[[n]] 模拟账本" (zh-CN)."""
    if not isinstance(zh, str) or not zh.strip():
        return False
    if sorted(MARK.findall(en)) != sorted(MARK.findall(zh)):
        return False
    if en.count("USD") != zh.count("USD"):
        return False
    pb = re.findall(r"\$(\[\[\d+\]\]) paper book", en)
    if pb and lang in PAPER_BOOK:
        if sorted(re.findall(r"\$(\[\[\d+\]\])\s?" + PAPER_BOOK[lang], zh)) != sorted(pb):
            return False
    low = zh.lower()
    if any(b in low for b in BANNED):
        return False
    return bool(re.search(r"[\u3400-\u9fff]", zh)) or zh.strip() == en.strip()


# ---------------------------------------------------------------- files

def load_phrases(path=None):
    """The phrase book's {pattern: {"zh-TW": ..., "zh-CN": ...}}; {} when it cannot be read."""
    try:
        with open(path or PHRASES, encoding="utf-8") as f:
            d = json.load(f)
        return d["t"] if isinstance(d, dict) and isinstance(d.get("t"), dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, doc):
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".zh.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ---------------------------------------------------------------- maps

def _one(core, t, lang):
    """The Chinese of one piece: the whole piece from the book, else its comma / colon parts, else None."""
    pat, nums = mask(core)
    hit = t.get(pat)
    if isinstance(hit, dict) and hit.get(lang):
        return unmask(hit[lang], nums, lang)
    if core.endswith(")") and core.count(")") > core.count("("):      # a part that only closes a bracket
        z = _one(core[:-1], t, lang)
        return None if z is None else z + "\uff09"
    if not wants(core) or re.fullmatch(r"[\W\d]*(?:\[\[\d+\]\][\W\d]*)*", pat):     # only values, codes or names
        return unmask(pat, nums, lang) if "[[" in pat else core
    for cut in (FINE, STACKED, FINER) if "levels stacked" in core else (FINE, FINER):
        parts = cut.split(core)
        if len(parts) < 2:
            continue
        out = [SEP_OUT[x] if i % 2 else _one(x, t, lang) if x else x for i, x in enumerate(parts)]
        return None if None in out else "".join(out)
    return None


def translate(s, t, lang):
    """The Chinese for one whole string, or None when any piece is missing."""
    out = []
    for p, is_sep in pieces(s):
        if is_sep:
            out.append(SEP_OUT.get(p, p))
            continue
        lead, core, dot, trail = core_of(p)
        z = _one(core, t, lang) if core else core
        if z is None:
            return None
        out.append(lead + z + ("\u3002" if dot else "") + trail)
    return "".join(out)


def patterns_of(strings, fine=False):
    """The patterns of the strings' pieces (fine: cut at commas and colons too)."""
    want = set()
    for s in strings:
        for p, is_sep in pieces(s):
            core = core_of(p)[1]
            if is_sep or not core:
                continue
            for i, x in enumerate(FINE.split(core) if fine else [core]):
                if (not fine or i % 2 == 0) and x and wants(x):
                    want.add(mask(x)[0])
    return want


def build_map(doc, t, source_md5=""):
    strings = collect(doc)
    m = {"schema": 1, "generated_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "source_md5": source_md5, "strings": len(strings)}
    for lang in LANGS:
        m[lang] = {}
        for s in sorted(strings):
            z = translate(s, t, lang)
            if z is not None:
                m[lang][s] = z
    m["translated"] = len(m[LANGS[0]])
    lost = [s for s in strings if s not in m[LANGS[0]]]
    return m, sorted(p for p in patterns_of(lost, fine=True) if p not in t)


def zh_path(path):
    root, ext = os.path.splitext(path)
    return root + ".zh" + (ext or ".json")


def run_file(src, out=None, t=None, phrases=None):
    """Write one data file's map. -> (translated, total, [patterns the book lacks]) or None when it cannot be read."""
    try:
        with open(src, "rb") as f:
            raw = f.read()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return None
    m, missing = build_map(doc, load_phrases(phrases) if t is None else t, hashlib.md5(raw).hexdigest())
    write_json(out or zh_path(src), m)
    return m["translated"], m["strings"], missing


def main(argv=None):
    ap = argparse.ArgumentParser(description="write the Chinese map (X.zh.json) for a data file from the phrase book")
    ap.add_argument("cmd", choices=["file"])
    ap.add_argument("src")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--phrases", default=PHRASES)
    a = ap.parse_args(argv)
    t0 = time.time()
    r = run_file(a.src, a.out, phrases=a.phrases)
    if r is None:
        print("zh: could not read %s" % a.src)
        return 1
    print("zh: %s: %d of %d strings in Chinese, %d patterns not in the book (%.1fs)" % (os.path.basename(a.src), r[0], r[1], len(r[2]), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
