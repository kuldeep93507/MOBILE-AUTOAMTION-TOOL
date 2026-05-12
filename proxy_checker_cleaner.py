#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proxy checker + cleaner — host:port:username:password

Tests SOCKS5 proxies via https://httpbin.org/ip, optional geo/risk via ip-api.com,
writes working_proxies.txt, bad_proxies.txt, best_proxies.txt (+ JSON).

Install:
  pip install requests "requests[socks]" pysocks
Optional:
  pip install rich aiohttp aiohttp-socks

Examples:
  python proxy_checker_cleaner.py --input proxies.txt
  python proxy_checker_cleaner.py --threads 40 --timeout 10 --max-latency 2500
  python proxy_checker_cleaner.py --async --input proxies.txt
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

# -----------------------------------------------------------------------------
# Optional: colored terminal
# -----------------------------------------------------------------------------

try:
    from rich.console import Console
    from rich.live import Live
    from rich.table import Table

    _RICH = True
except ImportError:
    _RICH = False
    Console = None  # type: ignore

# -----------------------------------------------------------------------------
# Data model
# -----------------------------------------------------------------------------


@dataclass
class ProxyResult:
    """Single proxy check outcome."""

    line: str
    host: str
    port: int
    username: str
    password: str
    ok: bool = False
    latency_ms: float = -1.0
    exit_ip: str = ""
    error: str = ""
    retries_used: int = 0
    # Geo / risk (filled when ok and IP known)
    country: str = ""
    city: str = ""
    isp: str = ""
    org: str = ""
    asn: str = ""
    hosting: Optional[bool] = None
    proxy_flag: Optional[bool] = None  # ip-api "proxy" field
    high_risk: bool = False
    risk_reasons: List[str] = field(default_factory=list)
    score: float = 0.0
    dedupe_key: str = ""  # exit IP or "failed:host"

    def socks_url(self) -> str:
        u = quote(self.username, safe="")
        p = quote(self.password, safe="")
        return f"socks5://{u}:{p}@{self.host}:{self.port}"

    def to_line(self) -> str:
        return f"{self.host}:{self.port}:{self.username}:{self.password}"


# Keywords in ISP / org → treat as datacenter-ish (HIGH RISK for "residential" use case)
_DC_KEYWORDS = (
    "datacenter",
    "data center",
    "hosting",
    "cloud",
    "amazon",
    "google",
    "microsoft",
    "oracle",
    "digitalocean",
    "linode",
    "vultr",
    "hetzner",
    "ovh",
    "contabo",
    "choopa",
    "server",
    "llc",  # many DCs — optional; can be noisy; user asked "server" etc.
)

# "llc" is too noisy — remove it from default
_DC_KEYWORDS = tuple(k for k in _DC_KEYWORDS if k != "llc")


# -----------------------------------------------------------------------------
# Parsing
# -----------------------------------------------------------------------------


def parse_proxy_line(line: str) -> Optional[Tuple[str, int, str, str]]:
    """Parse ``host:port:user:pass`` (first 3 colons only)."""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    parts = s.split(":", 3)
    if len(parts) != 4:
        return None
    host, port_s, user, pw = (p.strip() for p in parts)
    if not host or not user:
        return None
    try:
        port = int(port_s)
    except ValueError:
        return None
    return host, port, user, pw


def load_proxies(path: Path) -> List[Tuple[str, int, str, str, str]]:
    """Return list of (line, host, port, user, pass)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    out: List[Tuple[str, int, str, str, str]] = []
    for raw in text.splitlines():
        p = parse_proxy_line(raw)
        if not p:
            continue
        host, port, user, pw = p
        out.append((raw.strip(), host, port, user, pw))
    return out


# -----------------------------------------------------------------------------
# Rate limiter for ip-api.com free tier (~45 req/min)
# -----------------------------------------------------------------------------


class GlobalRateLimiter:
    """Simple token bucket for a shared API."""

    def __init__(self, max_per_minute: int = 40) -> None:
        self._max = max(1, max_per_minute)
        self._lock = threading.Lock()
        self._window_start = time.monotonic()
        self._count = 0

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now - self._window_start >= 60.0:
                self._window_start = now
                self._count = 0
            if self._count >= self._max:
                sleep_for = 60.0 - (now - self._window_start)
                if sleep_for > 0:
                    time.sleep(min(sleep_for + 0.05, 60.0))
                self._window_start = time.monotonic()
                self._count = 0
            self._count += 1


# -----------------------------------------------------------------------------
# Risk detection
# -----------------------------------------------------------------------------


def _text_has_dc_keyword(text: str) -> Optional[str]:
    if not text:
        return None
    low = text.lower()
    for kw in _DC_KEYWORDS:
        if kw in low:
            return kw
    return None


def evaluate_high_risk(geo: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Return (high_risk, reasons)."""
    reasons: List[str] = []
    hosting = geo.get("hosting")
    if hosting is True:
        reasons.append("hosting=true")
    isp = str(geo.get("isp") or "")
    org = str(geo.get("org") or "")
    for label, blob in (("isp", isp), ("org", org)):
        hit = _text_has_dc_keyword(blob)
        if hit:
            reasons.append(f"{label}_keyword:{hit}")
    high = len(reasons) > 0
    return high, reasons


# -----------------------------------------------------------------------------
# Geo lookup (sync)
# -----------------------------------------------------------------------------


def fetch_geo_sync(
    ip: str,
    session: "requests.Session",
    rate_limiter: GlobalRateLimiter,
    timeout: float,
) -> Dict[str, Any]:
    """Query ip-api.com (free, no key). Returns dict with country, city, isp, etc."""
    rate_limiter.acquire()
    fields = "status,message,country,countryCode,city,isp,org,as,asname,proxy,hosting,mobile,query"
    url = f"http://ip-api.com/json/{ip}?fields={fields}"
    try:
        r = session.get(url, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        return {"_error": str(e)}
    if data.get("status") != "success":
        return {"_error": data.get("message", "unknown")}
    return data


# -----------------------------------------------------------------------------
# Connectivity test (sync)
# -----------------------------------------------------------------------------


def test_proxy_httpbin_sync(
    host: str,
    port: int,
    user: str,
    password: str,
    session: "requests.Session",
    timeout: float,
    max_retries: int = 3,
) -> Tuple[bool, float, str, str, int]:
    """
    Try GET https://httpbin.org/ip through SOCKS5.

    Returns:
        (ok, latency_ms, exit_ip, error_message, retries_used)
    """
    u = quote(user, safe="")
    p = quote(password, safe="")
    proxy_url = f"socks5h://{u}:{p}@{host}:{port}"
    proxies = {"http": proxy_url, "https": proxy_url}
    last_err = ""
    retries_used = 0
    for attempt in range(max_retries):
        retries_used = attempt + 1
        t0 = time.perf_counter()
        try:
            r = session.get(
                "https://httpbin.org/ip",
                proxies=proxies,
                timeout=timeout,
            )
            lat = (time.perf_counter() - t0) * 1000.0
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}"
                continue
            body = r.json()
            origin = body.get("origin", "")
            # httpbin may return "ip1, ip2" for multiple hops
            exit_ip = origin.split(",")[0].strip() if origin else ""
            if not exit_ip:
                last_err = "no origin in response"
                continue
            return True, lat, exit_ip, "", retries_used
        except Exception as e:
            last_err = str(e)[:200]
            time.sleep(0.2 * (attempt + 1))
    return False, -1.0, "", last_err or "unknown_error", retries_used


# -----------------------------------------------------------------------------
# Scoring
# -----------------------------------------------------------------------------


def compute_score(latency_ms: float, high_risk: bool, ok: bool) -> float:
    """
    Higher is better.
    speed: lower latency → higher; risk: penalize; success required.
    """
    if not ok or latency_ms < 0:
        return 0.0
    speed_score = max(0.0, 100.0 - (latency_ms / 30.0))  # 0ms→100, 3000ms→0
    risk_score = 0.0 if high_risk else 100.0
    success_score = 100.0
    return speed_score * 0.5 + risk_score * 0.35 + success_score * 0.15


# -----------------------------------------------------------------------------
# Subnet dedupe (/24)
# -----------------------------------------------------------------------------


def ip_to_slash24(ip: str) -> str:
    """Return 'a.b.c' /24 key or empty if not IPv4."""
    m = re.match(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.\d{1,3}$", ip.strip())
    if not m:
        return ""
    a, b, c = m.groups()
    return f"{a}.{b}.{c}"


# -----------------------------------------------------------------------------
# One full check (thread worker)
# -----------------------------------------------------------------------------


def check_one_proxy(
    line: str,
    host: str,
    port: int,
    user: str,
    password: str,
    *,
    session: "requests.Session",
    geo_limiter: GlobalRateLimiter,
    timeout: float,
    max_latency_ms: float,
    skip_geo: bool,
    max_retries: int,
) -> ProxyResult:
    res = ProxyResult(line=line, host=host, port=port, username=user, password=password)
    ok, lat, exit_ip, err, used = test_proxy_httpbin_sync(
        host, port, user, password, session, timeout, max_retries=max_retries
    )
    res.ok = ok
    res.latency_ms = lat
    res.exit_ip = exit_ip
    res.error = err
    res.retries_used = used
    res.dedupe_key = exit_ip if exit_ip else f"fail:{host}"

    if not ok:
        res.score = 0.0
        return res

    if skip_geo:
        res.high_risk = False
        res.score = compute_score(lat, False, True)
        return res

    geo = fetch_geo_sync(exit_ip, session, geo_limiter, min(timeout, 10.0))
    if "_error" in geo:
        res.risk_reasons.append(f"geo_error:{geo.get('_error', '')}")
        # If geo fails, do not mark high_risk — treat as unknown (conservative keep for best if latency ok)
        res.high_risk = False
    else:
        res.country = str(geo.get("country") or "")
        res.city = str(geo.get("city") or "")
        res.isp = str(geo.get("isp") or "")
        res.org = str(geo.get("org") or "")
        res.asn = str(geo.get("as") or geo.get("asname") or "")
        if "hosting" in geo:
            res.hosting = bool(geo.get("hosting"))
        if "proxy" in geo:
            res.proxy_flag = bool(geo.get("proxy"))
        high, reasons = evaluate_high_risk(geo)
        res.high_risk = high
        res.risk_reasons.extend(reasons)

    res.score = compute_score(lat, res.high_risk, True)
    return res


# -----------------------------------------------------------------------------
# Stats (thread-safe)
# -----------------------------------------------------------------------------


class LiveStats:
    def __init__(self, total: int) -> None:
        self.total = total
        self._lock = threading.Lock()
        self.checked = 0
        self.working = 0
        self.failed = 0
        self.filtered_best = 0

    def bump_checked(self) -> None:
        with self._lock:
            self.checked += 1

    def bump_working(self) -> None:
        with self._lock:
            self.working += 1

    def bump_failed(self) -> None:
        with self._lock:
            self.failed += 1

    def bump_best(self) -> None:
        with self._lock:
            self.filtered_best += 1

    def snapshot(self) -> Tuple[int, int, int, int, int]:
        with self._lock:
            return (self.checked, self.working, self.failed, self.filtered_best, self.total)


# -----------------------------------------------------------------------------
# Async path (bonus)
# -----------------------------------------------------------------------------


async def test_proxy_httpbin_async(
    host: str,
    port: int,
    user: str,
    password: str,
    timeout: float,
    max_retries: int = 3,
) -> Tuple[bool, float, str, str, int]:
    try:
        from aiohttp import ClientSession, ClientTimeout
        from aiohttp_socks import ProxyConnector
    except ImportError as e:
        raise RuntimeError("Install aiohttp and aiohttp-socks for --async") from e

    u = quote(user, safe="")
    p = quote(password, safe="")
    proxy = f"socks5://{u}:{p}@{host}:{port}"
    last_err = ""
    retries_used = 0
    connector = ProxyConnector.from_url(proxy)
    client_timeout = ClientTimeout(total=timeout)
    for attempt in range(max_retries):
        retries_used = attempt + 1
        t0 = time.perf_counter()
        try:
            async with ClientSession(connector=connector, timeout=client_timeout) as session:
                async with session.get("https://httpbin.org/ip") as resp:
                    lat = (time.perf_counter() - t0) * 1000.0
                    if resp.status != 200:
                        last_err = f"HTTP {resp.status}"
                        continue
                    body = await resp.json()
                    origin = body.get("origin", "")
                    exit_ip = origin.split(",")[0].strip() if origin else ""
                    if not exit_ip:
                        last_err = "no origin"
                        continue
                    return True, lat, exit_ip, "", retries_used
        except Exception as e:
            last_err = str(e)[:200]
            await asyncio.sleep(0.2 * (attempt + 1))
    return False, -1.0, "", last_err, retries_used


async def fetch_geo_async(ip: str, timeout: float) -> Dict[str, Any]:
    fields = "status,message,country,countryCode,city,isp,org,as,asname,proxy,hosting,mobile,query"
    url = f"http://ip-api.com/json/{ip}?fields={fields}"
    try:
        from aiohttp import ClientSession, ClientTimeout
    except ImportError:
        return {"_error": "no aiohttp"}
    try:
        async with ClientSession(timeout=ClientTimeout(total=timeout)) as s:
            async with s.get(url) as r:
                data = await r.json()
    except Exception as e:
        return {"_error": str(e)}
    if data.get("status") != "success":
        return {"_error": data.get("message", "unknown")}
    return data


_semaphore_geo_async: Optional[asyncio.Semaphore] = None


async def check_one_proxy_async(
    line: str,
    host: str,
    port: int,
    user: str,
    password: str,
    *,
    timeout: float,
    max_latency_ms: float,
    skip_geo: bool,
    max_retries: int,
    geo_delay_lock: asyncio.Lock,
    last_geo_time: List[float],
) -> ProxyResult:
    global _semaphore_geo_async
    res = ProxyResult(line=line, host=host, port=port, username=user, password=password)
    ok, lat, exit_ip, err, used = await test_proxy_httpbin_async(
        host, port, user, password, timeout, max_retries=max_retries
    )
    res.ok = ok
    res.latency_ms = lat
    res.exit_ip = exit_ip
    res.error = err
    res.retries_used = used
    res.dedupe_key = exit_ip if exit_ip else f"fail:{host}"
    if not ok:
        res.score = 0.0
        return res
    if skip_geo:
        res.score = compute_score(lat, False, True)
        return res
    # crude rate limit: 1 call every 1.5s global
    async with geo_delay_lock:
        now = time.monotonic()
        wait = 1.5 - (now - last_geo_time[0])
        if wait > 0:
            await asyncio.sleep(wait)
        last_geo_time[0] = time.monotonic()
    geo = await fetch_geo_async(exit_ip, min(timeout, 10.0))
    if "_error" in geo:
        res.risk_reasons.append(f"geo_error:{geo.get('_error', '')}")
        res.high_risk = False
    else:
        res.country = str(geo.get("country") or "")
        res.city = str(geo.get("city") or "")
        res.isp = str(geo.get("isp") or "")
        res.org = str(geo.get("org") or "")
        res.asn = str(geo.get("as") or geo.get("asname") or "")
        if "hosting" in geo:
            res.hosting = bool(geo.get("hosting"))
        if "proxy" in geo:
            res.proxy_flag = bool(geo.get("proxy"))
        high, reasons = evaluate_high_risk(geo)
        res.high_risk = high
        res.risk_reasons.extend(reasons)
    res.score = compute_score(lat, res.high_risk, True)
    return res


# -----------------------------------------------------------------------------
# Deduplication
# -----------------------------------------------------------------------------


def dedupe_by_exit_ip(results: List[ProxyResult]) -> List[ProxyResult]:
    """Among working proxies with same exit IP, keep lowest latency."""
    best_by_ip: Dict[str, ProxyResult] = {}
    failures: List[ProxyResult] = []
    for r in results:
        if not r.ok or not r.exit_ip:
            failures.append(r)
            continue
        cur = best_by_ip.get(r.exit_ip)
        if cur is None or r.latency_ms < cur.latency_ms:
            best_by_ip[r.exit_ip] = r
    return failures + list(best_by_ip.values())


def dedupe_by_slash24(results: List[ProxyResult]) -> List[ProxyResult]:
    """Among working proxies, keep one per /24 (lowest latency wins)."""
    best_by_sub: Dict[str, ProxyResult] = {}
    failures: List[ProxyResult] = []
    for r in results:
        if not r.ok or not r.exit_ip:
            failures.append(r)
            continue
        sub = ip_to_slash24(r.exit_ip) or r.exit_ip
        cur = best_by_sub.get(sub)
        if cur is None or r.latency_ms < cur.latency_ms:
            best_by_sub[sub] = r
    return failures + list(best_by_sub.values())


# -----------------------------------------------------------------------------
# Output writers
# -----------------------------------------------------------------------------


def classify_and_write(
    results: List[ProxyResult],
    out_dir: Path,
    max_latency_ms: float,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    working: List[ProxyResult] = []
    bad_lines: List[str] = []
    best: List[ProxyResult] = []

    for r in results:
        if not r.ok:
            bad_lines.append(f"{r.to_line()} # DEAD retries={r.retries_used} err={r.error}")
            continue
        working.append(r)
        if r.latency_ms >= max_latency_ms:
            bad_lines.append(
                f"{r.to_line()} # SLOW latency_ms={r.latency_ms:.0f} ip={r.exit_ip}"
            )
            continue
        if r.high_risk:
            bad_lines.append(
                f"{r.to_line()} # HIGH_RISK ip={r.exit_ip} reasons={';'.join(r.risk_reasons) or 'n/a'}"
            )
            continue
        best.append(r)

    # Sort best by score desc, then latency asc
    best.sort(key=lambda x: (-x.score, x.latency_ms))

    (out_dir / "working_proxies.txt").write_text(
        "\n".join(x.to_line() for x in working) + ("\n" if working else ""),
        encoding="utf-8",
    )
    (out_dir / "bad_proxies.txt").write_text(
        "\n".join(bad_lines) + ("\n" if bad_lines else ""),
        encoding="utf-8",
    )
    (out_dir / "best_proxies.txt").write_text(
        "\n".join(x.to_line() for x in best) + ("\n" if best else ""),
        encoding="utf-8",
    )

    json_rows = [asdict(r) for r in results]
    (out_dir / "proxy_results.json").write_text(
        json.dumps(json_rows, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


# -----------------------------------------------------------------------------
# Rich live display
# -----------------------------------------------------------------------------


def make_stats_table(stats: LiveStats) -> Any:
    c, w, f, b, t = stats.snapshot()
    if _RICH:
        tbl = Table(title="Proxy checker")
        tbl.add_column("Metric", style="cyan")
        tbl.add_column("Value", style="green")
        tbl.add_row("Total", str(t))
        tbl.add_row("Checked", str(c))
        tbl.add_row("Working", str(w))
        tbl.add_row("Failed (dead)", str(f))
        tbl.add_row("Best (clean)", str(b))
        return tbl
    return f"[{c}/{t}] working={w} dead={f} best={b}"


# -----------------------------------------------------------------------------
# Main runners
# -----------------------------------------------------------------------------


def run_sync(
    entries: List[Tuple[str, int, str, str, str]],
    *,
    threads: int,
    timeout: float,
    max_latency_ms: float,
    skip_geo: bool,
    dedupe_ip: bool,
    dedupe24: bool,
    out_dir: Path,
    max_retries: int,
) -> List[ProxyResult]:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    stats = LiveStats(len(entries))
    results_map: Dict[int, ProxyResult] = {}
    results_lock = threading.Lock()
    geo_limiter = GlobalRateLimiter(40)

    def make_session() -> "requests.Session":
        s = requests.Session()
        retry = Retry(total=0)
        adapter = HTTPAdapter(max_retries=retry, pool_connections=threads, pool_maxsize=threads)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        return s

    sessions = [make_session() for _ in range(min(threads, 32))]

    def worker(pool_idx: int, row_index: int, item: Tuple[str, int, str, str, str]) -> None:
        line, host, port, user, pw = item
        sess = sessions[pool_idx % len(sessions)]
        try:
            r = check_one_proxy(
                line,
                host,
                port,
                user,
                pw,
                session=sess,
                geo_limiter=geo_limiter,
                timeout=timeout,
                max_latency_ms=max_latency_ms,
                skip_geo=skip_geo,
                max_retries=max_retries,
            )
        except Exception as e:
            r = ProxyResult(line=line, host=host, port=port, username=user, password=pw)
            r.error = str(e)[:300]
            r.ok = False
        with results_lock:
            results_map[row_index] = r
        stats.bump_checked()
        if r.ok:
            stats.bump_working()
        else:
            stats.bump_failed()
        if (
            r.ok
            and r.latency_ms < max_latency_ms
            and not r.high_risk
        ):
            stats.bump_best()

    n_threads = max(20, threads)
    if _RICH:
        console = Console()
        with Live(make_stats_table(stats), console=console, refresh_per_second=6) as live:
            with ThreadPoolExecutor(max_workers=n_threads) as ex:
                futs = {
                    ex.submit(worker, i, i, entries[i]): i
                    for i in range(len(entries))
                }
                for fut in as_completed(futs):
                    _ = fut.result()
                    live.update(make_stats_table(stats))
    else:
        with ThreadPoolExecutor(max_workers=n_threads) as ex:
            futs = [ex.submit(worker, i, i, entries[i]) for i in range(len(entries))]
            for fut in as_completed(futs):
                fut.result()
                c, w, f, b, t = stats.snapshot()
                print(f"\r[{c}/{t}] working={w} dead={f} best={b}   ", end="", flush=True)
        print()

    ordered = [results_map[i] for i in range(len(entries))]

    if dedupe_ip:
        ordered = dedupe_by_exit_ip(ordered)
    if dedupe24:
        ordered = dedupe_by_slash24(ordered)

    classify_and_write(ordered, out_dir, max_latency_ms)
    return ordered


async def run_async(
    entries: List[Tuple[str, int, str, str, str]],
    *,
    timeout: float,
    max_latency_ms: float,
    skip_geo: bool,
    dedupe_ip: bool,
    dedupe24: bool,
    out_dir: Path,
    max_retries: int,
    concurrency: int,
) -> List[ProxyResult]:
    stats = LiveStats(len(entries))
    results: List[Optional[ProxyResult]] = [None] * len(entries)
    geo_lock = asyncio.Lock()
    last_geo = [0.0]
    sem = asyncio.Semaphore(max(20, concurrency))

    async def one(i: int, tup: Tuple[str, int, str, str, str]) -> None:
        line, h, pt, u, pw = tup
        async with sem:
            r = await check_one_proxy_async(
                line, h, pt, u, pw,
                timeout=timeout,
                max_latency_ms=max_latency_ms,
                skip_geo=skip_geo,
                max_retries=max_retries,
                geo_delay_lock=geo_lock,
                last_geo_time=last_geo,
            )
            results[i] = r
            stats.bump_checked()
            if r.ok:
                stats.bump_working()
            else:
                stats.bump_failed()
            if r.ok and r.latency_ms < max_latency_ms and not r.high_risk:
                stats.bump_best()

    await asyncio.gather(*(one(i, entries[i]) for i in range(len(entries))))
    ordered = [r for r in results if r is not None]
    if dedupe_ip:
        ordered = dedupe_by_exit_ip(ordered)
    if dedupe24:
        ordered = dedupe_by_slash24(ordered)
    classify_and_write(ordered, out_dir, max_latency_ms)
    return ordered


def main() -> int:
    ap = argparse.ArgumentParser(description="SOCKS5 proxy checker + cleaner (httpbin + ip-api risk).")
    ap.add_argument("--input", "-i", type=Path, default=Path("proxies.txt"), help="Input proxy list")
    ap.add_argument("--out-dir", "-o", type=Path, default=Path("proxy_check_out"), help="Output directory")
    ap.add_argument("--threads", type=int, default=24, help="Thread pool size (min 20 enforced in pool)")
    ap.add_argument("--timeout", type=float, default=10.0, help="Per-request timeout (seconds)")
    ap.add_argument("--max-latency", type=float, default=3000.0, help="Max latency ms for best_proxies")
    ap.add_argument("--max-retries", type=int, default=3, help="Retries per proxy for httpbin test")
    ap.add_argument("--skip-geo", action="store_true", help="Skip ip-api (faster, no risk flags)")
    ap.add_argument("--no-shuffle", action="store_true", help="Do not randomize input order")
    ap.add_argument("--dedupe-ip", action="store_true", help="Keep one proxy per unique exit IP")
    ap.add_argument("--dedupe24", action="store_true", help="Keep one proxy per /24 subnet of exit IP")
    ap.add_argument("--async", dest="use_async", action="store_true", help="Use asyncio + aiohttp (install aiohttp aiohttp-socks)")
    args = ap.parse_args()

    inp = args.input.expanduser().resolve()
    if not inp.is_file():
        print(f"Input not found: {inp}", file=sys.stderr)
        return 2

    raw_entries = load_proxies(inp)
    if not raw_entries:
        print("No valid proxy lines in file.", file=sys.stderr)
        return 3

    if not args.no_shuffle:
        random.shuffle(raw_entries)

    out_dir = args.out_dir.expanduser().resolve()

    t0 = time.perf_counter()
    if args.use_async:
        try:
            asyncio.run(
                run_async(
                    raw_entries,
                    timeout=args.timeout,
                    max_latency_ms=args.max_latency,
                    skip_geo=args.skip_geo,
                    dedupe_ip=args.dedupe_ip,
                    dedupe24=args.dedupe24,
                    out_dir=out_dir,
                    max_retries=args.max_retries,
                    concurrency=args.threads,
                )
            )
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
    else:
        run_sync(
            raw_entries,
            threads=args.threads,
            timeout=args.timeout,
            max_latency_ms=args.max_latency,
            skip_geo=args.skip_geo,
            dedupe_ip=args.dedupe_ip,
            dedupe24=args.dedupe24,
            out_dir=out_dir,
            max_retries=args.max_retries,
        )
    elapsed = time.perf_counter() - t0
    print(f"\nDone in {elapsed:.1f}s. Outputs in: {out_dir}")
    print("  working_proxies.txt | bad_proxies.txt | best_proxies.txt | proxy_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
