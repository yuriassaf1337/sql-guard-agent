"""Render the README figures (light and dark) with headless Edge/Chrome.

    python scripts/figures.py            # writes docs/img/*.png
    BROWSER=/path/to/chrome python scripts/figures.py

Latency numbers come from scripts/bench.py; the demo response comes from a real /ask call.
"""
from __future__ import annotations

import html
import math
import json
import re
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img"
sys.path.insert(0, str(ROOT))

BROWSERS = [os.getenv("BROWSER", ""),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/usr/bin/chromium", "/usr/bin/google-chrome"]

THEMES = {
    "light": dict(bg="#ffffff", card="#f6f8fa", border="#d1d9e0", text="#1f2328", muted="#59636e",
                  grid="#e6eaef", s1="#257de0", s2="#f47230", accent="#257de0", good="#1a7f37",
                  warn_bg="#fff8f0", warn="#bc4c00"),
    "dark": dict(bg="#0d1117", card="#151b23", border="#3d444d", text="#f0f6fc", muted="#9198a1",
                 grid="#262c36", s1="#338ced", s2="#e76624", accent="#4493f8", good="#3fb950",
                 warn_bg="#1f1712", warn="#f0883e"),
}

FONT = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
MONO = "'Cascadia Code', 'JetBrains Mono', Consolas, 'SF Mono', monospace"


def page(body: str, w: int, h: int, t: dict) -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{{margin:0;width:{w}px;height:{h}px;background:{t['bg']};color:{t['text']};font-family:{FONT};overflow:hidden}}
    .mono{{font-family:{MONO}}}
    </style></head><body>{body}</body></html>"""


# ---------------------------------------------------------------- banner
def banner(t: dict) -> tuple[str, int, int]:
    w, h = 1280, 340
    rules = ["sales_total", "top_products", "stock_below", "overdue_invoices", "customer_orders"]
    chips = "".join(
        f'<span style="border:1px solid {t["border"]};background:{t["card"]};border-radius:999px;'
        f'padding:8px 18px;margin:0 6px;font-size:21px;color:{t["muted"]}" class="mono">{r}</span>' for r in rules)
    shield = f"""<svg width="76" height="88" viewBox="0 0 76 88"><path d="M38 3 L71 15 V42 C71 64 56 79 38 85 C20 79 5 64 5 42 V15 Z"
      fill="none" stroke="{t['accent']}" stroke-width="5" stroke-linejoin="round"/>
      <path d="M24 44 L34 54 L53 33" fill="none" stroke="{t['accent']}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg>"""
    body = f"""<div style="height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px">
      <div style="display:flex;align-items:center;gap:22px">{shield}
        <div style="font-size:76px;font-weight:700;letter-spacing:-1.5px" class="mono">sql-guard-agent</div></div>
      <div style="font-size:31px;color:{t['muted']}">Ask your database questions in plain language. The model can only pick audited SQL rules.</div>
      <div style="margin-top:6px">{chips}</div></div>"""
    return body, w, h


# ---------------------------------------------------------------- architecture
def architecture(t: dict) -> tuple[str, int, int]:
    w, h = 1340, 490
    bw, bh, y = 200, 172, 72
    xs = [14 + i * (bw + 22) for i in range(6)]
    boxes = [
        ("Question", "\"Quais os 3 produtos mais vendidos em março?\"", False),
        ("LLM router", "Sees only the rule catalog. Must reply with JSON {rule_id, params}", False),
        ("Pydantic gate", "Closed set of rule ids. Typed, bounded params, extra keys refused", True),
        ("Audited rule", "Hand-written SQL. Params are bound, never concatenated", False),
        ("Read-only SQLite", "Opened with mode=ro, so a buggy rule still cannot write", True),
        ("Result + audit", "Rows plus a log line with rule, params, router and timing", False),
    ]
    svg = [f'<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           f'<path d="M0 0 L10 5 L0 10 z" fill="{t["muted"]}"/></marker></defs>']
    for i, (title, desc, guard) in enumerate(boxes):
        x = xs[i]
        stroke = t["accent"] if guard else t["border"]
        svg.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" fill="{t["card"]}" stroke="{stroke}" stroke-width="{2 if guard else 1.5}"/>')
        svg.append(f'<foreignObject x="{x + 12}" y="{y + 12}" width="{bw - 24}" height="{bh - 20}"><div xmlns="http://www.w3.org/1999/xhtml" '
                   f'style="font-size:20px;font-weight:650;white-space:nowrap;color:{t["text"]};margin-bottom:8px">{html.escape(title)}</div>'
                   f'<div xmlns="http://www.w3.org/1999/xhtml" style="font-size:17.5px;line-height:1.35;color:{t["muted"]}">{html.escape(desc)}</div></foreignObject>')
        if i < 5:
            svg.append(f'<line x1="{x + bw + 3}" y1="{y + bh / 2}" x2="{xs[i + 1] - 4}" y2="{y + bh / 2}" stroke="{t["muted"]}" stroke-width="2" marker-end="url(#a)"/>')
    # fallback under router/gate
    fx, fy, fw, fh = xs[1] + 20, 330, 2 * bw + 22 - 40, 140
    svg.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="10" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1.5" stroke-dasharray="6 5"/>')
    svg.append(f'<foreignObject x="{fx + 14}" y="{fy + 12}" width="{fw - 28}" height="{fh - 18}"><div xmlns="http://www.w3.org/1999/xhtml" '
               f'style="font-size:20px;font-weight:650;color:{t["text"]};margin-bottom:6px">Offline fallback router</div>'
               f'<div xmlns="http://www.w3.org/1999/xhtml" style="font-size:17.5px;line-height:1.35;color:{t["muted"]}">Keywords and date parsing. Used with no LLM configured, or when its answer is rejected</div></foreignObject>')
    gx = xs[2] + bw / 2
    svg.append(f'<path d="M{xs[1] + bw / 2} {y + bh + 4} V{fy - 4}" stroke="{t["muted"]}" stroke-width="2" stroke-dasharray="5 4" fill="none" marker-end="url(#a)"/>')
    svg.append(f'<path d="M{gx} {fy - 4} V{y + bh + 6}" stroke="{t["muted"]}" stroke-width="2" fill="none" marker-end="url(#a)"/>')
    svg.append(f'<text x="{xs[1] + bw / 2 - 10}" y="{(y + bh + fy) / 2 + 5}" text-anchor="end" font-size="17" fill="{t["muted"]}">rejected / offline</text>')
    # headline
    svg.append(f'<text x="16" y="40" font-size="26" font-weight="650" fill="{t["text"]}">How a question becomes a query</text>')
    svg.append(f'<text x="{w - 16}" y="40" text-anchor="end" font-size="18" fill="{t["muted"]}">blue outline = guardrail</text>')
    body = f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{html.escape(FONT)}">{"".join(svg)}</svg>'
    return body, w, h


# ---------------------------------------------------------------- stats
def stats(t: dict, bench: dict) -> tuple[str, int, int]:
    w, h = 1280, 236
    items = [("20", "tests passing", "guardrails, router, API, MCP"),
             ("16/16", "eval questions", "routed to the right rule, PT and EN"),
             ("0", "free-form SQL paths", "the model picks a rule, never SQL"),
             (f"{math.ceil(max(d['p95'] for d in bench.values()))} ms", "worst p95 of any rule", "2,000 runs each on the demo DB")]
    cells = "".join(
        f'<div style="flex:1;background:{t["card"]};border:1px solid {t["border"]};border-radius:12px;padding:22px 24px">'
        f'<div style="font-size:64px;font-weight:700;letter-spacing:-1px;line-height:1">{v}</div>'
        f'<div style="font-size:24px;font-weight:600;margin-top:12px">{a}</div>'
        f'<div style="font-size:19px;line-height:1.3;color:{t["muted"]};margin-top:6px">{b}</div></div>' for v, a, b in items)
    body = f'<div style="display:flex;gap:16px;padding:16px 24px;box-sizing:border-box;height:100%">{cells}</div>'
    return body, w, h


# ---------------------------------------------------------------- latency chart
def latency(t: dict, data: dict) -> tuple[str, int, int]:
    w, h = 1280, 560
    left, right, top = 270, 60, 130
    rows = list(data.items())
    vmax = float(math.ceil(max(d["p95"] for d in data.values())) + 1)
    plot_w = w - left - right
    band = 78
    bar = 24
    svg = [f'<text x="24" y="44" font-size="27" font-weight="650" fill="{t["text"]}">Rule latency on the demo database</text>',
           f'<text x="24" y="78" font-size="19" fill="{t["muted"]}">Milliseconds per query, 2,000 runs per rule, SQLite read-only, 723 orders / 1,859 items</text>']
    # legend
    lx = w - right - 230
    for i, (name, col) in enumerate([("p50", t["s1"]), ("p95", t["s2"])]):
        svg.append(f'<rect x="{lx + i * 115}" y="28" width="18" height="18" rx="4" fill="{col}"/>'
                   f'<text x="{lx + i * 115 + 26}" y="44" font-size="20" fill="{t["text"]}">{name}</text>')
    # grid
    for v in range(0, int(vmax) + 1):
        x = left + plot_w * v / vmax
        svg.append(f'<line x1="{x}" y1="{top - 10}" x2="{x}" y2="{top + band * len(rows)}" stroke="{t["grid"]}" stroke-width="1"/>'
                   f'<text x="{x}" y="{top + band * len(rows) + 24}" text-anchor="middle" font-size="17" fill="{t["muted"]}">{v} ms</text>')
    for i, (rid, d) in enumerate(rows):
        y0 = top + i * band
        svg.append(f'<text x="{left - 16}" y="{y0 + bar + 6}" text-anchor="end" font-size="20" fill="{t["text"]}" font-family="{html.escape(MONO)}">{rid}</text>')
        for j, (k, col) in enumerate([("p50", t["s1"]), ("p95", t["s2"])]):
            y = y0 + j * (bar + 2)
            bw_ = plot_w * d[k] / vmax
            svg.append(f'<path d="M{left} {y} H{left + bw_ - 4} a4 4 0 0 1 4 4 V{y + bar - 4} a4 4 0 0 1 -4 4 H{left} Z" fill="{col}"/>')
            svg.append(f'<text x="{left + bw_ + 8}" y="{y + bar - 5}" font-size="17" fill="{t["muted"]}">{d[k]:.1f}</text>')
    svg.append(f'<line x1="{left}" y1="{top - 10}" x2="{left}" y2="{top + band * len(rows)}" stroke="{t["muted"]}" stroke-width="1"/>')
    body = f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{html.escape(FONT)}">{"".join(svg)}</svg>'
    return body, w, h


# ---------------------------------------------------------------- demo terminal
def demo(t: dict, resp: dict) -> tuple[str, int, int]:
    w, h = 1000, 690
    term_bg = "#0b0f14"
    req = ('<span style="color:#7ee787">$</span> curl -s localhost:8000/ask -H "content-type: application/json" \\\n'
           '    -d \'{"question": "Quais os 3 produtos mais vendidos em março de 2026?"}\'')
    pretty = json.dumps(resp, ensure_ascii=False, indent=2)
    # keep each list (columns, each row) on one line
    pretty = re.sub(r"\[\s*([^\[\]{}]*?)\s*\]", lambda m: "[" + re.sub(r",\s+", ", ", m.group(1)) + "]", pretty)
    pretty = html.escape(pretty)
    for key in ("rule_id", "title", "params", "routed_by", "columns", "rows", "elapsed_ms", "start", "end", "limit"):
        pretty = pretty.replace(f'&quot;{key}&quot;:', f'<span style="color:#79c0ff">&quot;{key}&quot;</span>:')
    dots = "".join(f'<span style="width:12px;height:12px;border-radius:50%;background:{c};display:inline-block;margin-right:8px"></span>'
                   for c in ("#ff5f57", "#febc2e", "#28c840"))
    body = f"""<div style="padding:16px 24px;box-sizing:border-box;height:100%">
      <div style="background:{term_bg};border:1px solid {t['border']};border-radius:12px;height:100%;overflow:hidden">
        <div style="padding:12px 16px;border-bottom:1px solid #1f2630">{dots}</div>
        <pre class="mono" style="margin:0;padding:18px 22px;color:#e6edf3;font-size:19px;line-height:1.5">{req}\n{pretty}</pre>
      </div></div>"""
    return body, w, h


def render(name: str, body: str, w: int, h: int, mode: str, browser: str, tmp: Path) -> None:
    src = tmp / f"{name}-{mode}.html"
    src.write_text(page(body, w, h, THEMES[mode]), encoding="utf-8")
    out = OUT / f"{name}-{mode}.png"
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--window-size={w},{h}", f"--screenshot={out}", src.as_uri()],
                   check=True, capture_output=True, timeout=60)
    print(out.relative_to(ROOT))


def main() -> None:
    browser = next((b for b in BROWSERS if b and Path(b).exists()), None)
    if not browser:
        sys.exit("No Edge/Chrome found. Set BROWSER=/path/to/chrome")
    OUT.mkdir(parents=True, exist_ok=True)
    bench = json.loads((ROOT / "docs" / "bench.json").read_text())
    resp = json.loads((ROOT / "docs" / "demo-response.json").read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp())
    for mode, t in THEMES.items():
        for name, (body, w, h) in {"banner": banner(t), "architecture": architecture(t), "stats": stats(t, bench),
                                   "latency": latency(t, bench), "demo": demo(t, resp)}.items():
            render(name, body, w, h, mode, browser, tmp)


if __name__ == "__main__":
    main()
