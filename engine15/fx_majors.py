# -*- coding: utf-8 -*-
"""fx_majors -- H167 and H168: six FX majors as paper books of their own, and their regime card. PAPER ONLY. NOT passed.

Why (research/HYPOTHESES.md H167, H168; owner, 10 Dec 2026: "Yes. But put it up at the page also"; "For the fx pairs.
Identify what regime they are at. Can minds15 have the decision cards that give core scoring on the regime and it is
correct"). History already said these books lose (H166: all six down 53% to 77%, 2020 to 2026). They run forward on
paper because the owner asked for them; nothing here is a proven edge and nothing here reaches a member.

    py -3 -m engine15 fx-seed [--rebuild-bars] [--force]   once, by hand: bars, training rows, the first fits (minutes)
    py -3 -m engine15 fx-step [--no-fetch] [--now]         one step: new bars -> think -> books -> card -> file
    py -3 -m engine15 fx-status                            what the state files hold (reads only)

OUTSIDE THE MARKET GROUPS. EURUSD, GBPUSD, AUDUSD, USDCAD, USDCHF, NZDUSD are in no entry of CFG["universes"]: the
live step never sees them, so they cannot appear in page.json's markets, setups.json, the signals, the vault feed,
the members' view or the main scoreboard row (tests/test_fx_majors.py). This module runs as a process of its own
(tools/server/units/mind15-fx.timer, about five minutes after each close, nice 19, one thread) and writes only:
    data/fx_majors/<pair>_15m.csv        the six pairs' bars (Dukascopy history, Yahoo's 15m on top; extdata's rules)
    data/fx_majors/brain.npz, lat_*.f64  what the thinking carries from step to step (below)
    data/fx_majors_state.json            the books, the regime calls and their grades (atomic)
    out/live/fx_trades_<PAIR>.csv        closed trades, the shadow books' columns
    out/live/fx_majors.json (+ .zh.json) the file the page reads; a copy in MIND15_SETUPS_WEB_DIR when that is set
It patches extdata.MARKETS, data.path_for and data.load IN ITS OWN PROCESS ONLY (`patched`, `window`), as
research/h166_fx_majors.py did; no engine file is changed and the live engine's process never loads this module.

THE BOOKS (H167). One $10,000 book a pair, `backtest.run_book` called as H166 called it on
`live.asset_cfg("USDJPY")` (cost 0.0001 a side, stop to entry and half out at Target 1, the rest at Target 2, no
total-risk cap), resumed from the book's own record (twin_main.TwinBook does the bookkeeping). Flat at the last closed
bar of the first step. Closed bars only: a decision at bar i's close fills at bar i+1's open, and a bar that is not
stored makes no trade.

THE THINKING is the engine's own code (evidence.build, model.fit_softmax / predict / losses / cap_shares / mix,
labels.triple_barrier) on one group of the six with the fx group's voting cards, as H166, carried forward bar by bar
instead of recomputed (the box is a burstable t2.xlarge; the whole history costs about 90 s a step, this about 20):
  * READINGS of a row are computed from the bars since a window start on a fixed 90-day grid, so that a row sees 800
    to 890 days of bars (`anchor_ms`; before March 2021, from the first stored bar). Training rows and live rows use
    the same rule. The weekly trend score and a few long-memory readings differ from a full-history group's.
  * VOICES are refitted every CFG["refit_every"] sessions on a grid counted from the first session of 2020, on every
    graded training row since 2020 (one every CFG["train_step"] sessions, kept on disk: lat_X_<PAIR>.f64), warm from
    the last fit: model.walk_forward's loop, one refit at a time.
  * TRUST is model.trust_path's recursion carried forward (the discounted loss per voice, `S`); a call's loss counts
    from the bar its grade arrives. It starts even CFG["fx_majors"]["learn_days"] days before the seed.
  * ODDS are backtest.prepare's mixing (voting cards, the cap, silent cards, the cap, model.mix).
tests/test_fx_majors.py walks the same rows in one piece and in many and compares, and cuts the future off.

THE REGIME CARD (H168; engine15/fx_regime.py holds the rule). One call per closed daily bar and pair: trend up / down
/ range, volatility high / low, a 0-100 core score. Each call is written once, from what its bar's close knew, and
graded when 20 more daily bars have closed. The file shows the label, the score, since when, and correct % with the
number of graded calls beside both baselines.
"""
import contextlib
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

from . import data, fx_regime
from .config import CFG, DATA_DIR, OUT_DIR, ROOT, voting_for
from .twin_main import TwinBook

K = CFG["fx_majors"]
PAIRS = tuple(K["pairs"])
YAHOO = dict(K["yahoo"])
RULES_OF = K["rules_of"]
GROUP = "fxmaj"                         # H166's name for the group of six (never a key of CFG["universes"])
PAGE_GROUP, CLASS = "fx", "FX"          # where the page files them: under FX, beside USDJPY
NAME = "fx_main"                        # the book's name in the state and in the log
HYPOTHESIS = "H167"
LABEL = "NOT passed, paper only"
SCHEMA = 1
START_EQUITY = 10000.0
DAY_MS = 86400000
BAR_MS = int(CFG["bar_ms"])
FIRST_MS = int(pd.Timestamp(K["first_bar"], tz="UTC").value // 10**6)
TAIL = 240                              # sessions of calls kept for grades still to arrive (horizon 96 and a margin)
VERDICT_DATE = "2027-06-10"             # H167, H168: the fixed date of the first read
MIN_TRADES = 30                         # H167: nothing is read before this many closed trades of a pair
FORWARD_CALLS = 360                     # H168: graded calls, pooled, before the forward read

BARS_DIR = os.path.join(DATA_DIR, "fx_majors")
STATE_PATH = os.path.join(DATA_DIR, "fx_majors_state.json")
LOCK_PATH = os.path.join(DATA_DIR, "fx_majors.lock")
LIVE_DIR = os.path.join(OUT_DIR, "live")
OUT_NAME = "fx_majors.json"
TRADES_NAME = "fx_trades_%s.csv"
H168_RESULT = os.path.join(ROOT, "research", "out", "h168_fx_regime", "results.json")
WEB_ENV = "MIND15_SETUPS_WEB_DIR"       # the folder the site serves (setups.py, zh_live.py): unset = no web copy
WEB_MODE = 0o644
STORE_ENV = "MIND15_FX_STORE"           # the Dukascopy store of the six pairs (fx-seed only)
STORE_DEFAULT = r"C:\tmp\kronos\data\markets_fx" if os.name == "nt" else "/data/kronos/data/markets_fx"
BUSY_LEAD_S, BUSY_MAX_S, BUSY_WAIT_S = 60, 840, 150    # the main step: when it counts as running, how long to wait
LOCK_STALE_S = 1800
HARD_TIMEOUT_S = 420                    # fx-step gives up after this (SIGALRM where there is one; the unit has its own)

NOTE = ("Paper only, NOT passed. Six FX majors on the main rule under USDJPY's settings (H167) and their regime card "
        "(H168). Not a signal, not on the Setups page, not in the vault feed.")
HISTORY_NOTE = "History (H166, 2020 to 2026): all six pairs lost 53% to 77% under this rule."


# =====================================================================================
# this process only: the six pairs as markets of extdata / data
# =====================================================================================
@contextlib.contextmanager
def patched(bars_dir=None, store=None):
    """Inside: extdata knows the six pairs (FX hours, Yahoo symbols) and data.path_for sends them to `bars_dir`.
    Everything is put back on the way out. Nothing on disk and no other process is touched."""
    from . import extdata
    bars_dir = bars_dir or BARS_DIR
    old_path, old_duka = data.path_for, extdata.DUKA_DIR
    added = [p for p in PAIRS if p not in extdata.MARKETS]

    def path_for(asset):
        if asset in PAIRS:
            return os.path.join(bars_dir, "%s_15m.csv" % asset.lower())
        return old_path(asset)
    for p in added:
        extdata.MARKETS[p] = {"name": p, "yahoo": YAHOO[p], "session": "fx", "decimals": 5}
    data.path_for = path_for
    if store:
        extdata.DUKA_DIR = store
    try:
        yield
    finally:
        data.path_for, extdata.DUKA_DIR = old_path, old_duka
        for p in added:
            extdata.MARKETS.pop(p, None)


@contextlib.contextmanager
def window(frames):
    """Inside: data.load(pair) gives `frames[pair]` (a copy), so the reading modules that reload a market's bars
    (engine15/sources/*.py) read the same window evidence.build was handed."""
    old = data.load

    def load(asset, path=None):
        if path is None and asset in frames:
            return frames[asset].copy()
        return old(asset, path)
    data.load = load
    try:
        yield
    finally:
        data.load = old


def anchor_ms(t_ms, first_ms=None):
    """The start of the window a row at t_ms is read from: the latest point of the 90-day grid (counted from the
    first stored day) that leaves the row at least window_days of bars; the first stored day itself before that."""
    first_ms = FIRST_MS if first_ms is None else int(first_ms)
    grid, w = int(K["window_grid_days"]) * DAY_MS, int(K["window_days"]) * DAY_MS
    k = (int(t_ms) - w - first_ms) // grid
    return first_ms if k < 0 else first_ms + int(k) * grid


def common_index(bars):
    common = None
    for p in PAIRS:
        common = bars[p].index if common is None else common.intersection(bars[p].index)
    return common


def load_bars(bars_dir=None):
    """The six pairs' stored bars -> {pair: frame}; raises FileNotFoundError when one is missing (run fx-seed)."""
    bars_dir = bars_dir or BARS_DIR
    return dict((p, data.load(p, os.path.join(bars_dir, "%s_15m.csv" % p.lower()))) for p in PAIRS)


def group_cfg(cfg=None):
    """CFG as the group of six reads it: its assets, the fx group's voting cards (H166)."""
    return dict(cfg or CFG, assets=PAIRS, voting=voting_for(K["voting_group"], cfg or CFG))


# =====================================================================================
# readings
# =====================================================================================
def readings(bars, common, rows):
    """The readings of the rows `rows` (sorted positions on `common`, all under ONE window start): evidence.build on
    the bars from that start to the last of the rows. -> {pair: (evidence frame, X, ready)} for exactly those rows."""
    from . import evidence, livefeeds
    rows = np.asarray(rows, dtype=np.int64)
    cms = data.to_ms(common)
    a_ms = anchor_ms(cms[rows[0]])
    if anchor_ms(cms[rows[-1]]) != a_ms:
        raise ValueError("rows under two window starts")
    start, end = pd.Timestamp(a_ms, unit="ms", tz="UTC"), common[rows[-1]]
    win = dict((p, bars[p][(bars[p].index >= start) & (bars[p].index <= end)]) for p in PAIRS)
    off = int(np.searchsorted(cms, a_ms, side="left"))
    lv = dict((p, pd.DataFrame(columns=livefeeds.LIVE_RAW)) for p in PAIRS)     # no live reads exist for these pairs
    with window(win):
        ev = evidence.build(win, dict((p, None) for p in PAIRS), lv, rows=rows - off)
    out = {}
    for p in PAIRS:
        if len(ev[p]) != len(rows) or ev[p].index[-1] != end:
            raise RuntimeError("%s: the window's rows do not line up with the group's index" % p)
        X, ready = evidence.matrix(ev[p])
        out[p] = (ev[p], X, ready)
    return out


def anchor_groups(cms, rows):
    """`rows` (sorted) cut into runs that share a window start. -> [array of rows]"""
    rows = np.asarray(rows, dtype=np.int64)
    if not len(rows):
        return []
    a = np.array([anchor_ms(cms[r]) for r in rows])
    cuts = np.flatnonzero(np.diff(a) != 0) + 1
    return np.split(rows, cuts)


# =====================================================================================
# the brain: what the thinking carries from step to step
# =====================================================================================
def signature(cfg=None):
    """A hash of everything a stored fit or training row depends on: the features and voices, the learning constants,
    the window rule, the pairs. A brain with another signature is refused (seed again: `fx-seed --force`)."""
    from . import model, evidence
    cfg = group_cfg(cfg)
    keys = ("horizon", "refit_every", "train_days", "train_step", "min_train_rows", "l2", "even_prior", "barrier_atr",
            "train_floor", "trust_eta", "trust_halflife", "trust_floor", "trust_cap", "voting")
    s = json.dumps([list(PAIRS), list(evidence.FEATURES), list(model.VOICE_NAMES),
                    dict((k, cfg.get(k)) for k in keys), dict((k, K[k]) for k in ("first_bar", "window_days",
                                                                                  "window_grid_days"))],
                   sort_keys=True, default=str)
    return hashlib.sha256(s.encode()).hexdigest()[:24]


class Brain(object):
    """n_done sessions of the group's index are thought through. Kept: the last fit's raw weights (W), the session it
    was made at (s_fit), the discounted loss per voice (S), the last TAIL sessions' calls and 1h ATR per pair (grades
    still to arrive), and the training rows (their sessions, ready flags, ATR; X in lat_X_<PAIR>.f64)."""

    def __init__(self, folder=None):
        self.folder = folder or BARS_DIR
        self.sig, self.floor_ms, self.n_done, self.last_ms, self.s_fit = None, None, 0, None, -1
        self.W, self.S = None, None
        self.tail_ms = np.zeros(0, dtype=np.int64)
        self.tail_probs, self.tail_atr = {}, {}
        self.lat_ms = np.zeros(0, dtype=np.int64)
        self.lat_ready, self.lat_atr = {}, {}
        self.pending = []                                        # training rows not on disk yet: (ms, {pair: (x, ready, atr)})
        self.fits = 0

    # ---- files
    def _npz(self):
        return os.path.join(self.folder, "brain.npz")

    def _xfile(self, p):
        return os.path.join(self.folder, "lat_X_%s.f64" % p)

    def exists(self):
        return os.path.exists(self._npz())

    def load(self):
        from . import model
        with np.load(self._npz(), allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            self.sig, self.floor_ms, self.n_done = meta["sig"], int(meta["floor_ms"]), int(meta["n_done"])
            self.last_ms, self.s_fit, self.fits = meta["last_ms"], int(meta["s_fit"]), int(meta.get("fits", 0))
            self.S = z["S"].astype(float)
            self.W = dict((v, z["W_" + v]) for v in model.VOICE_NAMES) if meta["has_W"] else None
            self.tail_ms = z["tail_ms"].astype(np.int64)
            self.lat_ms = z["lat_ms"].astype(np.int64)
            for p in PAIRS:
                self.tail_probs[p], self.tail_atr[p] = z["tp_" + p], z["ta_" + p]
                self.lat_ready[p], self.lat_atr[p] = z["lr_" + p].astype(bool), z["la_" + p]
        self.pending = []
        return self

    def save(self):
        """Training rows first (appended to the X files), then brain.npz atomically. A crash in between leaves X files
        longer than the index: the extra rows are cut off again at the next append."""
        os.makedirs(self.folder, exist_ok=True)
        if self.pending:
            nf = None
            for p in PAIRS:
                rows = np.stack([np.asarray(r[1][p][0], dtype=np.float64) for r in self.pending])
                nf = rows.shape[1]
                path = self._xfile(p)
                want = len(self.lat_ms) * nf * 8
                have = os.path.getsize(path) if os.path.exists(path) else 0
                if have < want:
                    raise RuntimeError("%s: the training-row file is shorter than its index (seed again)" % p)
                with open(path, "r+b" if have else "wb") as fh:
                    fh.truncate(want)
                    fh.seek(want)
                    fh.write(rows.tobytes())
                self.lat_ready[p] = np.concatenate([self.lat_ready[p], [bool(r[1][p][1]) for r in self.pending]])
                self.lat_atr[p] = np.concatenate([self.lat_atr[p], [float(r[1][p][2]) for r in self.pending]])
            self.lat_ms = np.concatenate([self.lat_ms, np.array([r[0] for r in self.pending], dtype=np.int64)])
            self.pending = []
        arrs = {"S": np.asarray(self.S, dtype=float), "tail_ms": self.tail_ms, "lat_ms": self.lat_ms,
                "meta": np.array(json.dumps({"sig": self.sig, "floor_ms": self.floor_ms, "n_done": self.n_done,
                                             "last_ms": self.last_ms, "s_fit": self.s_fit, "fits": self.fits,
                                             "has_W": self.W is not None}))}
        if self.W is not None:
            arrs.update(("W_" + v, w) for v, w in self.W.items())
        for p in PAIRS:
            arrs.update({"tp_" + p: self.tail_probs[p], "ta_" + p: self.tail_atr[p],
                         "lr_" + p: self.lat_ready[p], "la_" + p: self.lat_atr[p]})
        tmp = self._npz() + ".tmp.npz"
        np.savez(tmp, **arrs)
        os.replace(tmp, self._npz())

    def lattice_X(self, p, n_features, upto):
        """The first `upto` training rows of a pair -> (upto, features), disk rows then the ones still in memory."""
        on_disk = len(self.lat_ms)
        k = min(upto, on_disk)
        X = np.fromfile(self._xfile(p), dtype=np.float64, count=k * n_features).reshape(k, n_features) if k else \
            np.zeros((0, n_features))
        if upto > on_disk:
            X = np.concatenate([X, np.stack([np.asarray(r[1][p][0], dtype=np.float64)
                                             for r in self.pending[:upto - on_disk]])])
        return X

    def lattice(self, p):
        """(sessions ms, ready, atr) of every training row of a pair, disk then memory."""
        ms = np.concatenate([self.lat_ms, np.array([r[0] for r in self.pending], dtype=np.int64)])
        rd = np.concatenate([self.lat_ready[p], np.array([bool(r[1][p][1]) for r in self.pending], dtype=bool)])
        at = np.concatenate([self.lat_atr[p], np.array([float(r[1][p][2]) for r in self.pending], dtype=float)])
        return ms, rd, at


def new_brain(common, cfg, folder=None):
    """An empty brain on this timeline: no fit, even trust, no training rows."""
    from . import model
    b = Brain(folder)
    b.sig = signature(cfg)
    b.floor_ms = int(pd.Timestamp(cfg.get("train_floor", cfg["birth"]), tz="UTC").value // 10**6)
    b.S = np.zeros(len(model.VOICE_NAMES))
    for p in PAIRS:
        b.tail_probs[p] = np.zeros((0, len(model.VOICE_NAMES), 3))
        b.tail_atr[p] = np.zeros(0)
        b.lat_ready[p] = np.zeros(0, dtype=bool)
        b.lat_atr[p] = np.zeros(0)
    return b


def _px(bars, common, lo, hi):
    out = {}
    for p in PAIRS:
        b = bars[p].loc[common[lo:hi]]
        out[p] = dict((k, b[k].values.astype(float)) for k in ("open", "high", "low", "close"))
    return out


def check_timeline(brain, common, cfg=None):
    """The stored sessions must still be where they were: the group's index only ever grows at its end."""
    cms = data.to_ms(common)
    if brain.n_done > len(cms):
        raise RuntimeError("the group's index is shorter than the brain's record (bars lost?): seed again")
    if brain.n_done and int(cms[brain.n_done - 1]) != int(brain.last_ms):
        raise RuntimeError("the group's index changed under the brain (session %d is not %s): seed again"
                           % (brain.n_done - 1, brain.last_ms))
    floor = int(np.searchsorted(cms, brain.floor_ms, side="left"))
    ms, _rd, _at = brain.lattice(PAIRS[0])
    if len(ms):
        step = int((cfg or CFG)["train_step"])
        rows = floor + step * np.arange(len(ms))
        if rows[-1] >= len(cms) or not np.array_equal(cms[rows], ms):
            raise RuntimeError("the training rows are no longer on the group's index: seed again")
    return cms, floor


def _grades(o, h, l, unit, H):
    """labels.triple_barrier on a stretch of any length (it needs more than `horizon` bars: a shorter stretch is led
    by empty bars, which grade nothing and change no later grade)."""
    from . import labels
    pad = H + 1 - len(o)
    if pad <= 0:
        return labels.triple_barrier(o, h, l, unit, H)
    e = np.full(pad, np.nan)
    y, res = labels.triple_barrier(np.concatenate([e, o]), np.concatenate([e, h]), np.concatenate([e, l]),
                                   np.concatenate([e, unit]), H)
    return y[pad:], res[pad:]


def refit(brain, bars, common, s, floor, cfg, log=None):
    """model.walk_forward's refit at session s: every voice on the graded training rows up to s - horizon, all pairs
    pooled, warm from the last fit. -> True when a fit was made (too few rows: the last fit stays)."""
    from . import evidence, labels, model
    H, step = int(cfg["horizon"]), int(cfg["train_step"])
    span = int(cfg["train_days"]) * 96
    lo_row = max(floor, s - H - span + 1)
    n_lat_all = len(brain.lattice(PAIRS[0])[0])
    lat_rows = floor + step * np.arange(n_lat_all)
    use = np.flatnonzero((lat_rows >= lo_row) & (lat_rows <= s - H))
    if not len(use):
        return False
    upto = int(use[-1]) + 1
    nf = len(evidence.FEATURES)
    px = _px(bars, common, 0, len(common))
    Xs, ys = [], []
    for p in PAIRS:
        _ms, rd, at = brain.lattice(p)
        unit = np.full(len(common), np.nan)
        unit[lat_rows[:upto]] = float(cfg["barrier_atr"]) * at[:upto]
        y, _res = labels.triple_barrier(px[p]["open"][:s + 1], px[p]["high"][:s + 1], px[p]["low"][:s + 1],
                                        unit[:s + 1], H)        # bars up to s only: a grade known by the close of s
        rows = lat_rows[use]
        ok = rd[use] & (y[rows] >= 0)
        X = brain.lattice_X(p, nf, upto)
        Xs.append(X[use[ok]])
        ys.append(y[rows[ok]])
        del X
    Xtr, ytr = np.concatenate(Xs), np.concatenate(ys)
    del Xs, ys
    if len(ytr) < cfg["min_train_rows"]:
        return False
    warm = brain.W or {}
    W = {}
    for v in model.VOICES:
        W[v] = model.fit_softmax(Xtr[:, model._COLS[v]], ytr, cfg["l2"], warm.get(v))
    brain.W, brain.s_fit, brain.fits = W, int(s), brain.fits + 1
    if log:
        log("fx majors: voices refitted at session %d (%s) on %d graded rows" % (s, common[s], len(ytr)))
    return True


def think(brain, bars, common, hi, cfg, log=None, keep_ev=True):
    """Think the sessions brain.n_done .. hi-1 through: readings, refits on their grid, calls, trust, odds.
    -> (lo, odds {pair: (hi - lo, 3)}, ev {pair: frame of rows lo-1 .. hi-1} or None, timing dict).
    The brain is changed in memory only; `Brain.save` writes it."""
    from . import labels, model
    tm = {}
    t0 = time.perf_counter()
    cms, floor = check_timeline(brain, common, cfg)
    lo = int(brain.n_done)
    if int(cfg["refit_every"]) % int(cfg["train_step"]):
        raise ValueError("refit_every must be a multiple of train_step (the refit grid sits on the training rows)")
    if hi <= lo:
        return lo, dict((p, np.zeros((0, 3))) for p in PAIRS), None, tm
    H, every, step = int(cfg["horizon"]), int(cfg["refit_every"]), int(cfg["train_step"])
    V = len(model.VOICE_NAMES)
    r0 = max(lo - 1, 0)                                           # one session back: the fill of bar lo reads its close
    Xn = dict((p, []) for p in PAIRS)
    rdn = dict((p, []) for p in PAIRS)
    evn = dict((p, []) for p in PAIRS)
    for rows in anchor_groups(cms, np.arange(r0, hi)):            # 1. readings, one evidence.build per window start
        got = readings(bars, common, rows)
        for p in PAIRS:
            ev, X, rd = got[p]
            Xn[p].append(X)
            rdn[p].append(rd)
            evn[p].append(ev if keep_ev else ev[["atr1h"]])
        del got
    Xn = dict((p, np.concatenate(v)) for p, v in Xn.items())
    rdn = dict((p, np.concatenate(v)) for p, v in rdn.items())
    evn = dict((p, pd.concat(v)) for p, v in evn.items())
    atr_new = dict((p, evn[p]["atr1h"].values.astype(float)) for p in PAIRS)
    tm["readings"] = time.perf_counter() - t0
    t1 = time.perf_counter()
    for s in range(lo, hi):                                       # the new training rows (memory until save)
        if s >= floor and (s - floor) % step == 0:
            brain.pending.append((int(cms[s]), dict((p, (Xn[p][s - r0], bool(rdn[p][s - r0]), atr_new[p][s - r0]))
                                                    for p in PAIRS)))
    # 2. grades: the kept calls (tail) and the new ones on one stretch of sessions s0 .. hi-1
    T = len(brain.tail_ms)
    s0 = lo - T
    if T and not np.array_equal(cms[s0:lo], brain.tail_ms):
        raise RuntimeError("the kept calls are no longer on the group's index: seed again")
    px = _px(bars, common, s0, hi)
    P, y, res = {}, {}, {}
    for p in PAIRS:
        P[p] = np.concatenate([brain.tail_probs[p], np.full((hi - lo, V, 3), np.nan)])
        atr = np.concatenate([brain.tail_atr[p], atr_new[p][lo - r0:]])
        y[p], res[p] = _grades(px[p]["open"], px[p]["high"], px[p]["low"], float(cfg["barrier_atr"]) * atr, H)
    arrive = {}
    for p in PAIRS:                                               # session a grade arrives at -> the calls it grades
        idx = np.flatnonzero(y[p] > 0)
        for i, t in zip(idx, idx + res[p][idx]):
            if t + s0 >= lo:
                arrive.setdefault(int(t + s0), []).append((p, int(i)))
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES]) if cfg.get("voting") else None
    decay = 0.5 ** (1.0 / cfg["trust_halflife"])
    eta, tfloor, cap = cfg["trust_eta"], cfg["trust_floor"], cfg.get("trust_cap")
    odds = dict((p, np.full((hi - lo, 3), np.nan)) for p in PAIRS)
    S = np.asarray(brain.S, dtype=float).copy()
    tm["refits"] = 0.0
    s = lo
    while s < hi:                                                 # 3. week by week: (refit,) calls, trust, odds
        if s >= floor and (s - floor) % every == 0:
            tr = time.perf_counter()
            refit(brain, bars, common, s, floor, cfg, log=log)
            tm["refits"] += time.perf_counter() - tr
        nxt = hi if s < floor else min(hi, s + every - ((s - floor) % every))
        k0, k1 = s - r0, nxt - r0
        if brain.W is not None:
            for vi, v in enumerate(model.VOICES):
                W = brain.W[v]
                if cfg.get("even_prior"):                         # no standing lean: up and down start level
                    W = W.copy()
                    W[:, 0] = W[:, 0].mean()
                for p in PAIRS:
                    pr = model.predict(W, Xn[p][k0:k1][:, model._COLS[v]])
                    pr[~rdn[p][k0:k1]] = np.nan
                    P[p][s - s0:nxt - s0, vi] = pr
        trust = np.empty((nxt - s, V))
        for t in range(s, nxt):                                   # model.trust_path, one session at a time
            add = np.zeros(V)
            for p, i in arrive.get(t, ()):
                L = model.losses(P[p][i:i + 1], y[p][i:i + 1])[0]
                if np.isfinite(L[0]):
                    add += L
            S = decay * S + add
            w = np.exp(-eta * (S - S.min()))
            w = np.maximum(w / w.sum(), tfloor)
            trust[t - s] = w / w.sum()
        if votes is not None:                                     # backtest.prepare's mixing, unchanged
            trust = trust * votes
            trust = trust / trust.sum(axis=1, keepdims=True)
        trust = model.cap_shares(trust, cap)
        for p in PAIRS:
            Xa = Xn[p][k0:k1]
            speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v]
                               else np.zeros(nxt - s, bool) for v in model.VOICE_NAMES], axis=1)
            w = trust * speaks
            tot = w.sum(axis=1, keepdims=True)
            w = np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust)
            w = model.cap_shares(w, cap)
            odds[p][s - lo:nxt - lo] = model.mix(P[p][s - s0:nxt - s0], w)
        s = nxt
    keep = min(TAIL, hi - s0)                                     # 4. what the next step needs
    brain.S = S
    brain.tail_ms = cms[hi - keep:hi].astype(np.int64)
    for p in PAIRS:
        brain.tail_probs[p] = P[p][len(P[p]) - keep:]
        atr = np.concatenate([brain.tail_atr[p], atr_new[p][lo - r0:]])
        brain.tail_atr[p] = atr[len(atr) - keep:]
    brain.n_done, brain.last_ms = int(hi), int(cms[hi - 1])
    tm["think"] = time.perf_counter() - t1 - tm["refits"]
    return lo, odds, (evn if keep_ev else None), tm


# =====================================================================================
# the books (H167)
# =====================================================================================
class FxBook(TwinBook):
    """The main book under USDJPY's live settings, as research/h166_fx_majors.py ran it, resumed from its own record.
    twin_main.TwinBook keeps the record (entry stop, R, counts, each day's end); only the call differs: every pair
    trades under RULES_OF's settings and there is no total-risk cap across books (H166 had none)."""

    def settings(self, a, cfg):
        from . import live
        return live.asset_cfg(RULES_OF, cfg)

    def book_call(self, prep, a, cfg, start, n, old, books, log=None):
        from . import backtest, live
        ev, px, times = prep["ev"][a], prep["px"][a], prep["times"]
        acfg = self.settings(a, cfg)
        old = old or {}
        t1_of = t2_of = None
        if acfg.get("be_t1"):
            old = live.adopt_be_t1(old, px, times, start, half=bool(acfg.get("half_t1")), t2=bool(acfg.get("t2_exit")))
            t1_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(           # noqa: E731
                int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_1")
            if acfg.get("t2_exit"):
                t2_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(       # noqa: E731
                    int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_2")
        b = backtest.run_book(px, prep["odds"][a], ev["shock"].values, ev["tide"].values,
                              (cfg["barrier_atr"] * ev["atr1h"]).values, acfg, start, n, state=old or None,
                              bias=ev["htf_bias"].values if "htf_bias" in ev else None,
                              guard=ev["release_soon"].values if "release_soon" in ev else None,
                              t1_of=t1_of, t2_of=t2_of)
        return b, acfg


BOOK = FxBook(NAME, PAIRS, {}, HYPOTHESIS, "FX majors, main rule under USDJPY's settings (H167). " + LABEL)


def local_prep(bars, common, lo, hi, odds, ev, cfg):
    """The sessions lo-1 .. hi-1 as a small `prep` for run_book (row 0 is the session before the first new one: its
    close is read by the first new bar's fill, and no decision is made on it here)."""
    r0 = max(lo - 1, 0)
    lead = lo - r0
    return {"cfg": dict(cfg), "assets": list(PAIRS), "times": common[r0:hi], "px": _px(bars, common, r0, hi),
            "ev": ev, "odds": dict((p, np.concatenate([np.full((lead, 3), np.nan), odds[p]])) for p in PAIRS)}, lead


def advance_books(sst, prep, lead, first, cfg, log=None):
    """Advance the six books over the prep's new sessions. `first`: no book exists yet, so each starts FLAT at the
    prep's last session. Every pair must end on the prep's last session, else nothing may be saved (RuntimeError).
    -> {(NAME, pair): closed-trade frame}"""
    n = len(prep["times"])
    lo = n - 1 if first else lead
    books = (sst.get("books") or {}).get(NAME) or {}
    tms = data.to_ms(prep["times"])
    for p in PAIRS:                                               # a book must resume inside the prep, never before it
        last = ((books.get(p) or {}).get("twin") or {}).get("last_ms")
        if last is not None and int(last) < int(tms[0]):
            raise RuntimeError("%s: the book's last session is older than the sessions thought through" % p)
    closed = BOOK.advance(prep, GROUP, list(PAIRS), lo, n, sst, cfg=cfg, log=log)
    books = (sst.get("books") or {}).get(NAME) or {}
    for p in PAIRS:
        last = ((books.get(p) or {}).get("twin") or {}).get("last_ms")
        if last is None or int(last) != int(tms[-1]):
            raise RuntimeError("%s: the book did not reach the last session (nothing is saved; the next step retries)" % p)
    return closed


def journal_trades(closed, out_dir=None):
    """Append closed trades to out/live/fx_trades_<PAIR>.csv in the shadow books' columns (shadows.journal_trades)."""
    from . import shadows
    out_dir = out_dir or LIVE_DIR
    os.makedirs(out_dir, exist_ok=True)
    for (_name, p), tr in closed.items():
        rows = tr.assign(time_in=[shadows._utc(x) for x in tr.t_in_ms], time_out=[shadows._utc(x) for x in tr.t_out_ms])
        rows = rows.drop(columns=["i_in", "i_out"])
        path = os.path.join(out_dir, TRADES_NAME % p)
        rows.to_csv(path, mode="a", header=not os.path.exists(path), index=False)


def trade_stats(pair, out_dir=None):
    """The scoreboard's own read of one pair's forward trades (reports._stats and reports.by_day on the trade file,
    a trade closed in parts counted once). H167: descriptive before MIN_TRADES."""
    import csv
    from . import reports
    rows = []
    try:
        with open(os.path.join(out_dir or LIVE_DIR, TRADES_NAME % pair), encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try:
                    v = float(r.get("pnl_usd") or "nan")
                except ValueError:
                    continue
                if v == v:
                    t_in = (r.get("time_in") or "").strip()
                    rows.append(((t_in, r.get("side")) if t_in else None, v, reports._day(r.get("time_out"))))
    except OSError:
        pass
    pairs = reports.per_entry_days(rows)
    return dict(reports._stats([x for x, _d in pairs]), **reports.by_day(pairs))


# =====================================================================================
# state
# =====================================================================================
def load_state(path=None):
    path = path or STATE_PATH
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {"schema": SCHEMA, "books": {}, "regime": {}, "started_utc": None, "version": CFG["version"]}


def save_state(sst, path=None):
    path = path or STATE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(sst, fh, indent=1)
    os.replace(tmp, path)


# =====================================================================================
# the regime card (H168)
# =====================================================================================
def regime_cards(sst, bars, log=None):
    """Write the new calls, grade the ones whose 20 daily bars have closed, and -> {pair: the card for the file}.
    A pair that fails is one log line and a card that says so; the others go on."""
    out = {}
    rec_all = sst.setdefault("regime", {})
    start = sst.get("regime_start_day")
    for p in PAIRS:
        try:
            tab = fx_regime.daily_table(bars[p])
            rec = rec_all.setdefault(p, [])
            if start:
                fx_regime.new_calls(tab, rec, start)
                fx_regime.grade_calls(tab, rec)
            live = tab[tab["trend"].notna()]
            if not len(live):
                out[p] = {"regime": None, "note": "no reading yet"}
                continue
            row = live.iloc[-1]
            vol = row["vol"] if isinstance(row["vol"], str) else None
            card = {"regime": {"trend": row["trend"], "vol": vol, "score": int(row["score"]),
                               "label": "%s, %s vol" % (row["trend"], vol) if vol else row["trend"],
                               "since": fx_regime.since_of(live), "day": str(live.index[-1])[:10],
                               "engine_label": row["regime"],
                               "er": None if row["er"] != row["er"] else round(float(row["er"]), 3),
                               "vol_rank": None if row["vol_rank"] != row["vol_rank"] else round(float(row["vol_rank"]), 3)}}
            card.update(fx_regime.tally(rec))
            out[p] = card
        except Exception as e:
            (log or print)("fx majors: %s regime card failed: %r" % (p, e))
            out[p] = {"regime": None, "note": "regime card not available"}
    return out


# =====================================================================================
# the file the page reads
# =====================================================================================
def _r(v, k=5):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v, k) if v == v else None


def _utc(ms):
    return None if ms is None else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ms) / 1000.0))


def book_view(st, stats):
    """One pair's book for the file: value, the open position (or None), closed trades."""
    st = st or {}
    eq = float(st.get("eq", START_EQUITY))
    marked = float(st.get("equity_marked", eq))
    pos = int(st.get("pos") or 0)
    opened = None
    if pos:
        opened = {"side": "LONG" if pos > 0 else "SHORT", "entry": _r(st.get("entry")), "stop": _r(st.get("stop")),
                  "target_1": _r(st.get("t1")), "target_2": _r(st.get("t2")),
                  "target_1_hit": bool(st.get("t1_hit")), "quantity": _r(st.get("qty"), 2),
                  "opened_by": st.get("why_in"), "opened_utc": st.get("opened_utc")}
    s = st.get("stats") or {}
    out = {"value": round(marked, 2), "open": opened, "trades": int(s.get("n", 0)), "wins": int(s.get("wins", 0)),
           "start_usd": START_EQUITY, "realized_usd": round(eq - START_EQUITY, 2),
           "unrealized_usd": round(marked - eq, 2), "gain_pct": round((marked / START_EQUITY - 1.0) * 100.0, 2),
           "fees_usd": _r(st.get("fees"), 2)}
    if stats:
        out.update(mean_usd=stats.get("mean_usd"), range90_usd=stats.get("range90_usd"), verdict=stats.get("verdict"),
                   range90_by_day_usd=stats.get("range90_by_day_usd"), verdict_by_day=stats.get("verdict_by_day"))
    return out


def history_check():
    """H168's result on history as the research script wrote it (None before it has run)."""
    try:
        with open(H168_RESULT, encoding="utf-8") as fh:
            r = json.load(fh)
        s = r["summary"]
        return {"passes": bool(s["passes"]), "calls": s["calls"], "correct_pct": s["correct_pct"],
                "persistence_pct": s["persistence_pct"], "base_rate_pct": s["base_rate_pct"],
                "score_informative": s.get("score_informative"), "window": s.get("window")}
    except Exception:
        return None


def build_doc(sst, bars, cards, now=None, out_dir=None):
    """out/live/fx_majors.json. Self-describing; short labels (engine15/zh.py translates the strings)."""
    now = time.time() if now is None else now
    books = (sst.get("books") or {}).get(NAME) or {}
    common = common_index(bars)
    as_of_ms = int(data.to_ms(common)[-1]) + BAR_MS if len(common) else None
    rows = []
    for p in PAIRS:
        st = books.get(p) or {}
        df = bars[p]
        last_ms = int(data.to_ms(df.index)[-1]) + BAR_MS
        card = dict(cards.get(p) or {})
        row = {"pair": p, "group": PAGE_GROUP, "class": CLASS, "name": "%s/%s" % (p[:3], p[3:]),
               "price": _r(df["close"].iloc[-1]), "bar_time": _utc(last_ms - BAR_MS), "as_of": _utc(last_ms),
               "bar_age_min": int(max(0, (now * 1000 - last_ms) // 60000)),
               "regime": card.pop("regime", None),
               "call_correct_pct": card.pop("call_correct_pct", None), "calls_scored": card.pop("calls_scored", 0),
               "calls_waiting": card.pop("calls_waiting", 0),
               "baselines": {"persistence_pct": card.pop("persistence_pct", None),
                             "persistence_n": card.pop("persistence_n", 0),
                             "base_rate_pct": card.pop("base_rate_pct", None),
                             "base_rate_class": card.pop("base_rate_class", None)},
               "vol_correct_pct": card.pop("vol_correct_pct", None), "vol_scored": card.pop("vol_scored", 0),
               "book": book_view(st, trade_stats(p, out_dir) if st else None),
               "book_as_of": st.get("as_of_utc"), "label": LABEL}
        if card.get("note"):
            row["regime_note"] = card["note"]
        rows.append(row)
    graded = sum(r["calls_scored"] for r in rows)
    return {"schema": SCHEMA, "generated_utc": _utc(now * 1000), "class": CLASS, "group": PAGE_GROUP,
            "version": CFG["version"], "hypotheses": "H167 (books), H168 (regime card)",
            "note": NOTE, "history_note": HISTORY_NOTE, "label": LABEL,
            "as_of": _utc(as_of_ms), "started_utc": sst.get("started_utc"),
            "books_rule": {"rules_of": RULES_OF, "start_usd": START_EQUITY, "min_trades": MIN_TRADES,
                           "verdict_date": VERDICT_DATE},
            "regime_rule": {"horizon_days": fx_regime.HORIZON, "calls_from": sst.get("regime_start_day"),
                            "calls_scored": graded, "forward_read_at": FORWARD_CALLS, "verdict_date": VERDICT_DATE,
                            "correct_means": "the trend label equals the regime of the next 20 daily bars",
                            "history_check": history_check()},
            "fx_majors": rows}


def _atomic(path, text, mode=None):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def publish(doc, out_dir=None, log=None):
    """The file to out/live/fx_majors.json and, when MIND15_SETUPS_WEB_DIR is set, to that folder (mode 0644), both
    through a temp file and a rename, as setups.py publishes setups.json; then the Chinese map beside each
    (engine15/zh.py, when its phrase book is there). A web copy that fails is one log line and stops nothing.
    -> (local path, web path or None)"""
    say = log or (lambda *_: None)
    out_dir = out_dir or LIVE_DIR
    text = json.dumps(doc, allow_nan=False)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, OUT_NAME)
    _atomic(path, text)
    web, web_dir = None, (os.environ.get(WEB_ENV) or "").strip()
    if web_dir:
        try:
            _atomic(os.path.join(web_dir, OUT_NAME), text, mode=WEB_MODE)
            web = os.path.join(web_dir, OUT_NAME)
        except Exception as e:
            say("fx majors: web copy not written (%r)" % (e,))
    try:                                                          # the Chinese map: never stops the step
        from . import zh
        if os.path.isfile(zh.PHRASES):
            if zh.run_file(path) is not None and web_dir:
                import shutil
                zp = zh.zh_path(path)
                tmp = os.path.join(web_dir, "." + os.path.basename(zp) + ".tmp")
                shutil.copyfile(zp, tmp)
                os.chmod(tmp, WEB_MODE)
                os.replace(tmp, os.path.join(web_dir, os.path.basename(zp)))
    except Exception as e:
        say("fx majors: Chinese map not written (%r)" % (e,))
    return path, web


def page_block(out_dir=None):
    """For export.py behind CFG["fx_majors"]["page_key"] (OFF): the file's content, or None."""
    try:
        with open(os.path.join(out_dir or LIVE_DIR, OUT_NAME), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


# =====================================================================================
# bars
# =====================================================================================
def fetch_bars(now=None, log=print):
    """Append every bar Yahoo has closed since the last stored one, one request a pair (extdata.update: it never
    raises on a network failure, the stored bars stay). Nothing is asked while the FX week is shut and every pair's
    store already reaches its close. Call inside `patched`. -> {pair: new bars}"""
    from . import extdata
    now = time.time() if now is None else now
    got = {}
    for p in PAIRS:
        last = extdata._stored(p)
        if len(last):
            last_close = last.index[-1].timestamp() + 900
            if not extdata.is_open(p, pd.Timestamp(now, unit="s", tz="UTC"), feed=True) and \
                    not extdata.is_open(p, pd.Timestamp(last_close + 1, unit="s", tz="UTC")):
                got[p] = 0                                        # shut now, and shut right after the last stored bar
                continue
        _df, k = extdata.update(p, log=log)
        got[p] = int(k)
    return got


def build_bars(store=None, log=print, force=False):
    """fx-seed: a pair's history file from the Dukascopy store with Yahoo's last 60 days on top
    (extdata.build_history; one Yahoo request a pair, no retry). A file that exists is kept unless `force`."""
    from . import extdata
    out = {}
    with patched(store=store or os.environ.get(STORE_ENV) or STORE_DEFAULT):
        for p in PAIRS:
            if os.path.exists(data.path_for(p)) and not force:
                out[p] = "kept"
                continue
            os.makedirs(os.path.dirname(data.path_for(p)), exist_ok=True)
            r = extdata.build_history(p, log=log)
            out[p] = "built: %d bars, join %s, ratio %.6f" % (r["rows"], r.get("join"), r.get("splice_ratio") or float("nan"))
    return out


# =====================================================================================
# the main step's clock (read only)
# =====================================================================================
def main_step_busy(now, page_mtime, lead_s=BUSY_LEAD_S, max_s=BUSY_MAX_S, bar_s=900):
    """True while the live engine is about to step or is stepping (research/queue/runner.py's rule): from lead_s
    before a close until page.json is newer than that close, at most max_s after it. No page file: never busy."""
    if page_mtime is None:
        return False
    prev_close = (int(now) // bar_s) * bar_s
    if prev_close + bar_s - now <= lead_s:
        return True
    return page_mtime < prev_close and now - prev_close < max_s


def _page_mtime():
    try:
        return os.path.getmtime(os.path.join(LIVE_DIR, "page.json"))
    except OSError:
        return None


def wait_for_main(log=print, wait_s=BUSY_WAIT_S, sleep=time.sleep, clock=time.time):
    """-> True when the main step is not running (after waiting at most wait_s, asleep); False: skip this run."""
    until = clock() + wait_s
    while main_step_busy(clock(), _page_mtime()):
        if clock() >= until:
            return False
        sleep(5)
    return True


def _lock():
    try:
        os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        try:                                                      # a lock whose run is gone (killed at the unit's
            stale = time.time() - os.path.getmtime(LOCK_PATH) > LOCK_STALE_S   # timeout), or older than half an hour
            if not stale and os.name != "nt":
                with open(LOCK_PATH) as fh:
                    pid = int(fh.read().strip() or 0)
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    stale = True
                except OSError:
                    pass
            if stale:
                os.remove(LOCK_PATH)
                return _lock()
        except (OSError, ValueError):
            pass
        return False


def _unlock():
    try:
        os.remove(LOCK_PATH)
    except OSError:
        pass


def _polite():
    """Lowest priority and a hard stop, where the system has them (Linux); nothing on Windows."""
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass
    try:
        import signal

        def _late(*_):
            raise TimeoutError("fx-step ran past %d s" % HARD_TIMEOUT_S)
        signal.signal(signal.SIGALRM, _late)
        signal.alarm(HARD_TIMEOUT_S)
    except (AttributeError, ValueError):
        pass


# =====================================================================================
# seed and step
# =====================================================================================
def seed(log=print, force=False, rebuild_bars=False, store=None, folder=None):
    """Once, by hand: the bars (when missing), every training row since 2020 under the window rule, and the fits and
    trust of the last learn_days. No book is touched: the books start at the first step. Minutes of CPU."""
    t0 = time.time()
    folder = folder or BARS_DIR
    for p, line in build_bars(store, log=log, force=rebuild_bars).items():
        log("fx majors: %s bars %s" % (p, line))
    cfg = group_cfg()
    brain = Brain(folder)
    if brain.exists() and not force:
        log("fx majors: a brain exists already (%s); use --force to build it again" % brain._npz())
        return None
    with patched(folder):
        bars = load_bars(folder)
        common = common_index(bars)
        cms = data.to_ms(common)
        n = len(common)
        brain = new_brain(common, cfg, folder)
        for p in PAIRS:                                           # a clean start: no training-row file from before
            if os.path.exists(brain._xfile(p)):
                os.remove(brain._xfile(p))
        floor = int(np.searchsorted(cms, brain.floor_ms, side="left"))
        every, step = int(cfg["refit_every"]), int(cfg["train_step"])
        learn_from = int(np.searchsorted(cms, cms[-1] - int(K["learn_days"]) * DAY_MS, side="left"))
        s0 = floor + ((max(learn_from, floor) - floor + every - 1) // every) * every   # the first refit session
        s0 = min(s0, n)
        lat = np.arange(floor, s0, step)
        log("fx majors: %d sessions, %d training rows before session %d (%s); thinking from there"
            % (n, len(lat), s0, common[min(s0, n - 1)]))
        groups = anchor_groups(cms, lat)
        for gi, rows in enumerate(groups):                        # the training rows, one window start at a time
            got = readings(bars, common, rows)
            for j, r in enumerate(rows):
                brain.pending.append((int(cms[r]), dict((p, (got[p][1][j], bool(got[p][2][j]),
                                                              float(got[p][0]["atr1h"].values[j]))) for p in PAIRS)))
            del got
            brain.n_done, brain.last_ms = 0, None
            brain.save()
            log("fx majors: training rows %d of %d windows (%.0fs)" % (gi + 1, len(groups), time.time() - t0))
        brain.n_done = int(s0)
        brain.last_ms = int(cms[s0 - 1]) if s0 else None
        _lo, _odds, _ev, tm = think(brain, bars, common, n, cfg, log=log, keep_ev=False)
        brain.save()
    log("fx majors: seeded to %s: %d fits, %d training rows (%.0fs)" % (common[-1], brain.fits, len(brain.lat_ms),
                                                                      time.time() - t0))
    return brain


def step(log=print, fetch=True, now=None, folder=None, state_path=None, out_dir=None):
    """One step: new bars, think the new sessions through, advance the books, the regime card, the file.
    -> a dict for the log line. Raises when the brain is missing or no longer fits (seed again)."""
    t0 = time.perf_counter()
    tm = {}
    folder = folder or BARS_DIR
    cfg = group_cfg()
    with patched(folder):
        new = fetch_bars(now=now, log=log) if fetch else {}
        tm["bars"] = time.perf_counter() - t0
        bars = load_bars(folder)
        common = common_index(bars)
        brain = Brain(folder)
        if not brain.exists():
            raise RuntimeError("no brain yet: run `py -3 -m engine15 fx-seed` once")
        brain.load()
        if brain.sig != signature(cfg):
            raise RuntimeError("the readings or the learning constants changed since the seed: run fx-seed --force")
        sst = load_state(state_path)
        n = len(common)
        first = not ((sst.get("books") or {}).get(NAME))
        lo, odds, ev, tk = think(brain, bars, common, n, cfg, log=log)
        tm.update(tk)
        t1 = time.perf_counter()
        closed = {}
        if n > lo:
            prep, lead = local_prep(bars, common, lo, n, odds, ev, cfg)
            closed = advance_books(sst, prep, lead, first, cfg, log=log)
            if first:
                sst["started_utc"] = _utc(int(data.to_ms(common)[-1]) + BAR_MS)
                sst["regime_start_day"] = sst["started_utc"][:10]
        tm["books"] = time.perf_counter() - t1
        t1 = time.perf_counter()
        cards = regime_cards(sst, bars, log=log)
        tm["card"] = time.perf_counter() - t1
        if closed:
            journal_trades(closed, out_dir)
        sst["updated_utc"] = _utc((time.time() if now is None else now) * 1000)
        sst["version"] = CFG["version"]
        save_state(sst, state_path)
        if n > lo:
            brain.save()
        doc = build_doc(sst, bars, cards, now=now, out_dir=out_dir)
        path, web = publish(doc, out_dir, log=log)
    tm["total"] = time.perf_counter() - t0
    info = {"sessions": int(n - lo), "new_bars": new, "closed": sum(len(t) for t in closed.values()), "path": path,
            "web_path": web, "timing": dict((k, round(v, 2)) for k, v in tm.items()), "as_of": doc["as_of"]}
    log("fx majors: %d session(s) to %s, %d trade row(s) closed, %s; timing %s"
        % (info["sessions"], info["as_of"], info["closed"],
           ", ".join("%s %s" % (r["pair"], (r["book"]["open"] or {}).get("side", "FLAT")) for r in doc["fx_majors"]),
           " | ".join("%s %.1f" % kv for kv in info["timing"].items())))
    return info


def status():
    """What the state files hold (reads only)."""
    out = {"brain": None, "state": None}
    b = Brain()
    if b.exists():
        b.load()
        out["brain"] = {"sessions": b.n_done, "last": _utc(b.last_ms), "fits": b.fits, "training_rows": len(b.lat_ms),
                        "signature_ok": b.sig == signature()}
    if os.path.exists(STATE_PATH):
        sst = load_state()
        books = (sst.get("books") or {}).get(NAME) or {}
        out["state"] = {"started_utc": sst.get("started_utc"), "updated_utc": sst.get("updated_utc"),
                        "books": dict((p, {"pos": (books.get(p) or {}).get("pos"),
                                           "eq": (books.get(p) or {}).get("eq"),
                                           "trades": ((books.get(p) or {}).get("stats") or {}).get("n")}) for p in PAIRS),
                        "calls": dict((p, len(v)) for p, v in (sst.get("regime") or {}).items())}
    return out


def main(argv):
    """`py -3 -m engine15 fx-seed | fx-step | fx-status` (engine15/__main__.py)."""
    stamp = lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())   # noqa: E731
    log = lambda *a: print(stamp(), *a, flush=True)                      # noqa: E731
    cmd = argv[0] if argv else ""
    if cmd == "fx-status":
        print(json.dumps(status(), indent=1))
        return 0
    if cmd not in ("fx-seed", "fx-step"):
        print(__doc__)
        return 2
    if cmd == "fx-step":
        _polite()
        if "--now" not in argv and not wait_for_main(log=log):
            log("fx majors: the main step is still running; this run is skipped")
            return 0
    if not _lock():
        log("fx majors: another run holds %s; this run is skipped" % LOCK_PATH)
        return 0
    try:
        if cmd == "fx-seed":
            seed(log=log, force="--force" in argv, rebuild_bars="--rebuild-bars" in argv)
        else:
            step(log=log, fetch="--no-fetch" not in argv)
        return 0
    except Exception as e:                                        # one line, a non-zero exit, nothing half-written
        log("fx majors: %s FAILED: %r" % (cmd, e))
        return 1
    finally:
        _unlock()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
