#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NekoBox QR helper — Smartproxy / generic SOCKS5

NekoBox "Scan QR" usually reads the same share URI as "Import from clipboard",
e.g. socks5://user:pass@host:port#ProfileName

What QR does NOT include: per-app routing (whitelist). Set that once in
NekoBox -> Settings -> Routing / App routing, then use Backup so you do not repeat.

Usage (pick ONE style):

  python nekobox_qr_from_proxy.py --uri "socks5://user:pass@host:7000#SP1"

  python nekobox_qr_from_proxy.py --host gate.smartproxy.com --port 7000 \\
      --user "YOUR_USER" --password "YOUR_PASS" --label Smartproxy1

Smartproxy paste format (one line = one QR), batch:

  python nekobox_qr_from_proxy.py --batch proxies.txt --out-dir .\\nekobox_qr_out

  Line format:  host:port:username:password
  (split with first 3 colons only, so username may not contain ":")

Single line shortcut:

  python nekobox_qr_from_proxy.py --line "host:port:user:pass" --out one.png

Requires: pip install qrcode
(Pillow is already in mobile/requirements.txt; qrcode uses it for PNG.)

Security: keep proxy lists only on your PC; do not commit proxy .txt to git.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable, List, Tuple
from urllib.parse import quote


def _build_socks5_uri(
    host: str,
    port: int,
    user: str,
    password: str,
    label: str = "",
) -> str:
    u = quote(user, safe="")
    p = quote(password, safe="")
    base = f"socks5://{u}:{p}@{host.strip()}:{int(port)}"
    if label.strip():
        return f"{base}#{quote(label.strip(), safe='')}"
    return base


def _mask_uri(uri: str) -> str:
    if "@" not in uri or "://" not in uri:
        return uri
    try:
        scheme, rest = uri.split("://", 1)
        creds, hostpart = rest.rsplit("@", 1)
        if ":" in creds:
            user, _pw = creds.split(":", 1)
            return f"{scheme}://{user}:***@{hostpart}"
    except ValueError:
        pass
    return uri


def parse_host_port_user_pass(line: str) -> tuple[str, int, str, str] | None:
    """Parse Smartproxy-style ``host:port:user:pass`` (maxsplit 3 on ':')."""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    parts = s.split(":", 3)
    if len(parts) != 4:
        return None
    host, port_s, user, password = (p.strip() for p in parts)
    if not host or not user:
        return None
    try:
        port = int(port_s)
    except ValueError:
        return None
    return host, port, user, password


def label_from_username(username: str, index: int) -> str:
    """Short profile tag for URI fragment / filename hint."""
    m = re.search(r"session-(.+)$", username)
    if m:
        tail = re.sub(r"[^\w.\-]", "_", m.group(1))[:48]
        if tail:
            return tail
    return f"sp_{index:03d}"


def _write_qr_png(uri: str, out: Path, qrcode_mod: object) -> None:
    from qrcode.constants import ERROR_CORRECT_M

    qr = qrcode_mod.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out))


def generate_batch_from_lines(
    lines: Iterable[str],
    out_dir: Path,
    *,
    prefix: str = "nekobox",
) -> Tuple[int, List[Path], List[str]]:
    """
    One QR PNG per valid ``host:port:user:pass`` line (Smartproxy-style).

    Returns:
        (success_count, written_paths, warning_lines)
    """
    try:
        import qrcode as qrcode_mod
    except ImportError as e:
        raise RuntimeError("Python package 'qrcode' missing. Run: pip install qrcode") from e

    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    warnings: List[str] = []
    n_ok = 0
    for i, raw in enumerate(lines, start=1):
        parsed = parse_host_port_user_pass(raw)
        if not parsed:
            if raw.strip() and not raw.strip().startswith("#"):
                warnings.append(f"Line {i} skipped (need host:port:user:pass): {raw[:72]!r}")
            continue
        host, port, user, password = parsed
        label = label_from_username(user, n_ok + 1)
        uri = _build_socks5_uri(host, port, user, password, label)
        fn = f"{prefix}_{n_ok + 1:03d}_{label}.png"
        fn = re.sub(r'[<>:"/\\|?*]', "_", fn)[:180]
        outp = out_dir / fn
        _write_qr_png(uri, outp, qrcode_mod)
        written.append(outp)
        n_ok += 1
    return n_ok, written, warnings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build SOCKS5 URI and PNG QR for NekoBox scan.")
    p.add_argument("--uri", default="", help="Full socks5://... URI (overrides host/port/user/pass)")
    p.add_argument("--host", default="", help="Proxy hostname")
    p.add_argument("--port", type=int, default=0, help="Proxy port")
    p.add_argument("--user", default="", help="SOCKS5 username")
    p.add_argument(
        "--password",
        "--pass",
        dest="password",
        default="",
        help="SOCKS5 password",
    )
    p.add_argument("--label", default="Smartproxy", help="Profile name after # in URI (single mode)")
    p.add_argument(
        "--line",
        default="",
        help="One Smartproxy line host:port:user:pass -> single QR (--out required or default name)",
    )
    p.add_argument(
        "--batch",
        default="",
        metavar="FILE",
        help="Text file: one host:port:user:pass per line -> many PNGs in --out-dir",
    )
    p.add_argument(
        "--out-dir",
        default="nekobox_qr_out",
        help="Output folder for --batch (created if missing)",
    )
    p.add_argument(
        "--prefix",
        default="nekobox",
        help="PNG basename prefix for batch: {prefix}_001.png",
    )
    p.add_argument(
        "--out",
        default="nekobox_socks5_qr.png",
        help="Output PNG path (single URI / host mode / --line)",
    )
    p.add_argument(
        "--show-uri",
        action="store_true",
        help="Print full URI to console (careful: includes password)",
    )
    args = p.parse_args(argv)

    try:
        import qrcode as qrcode_mod
    except ImportError:
        print("Missing package. Run: pip install qrcode", file=sys.stderr)
        return 1

    batch_path = (args.batch or "").strip()
    line_one = (args.line or "").strip()

    if batch_path:
        src = Path(batch_path).expanduser().resolve()
        if not src.is_file():
            print(f"Batch file not found: {src}", file=sys.stderr)
            return 2
        out_dir = Path(args.out_dir).expanduser().resolve()
        lines = src.read_text(encoding="utf-8", errors="replace").splitlines()
        try:
            n_ok, written, warns = generate_batch_from_lines(lines, out_dir, prefix=args.prefix)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 1
        for w in warns:
            print(w, file=sys.stderr)
        for outp in written:
            print(f"Wrote {outp}")
        if not n_ok:
            print("No valid lines in batch file.", file=sys.stderr)
            return 3
        print(f"Done: {n_ok} QR PNG(s) in {out_dir}")
        print("Phone: NekoBox -> + -> Scan QR (one profile per image).")
        return 0

    if line_one:
        parsed = parse_host_port_user_pass(line_one)
        if not parsed:
            print("Invalid --line (need host:port:user:pass).", file=sys.stderr)
            return 2
        host, port, user, password = parsed
        label = label_from_username(user, 1)
        uri = _build_socks5_uri(host, port, user, password, label)
        out = Path(args.out).expanduser().resolve()
        if out.suffix.lower() != ".png":
            out = out.with_name(out.name + ".png")
        _write_qr_png(uri, out, qrcode_mod)
        print(f"Wrote QR: {out}")
        if args.show_uri:
            print("URI:", uri)
        else:
            print("URI (masked):", _mask_uri(uri))
        print("Phone: NekoBox -> + -> Scan QR -> show this PNG on another screen (or print).")
        return 0

    uri = (args.uri or "").strip()
    if uri:
        if not uri.lower().startswith("socks5://"):
            print("Warning: URI does not start with socks5:// — NekoBox may still accept it.", file=sys.stderr)
    else:
        if not args.host or not args.port or not args.user:
            print(
                "Need --uri, or (--host --port --user [--password]), or --line, or --batch FILE.",
                file=sys.stderr,
            )
            return 2
        uri = _build_socks5_uri(args.host, args.port, args.user, args.password, args.label)

    out = Path(args.out).expanduser().resolve()
    _write_qr_png(uri, out, qrcode_mod)

    print(f"Wrote QR: {out}")
    if args.show_uri:
        print("URI:", uri)
    else:
        print("URI (masked):", _mask_uri(uri))
    print("Phone: NekoBox -> + -> Scan QR -> show this PNG on another screen (or print).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
