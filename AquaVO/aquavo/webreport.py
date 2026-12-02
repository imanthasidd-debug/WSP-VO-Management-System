"""Self-contained HTML web dashboard (no internet or server needed).

The page is written to a shared folder; anyone on the network opens it in a browser.
Charts are inline SVG, the VO list is searchable with a few lines of plain JavaScript,
and the page follows the viewer's light/dark preference.
"""
from __future__ import annotations

import html
import json
import math
import os
from datetime import date, datetime

from . import logic, theme

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
esc = html.escape


def _ink(hex_color):
    """Readable text colour on top of a filled shape."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return "#0F172A" if (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6 else "#fff"


def _tw(s, px=9.5):
    """Approximate text width in the SVG (Segoe UI)."""
    return len(str(s)) * px * 0.58


def _num(v):
    return f"{v:,.0f}" if abs(v - round(v)) < 1e-9 else f"{v:,.1f}"


def svg_donut(data: dict, colors: dict | None = None, size=220):
    data = {k: v for k, v in data.items() if v > 0}
    total = sum(data.values()) or 1
    r, cx, cy, sw = size * 0.36, size / 2, size / 2, size * 0.16
    circ = 2 * math.pi * r
    off = 0.0
    arcs, vals = [], []
    for i, (label, v) in enumerate(data.items()):
        col = (colors or {}).get(label, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])
        frac = v / total
        arcs.append(f"<circle r='{r:.1f}' cx='{cx}' cy='{cy}' fill='none' stroke='{col}' stroke-width='{sw:.1f}' "
                    f"stroke-dasharray='{frac * circ:.2f} {circ:.2f}' stroke-dashoffset='{-off * circ:.2f}' "
                    f"transform='rotate(-90 {cx} {cy})'><title>{esc(label)}: {v} ({frac * 100:.0f}%)</title></circle>")
        if frac * circ >= _tw(v, 11) + 8:          # value inside the slice when it fits
            a = (off + frac / 2) * 2 * math.pi
            vals.append(f"<text x='{cx + r * math.sin(a):.1f}' y='{cy - r * math.cos(a) + 4:.1f}' text-anchor='middle' "
                        f"class='sv' fill='{_ink(col)}'>{v}</text>")
        off += frac
    arcs += vals
    legend = "".join(
        f"<div class='lg'><span style='background:{(colors or {}).get(l, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])}'></span>"
        f"{esc(l)} <b>{v}</b> <i>{v / total * 100:.0f}%</i></div>" for i, (l, v) in enumerate(data.items()))
    return (f"<div class='donut'><svg viewBox='0 0 {size} {size}' width='{size}' height='{size}'>{''.join(arcs)}"
            f"<text x='{cx}' y='{cy - 2}' text-anchor='middle' class='big'>{sum(data.values())}</text>"
            f"<text x='{cx}' y='{cy + 18}' text-anchor='middle' class='small'>VOs</text></svg><div>{legend}</div></div>")


def svg_bars(categories, sets, stacked=False, height=260, horizontal=False, fmt=None, end_labels=None,
             bar_colors=None, label_w=150, totals=False):
    """sets: [(name, values, colour)]. Values are written on the bars when they fit; stacked bars get
    their total at the end. end_labels overrides that end text; bar_colors colours each bar (one series)."""
    fmt = fmt or _num
    n = len(categories)
    if n == 0:
        return "<div class='muted'>No data</div>"
    if stacked:
        mx = max(sum(max(s[1][i], 0) for s in sets) for i in range(n)) or 1
    else:
        mx = max(max(s[1]) for s in sets) or 1
    out = []
    if horizontal:
        row = 26
        W, L = 760, label_w
        ends = end_labels if end_labels is not None else (
            [fmt(sum(s[1][i] for s in sets)) for i in range(n)] if stacked else [fmt(v) for v in sets[0][1]])
        R = max(40, max((_tw(e) for e in ends), default=0) + 14)
        H = row * n + 30
        for i, cat in enumerate(categories):
            y = 8 + i * row
            out.append(f"<text x='{L - 8}' y='{y + 15}' text-anchor='end' class='ax'>{esc(str(cat)[:int(L / 6.2)])}</text>")
            x = L
            nz = sum(1 for s in sets if s[1][i] > 0)
            for j, (name, vals, col) in enumerate(sets):
                if not stacked and j:
                    break
                col = bar_colors[i] if bar_colors else col
                v = max(vals[i], 0)
                w = (W - L - R) * v / mx
                out.append(f"<rect x='{x:.1f}' y='{y}' width='{w:.1f}' height='{row - 8}' rx='3' fill='{col}'>"
                           f"<title>{esc(str(cat))} · {esc(name)}: {fmt(vals[i])}</title></rect>")
                if stacked and nz > 1 and v and w > _tw(fmt(v)) + 8:
                    out.append(f"<text x='{x + w / 2:.1f}' y='{y + 13}' text-anchor='middle' class='in' "
                               f"fill='{_ink(col)}'>{fmt(v)}</text>")
                x += w
            if ends[i] and (x > L or end_labels is not None):
                out.append(f"<text x='{x + 6:.1f}' y='{y + 13}' class='vl'>{esc(ends[i])}</text>")
        return f"<svg viewBox='0 0 {W} {H}' class='chart'>{''.join(out)}</svg>" + _legend(sets, totals, fmt)
    W, B, L = 760, 30, 34
    H = height
    ph = H - B - 10
    mx *= 1.12                                   # head-room for the value labels
    gw = (W - L - 10) / n
    for t in range(5):
        y = 10 + ph * t / 4
        out.append(f"<line x1='{L}' x2='{W - 10}' y1='{y:.1f}' y2='{y:.1f}' class='grid'/>"
                   f"<text x='{L - 5}' y='{y + 4:.1f}' text-anchor='end' class='ax'>{mx * (1 - t / 4):,.0f}</text>")
    k = len(sets)
    for i, cat in enumerate(categories):
        x0 = L + i * gw
        base = 10 + ph
        if stacked:
            y = base
            for name, vals, col in sets:
                h = ph * max(vals[i], 0) / mx
                y -= h
                out.append(f"<rect x='{x0 + gw * 0.18:.1f}' y='{y:.1f}' width='{gw * 0.64:.1f}' height='{h:.1f}' fill='{col}'>"
                           f"<title>{esc(str(cat))} · {esc(name)}: {fmt(vals[i])}</title></rect>")
            tot = sum(max(s[1][i], 0) for s in sets)
            if tot and _tw(fmt(tot)) <= gw * 0.9:
                out.append(f"<text x='{x0 + gw / 2:.1f}' y='{y - 4:.1f}' text-anchor='middle' class='vl'>{fmt(tot)}</text>")
        else:
            bw = gw * 0.8 / k
            for j, (name, vals, col) in enumerate(sets):
                h = ph * max(vals[i], 0) / mx
                bx = x0 + gw * 0.1 + j * bw
                out.append(f"<rect x='{bx:.1f}' y='{base - h:.1f}' width='{bw * 0.92:.1f}' height='{h:.1f}' "
                           f"rx='2' fill='{col}'><title>{esc(str(cat))} · {esc(name)}: {fmt(vals[i])}</title></rect>")
                if vals[i] > 0 and _tw(fmt(vals[i])) <= (gw * 0.9 if k == 1 else bw + 2):
                    out.append(f"<text x='{bx + bw * 0.46:.1f}' y='{base - h - 4:.1f}' text-anchor='middle' "
                               f"class='vl'>{fmt(vals[i])}</text>")
        if n <= 26 or i % max(1, n // 26) == 0:
            out.append(f"<text x='{x0 + gw / 2:.1f}' y='{H - 12}' text-anchor='middle' class='ax'>{esc(str(cat))}</text>")
    return f"<svg viewBox='0 0 {W} {H}' class='chart'>{''.join(out)}</svg>" + _legend(sets, totals, fmt)


def svg_lines(categories, lines, height=240):
    n = len(categories)
    if n < 2:
        return "<div class='muted'>Not enough data</div>"
    W, B, L = 760, 30, 40
    ph = height - B - 10
    mx = max(max(v) for _, v, _ in lines) or 1
    out = []
    for t in range(5):
        y = 10 + ph * t / 4
        out.append(f"<line x1='{L}' x2='{W - 10}' y1='{y:.1f}' y2='{y:.1f}' class='grid'/>"
                   f"<text x='{L - 5}' y='{y + 4:.1f}' text-anchor='end' class='ax'>{mx * (1 - t / 4):,.0f}</text>")
    step = (W - L - 10) / (n - 1)
    for name, vals, col in lines:
        pts = " ".join(f"{L + i * step:.1f},{10 + ph * (1 - v / mx):.1f}" for i, v in enumerate(vals))
        out.append(f"<polyline points='{pts}' fill='none' stroke='{col}' stroke-width='2.5' stroke-linejoin='round'/>")
        last = vals[-1]
        ex, ey = L + (n - 1) * step, 10 + ph * (1 - last / mx)
        txt = f"{last:,.0f}"
        pw = _tw(txt, 10.5) + 14
        py = ey - 26 if ey - 26 >= 0 else ey + 8
        out.append(f"<circle cx='{ex:.1f}' cy='{ey:.1f}' r='4' fill='{col}'><title>{esc(name)}: {last:,.1f}</title></circle>"
                   f"<rect x='{ex - pw + 4:.1f}' y='{py:.1f}' width='{pw:.1f}' height='18' rx='9' fill='{col}'/>"
                   f"<text x='{ex - pw / 2 + 4:.1f}' y='{py + 13:.1f}' text-anchor='middle' class='in' "
                   f"fill='{_ink(col)}'>{txt}</text>")
    every = max(1, n // 12)
    for i in range(0, n, every):
        out.append(f"<text x='{L + i * step:.1f}' y='{height - 12}' text-anchor='middle' class='ax'>{esc(str(categories[i]))}</text>")
    return f"<svg viewBox='0 0 {W} {height}' class='chart'>{''.join(out)}</svg>" + _legend(lines)


def _legend(sets, totals=False, fmt=_num):
    if len(sets) < 2:
        return ""
    return "<div class='legend'>" + "".join(
        f"<span><i style='background:{c}'></i>{esc(n)}{f' <b>({fmt(sum(v))})</b>' if totals else ''}</span>"
        for n, v, c in sets) + "</div>"


CSS = """
:root{--bg:#EEF3F8;--card:#fff;--text:#0F172A;--muted:#64748B;--border:#DCE4EE;--grid:#EDF2F7;--title:#0B1F3A;--zebra:#F8FBFD}
@media (prefers-color-scheme: dark){:root{--bg:#0E1626;--card:#152036;--text:#E2E8F0;--muted:#94A3B8;--border:#26354F;--grid:#22314B;--title:#F1F5F9;--zebra:#17233A}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px 'Segoe UI',Arial,sans-serif}
header{background:linear-gradient(90deg,#0B1F3A,#0E5A73);color:#fff;padding:18px 28px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}
header h1{margin:0;font-size:22px}header .sub{color:#A5D8E6;font-size:12px}
main{padding:20px 28px;max-width:1500px;margin:auto}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:16px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px;border-left:5px solid var(--c)}
.kpi .l{font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.5px}
.kpi .v{font-size:26px;font-weight:700;color:var(--c)}.kpi .s{font-size:11px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 18px;margin-bottom:16px;overflow:hidden}
.card h2{margin:0 0 2px;font-size:16px;color:var(--title)}.card .hint{color:var(--muted);font-size:12px;margin-bottom:8px}
svg.chart{width:100%;height:auto}.ax{fill:var(--muted);font-size:10px}.grid{stroke:var(--grid)}.in{font-size:10px;font-weight:600}
.vl{fill:var(--title);font-size:9.5px;font-weight:600}.sv{font-size:11px;font-weight:700}.legend b{color:var(--title)}
.big{fill:var(--title);font-size:30px;font-weight:700}.small{fill:var(--muted);font-size:11px}
.donut{display:flex;align-items:center;gap:18px;flex-wrap:wrap}.lg{margin:4px 0;font-size:13px}.lg span{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:7px}
.lg i{color:var(--muted);font-style:normal;margin-left:4px}
.legend{display:flex;gap:16px;justify-content:center;font-size:12px;color:var(--muted)}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
.bar{height:10px;background:var(--grid);border-radius:5px;overflow:hidden}.bar div{height:100%;background:linear-gradient(90deg,#06B6D4,#16A34A)}
table{width:100%;border-collapse:collapse;font-size:12.5px}th{background:var(--zebra);text-align:left;padding:8px;border-bottom:1px solid var(--border);position:sticky;top:0;cursor:pointer}
td{padding:7px 8px;border-bottom:1px solid var(--border);vertical-align:top}tr:nth-child(even) td{background:var(--zebra)}
td.n{text-align:right;white-space:nowrap}.chip{display:inline-block;padding:2px 9px;border-radius:10px;font-size:11px;font-weight:600;white-space:nowrap}
input,select{padding:8px 12px;border:1px solid var(--border);border-radius:18px;background:var(--card);color:var(--text);font:inherit}
.tools{display:flex;gap:10px;flex-wrap:wrap;margin:8px 0}.scroll{max-height:620px;overflow:auto;border:1px solid var(--border);border-radius:10px}
.muted{color:var(--muted)}footer{color:var(--muted);text-align:center;font-size:11px;padding:16px}
"""

JS = """
const rows=[...document.querySelectorAll('#vo tbody tr')];
function f(){const q=document.getElementById('q').value.toLowerCase().split(/\\s+/).filter(Boolean);
const st=document.getElementById('st').value, pj=document.getElementById('pj').value;let n=0;
rows.forEach(r=>{const t=r.dataset.s;const ok=q.every(w=>t.includes(w))&&(!st||r.dataset.st===st)&&(!pj||r.dataset.p===pj);
r.style.display=ok?'':'none';if(ok)n++});document.getElementById('cnt').textContent=n+' of '+rows.length+' VOs';}
['q','st','pj'].forEach(id=>document.getElementById(id).addEventListener('input',f));
document.querySelectorAll('#vo th').forEach((th,i)=>th.addEventListener('click',()=>{const tb=th.closest('table').tBodies[0];
const asc=th.dataset.a!=='1';th.dataset.a=asc?'1':'0';const rs=[...tb.rows];
rs.sort((a,b)=>{const x=a.cells[i].dataset.v??a.cells[i].textContent,y=b.cells[i].dataset.v??b.cells[i].textContent;
const nx=parseFloat(x),ny=parseFloat(y);const c=(!isNaN(nx)&&!isNaN(ny))?nx-ny:x.localeCompare(y);return asc?c:-c});
rs.forEach(r=>tb.appendChild(r))}));f();
"""


def build_html(vos, scope="All VOs"):
    k = logic.kpis(vos)
    today = date.today()
    sc = logic.status_counts(vos)
    hist = logic.age_histogram(vos)
    yr = max([v["_year"] for v in vos if v["_year"]] or [today.year])
    rec, voc, appr = logic.monthly_summary(vos, yr)
    labels, open_n, _ = logic.backlog_trend(vos, yr)
    pv = [(s, a, n) for s, (a, n) in logic.pending_value_by_status(vos).items() if n]
    ps = sorted(logic.project_summary(vos), key=lambda r: -r["count"])
    sd = logic.stage_durations(vos)
    total = k["total"] or 1
    pct = k["approved"] / total * 100
    kpi = [("Total VOs", k["total"], f"{len({v.get('project') for v in vos})} projects", "#12305A"),
           ("Approved by GM", k["approved"], f"{pct:.0f}% of all", "#16A34A"),
           ("In progress", k["pending"], f"avg {k['avg_age']:.0f} days pending", "#2563EB"),
           ("Files at PMU", k["pmu"], "returned for correction", "#EA580C"),
           ("At QS Section", k["qs"], "awaiting signatures", "#0D9488"),
           (f"Overdue > {logic.OVERDUE_DAYS} d", k["overdue"], f"{k['ministry']} need Ministry referral", "#DC2626"),
           ("Submitted (LKR)", logic.fmt_mn(k["submitted"]), f"approved {logic.fmt_mn(k['approved_amt'])}", "#4F46E5")]
    kpi_html = "".join(f"<div class='kpi' style='--c:{c}'><div class='l'>{esc(l)}</div><div class='v'>{v}</div>"
                       f"<div class='s'>{esc(s)}</div></div>" for l, v, s, c in kpi)
    rows = []
    for v in sorted(vos, key=lambda v: v.get("received_date") or "", reverse=True):
        col = logic.STATUS_COLORS[v["_status"]]
        s = esc(logic.search_text(v))
        rows.append(
            f"<tr data-s='{s}' data-st='{esc(v['_status'])}' data-p='{esc(v.get('project') or '')}'>"
            f"<td data-v='{v.get('received_date') or ''}'>{esc(logic.fmt_date(v.get('received_date')))}</td>"
            f"<td>{esc(v.get('project') or '')}</td><td>{esc(logic.vo_reference(v))}</td>"
            f"<td>{esc((v.get('subject') or '')[:160])}</td>"
            f"<td class='n' data-v='{logic.to_num(v.get('amt_lkr')) or 0}'>{logic.fmt_money(v.get('amt_lkr'))}</td>"
            f"<td><span class='chip' style='background:{col}22;color:{col}'>{esc(v['_status'])}</span></td>"
            f"<td class='n' data-v='{v['_days'] if v['_days'] is not None else -1}'>{'' if v['_days'] is None else v['_days']}</td></tr>")
    opts_st = "".join(f"<option>{esc(s)}</option>" for s, n in sc.items() if n)
    opts_pj = "".join(f"<option>{esc(p)}</option>" for p in sorted({v.get('project') for v in vos if v.get('project')}))
    backlog = svg_lines([f"{d:%d %b}" for d in labels], [("Open VOs", open_n, "#2563EB")]) if labels else ""
    val = svg_bars([s for s, _, _ in pv], [("LKR Mn", [a / 1e6 for _, a, _ in pv], "#7C3AED")], horizontal=True,
                   end_labels=[f"{a / 1e6:,.1f} Mn · {n} VO{'s' if n != 1 else ''}" for _, a, n in pv],
                   bar_colors=[logic.STATUS_COLORS.get(s, "#7C3AED") for s, _, _ in pv], label_w=190,
                   fmt=lambda v: f"{v:,.1f}") if pv else "<div class='muted'>Nothing awaiting approval</div>"
    pv_tot = f"LKR {sum(a for _, a, _ in pv) / 1e6:,.1f} Mn in {sum(n for _, _, n in pv)} VOs"
    body = f"""
<header><svg width='46' height='46' viewBox='0 0 46 46'><rect width='46' height='46' rx='11' fill='#0E7490'/>
<path d='M23 7 C26 13 33 20 33 27 A10 10 0 0 1 13 27 C13 20 20 13 23 7Z' fill='#67E8F9'/>
<path d='M18.5 27 l3 3 6-7' stroke='#fff' stroke-width='2.6' fill='none' stroke-linecap='round'/></svg>
<div><h1>{theme.APP_NAME} · Variation Order Dashboard</h1>
<div class='sub'>{theme.ORG_NAME} · {esc(scope)} · updated {datetime.now():%d %b %Y %H:%M}</div></div></header>
<main>
<div class='kpis'>{kpi_html}</div>
<div class='card'><h2>Overall approval progress – {pct:.1f}%</h2><div class='hint'>{k['approved']} of {k['total']} VOs approved ·
average approval cycle {k['avg_cycle']:.0f} days</div><div class='bar'><div style='width:{pct:.1f}%'></div></div></div>
<div class='grid2'>
<div class='card'><h2>VOs by file status</h2><div class='hint'>Where every VO currently sits.</div>{svg_donut(sc, logic.STATUS_COLORS)}</div>
<div class='card'><h2>Pending approval duration</h2><div class='hint'>Days since receipt for VOs not yet approved by GM.</div>
{svg_bars(list(hist.keys()), [("VOs", list(hist.values()), "#06B6D4")], height=240)}</div>
<div class='card'><h2>Monthly activity {yr}</h2><div class='hint'>Received, taken to VOC, approved by GM (totals for the year in brackets).</div>
{svg_bars(MONTHS, [("Received", rec, "#0E7490"), ("Taken to VOC", voc, "#F59E0B"), ("Approved", appr, "#16A34A")], totals=True)}</div>
<div class='card'><h2>Backlog trend {yr}</h2><div class='hint'>Open VOs at the end of each week.</div>{backlog}</div>
<div class='card'><h2>Value awaiting approval by stage</h2><div class='hint'>Submitted value not yet approved by GM, by current file
status – {pv_tot}.</div>{val}</div>
<div class='card'><h2>Average days per stage</h2><div class='hint'>Where files wait the longest.</div>
{svg_bars(list(sd.keys()), [("Avg days", [round(a, 1) for a, _ in sd.values()], "#7C3AED")], horizontal=True, label_w=210,
          fmt=lambda v: f"{v:,.1f} d")}</div>
</div>
<div class='card'><h2>Project progress</h2><div class='hint'>Approved vs in-progress VOs per project.</div>
{svg_bars([r['project'] for r in ps], [("Approved", [r['approved_n'] for r in ps], "#16A34A"), ("In progress", [r['pending_n'] for r in ps], "#F59E0B")], stacked=True, horizontal=True, totals=True)}</div>
<div class='card'><h2>All Variation Orders</h2>
<div class='tools'><input id='q' placeholder='Search VO no., project, subject…' style='flex:1;min-width:220px'>
<select id='st'><option value=''>All statuses</option>{opts_st}</select><select id='pj'><option value=''>All projects</option>{opts_pj}</select>
<span id='cnt' class='muted' style='align-self:center'></span></div>
<div class='scroll'><table id='vo'><thead><tr><th>Received</th><th>Project</th><th>VO</th><th>Subject</th><th>Amount (LKR)</th>
<th>Status</th><th>Days</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></div>
</main><footer>Read-only snapshot published by {theme.APP_NAME} v{theme.VERSION}. Open WSP VO Management System to make changes.</footer>"""
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{theme.APP_NAME} Dashboard</title><style>{CSS}</style></head><body>{body}<script>{JS}</script></body></html>")


WEB_FILE = "WSP VO Dashboard.html"
WEB_FILE_OLD = "AquaVO Dashboard.html"      # earlier name – turned into a link to the new page


def publish(folder, vos, scope="All VOs") -> str:
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, WEB_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(build_html(vos, scope))
    os.replace(tmp, path)
    old = os.path.join(folder, WEB_FILE_OLD)
    if os.path.exists(old):   # bookmarks to the old page keep working
        try:
            with open(old, "w", encoding="utf-8") as f:
                f.write("<!doctype html><meta charset='utf-8'>"
                        f"<meta http-equiv='refresh' content='0; url={WEB_FILE.replace(' ', '%20')}'>"
                        f"<title>{theme.APP_NAME}</title><p>The dashboard has moved to "
                        f"<a href='{WEB_FILE.replace(' ', '%20')}'>{WEB_FILE}</a>.</p>")
        except OSError:
            pass
    return path
