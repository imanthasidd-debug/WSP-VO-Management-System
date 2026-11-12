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


def svg_donut(data: dict, colors: dict | None = None, size=220):
    data = {k: v for k, v in data.items() if v > 0}
    total = sum(data.values()) or 1
    r, cx, cy, sw = size * 0.36, size / 2, size / 2, size * 0.16
    circ = 2 * math.pi * r
    off = 0.0
    arcs = []
    for i, (label, v) in enumerate(data.items()):
        col = (colors or {}).get(label, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])
        frac = v / total
        arcs.append(f"<circle r='{r:.1f}' cx='{cx}' cy='{cy}' fill='none' stroke='{col}' stroke-width='{sw:.1f}' "
                    f"stroke-dasharray='{frac * circ:.2f} {circ:.2f}' stroke-dashoffset='{-off * circ:.2f}' "
                    f"transform='rotate(-90 {cx} {cy})'><title>{esc(label)}: {v} ({frac * 100:.0f}%)</title></circle>")
        off += frac
    legend = "".join(
        f"<div class='lg'><span style='background:{(colors or {}).get(l, theme.CHART_SERIES[i % len(theme.CHART_SERIES)])}'></span>"
        f"{esc(l)} <b>{v}</b> <i>{v / total * 100:.0f}%</i></div>" for i, (l, v) in enumerate(data.items()))
    return (f"<div class='donut'><svg viewBox='0 0 {size} {size}' width='{size}' height='{size}'>{''.join(arcs)}"
            f"<text x='{cx}' y='{cy - 2}' text-anchor='middle' class='big'>{sum(data.values())}</text>"
            f"<text x='{cx}' y='{cy + 18}' text-anchor='middle' class='small'>VOs</text></svg><div>{legend}</div></div>")


def svg_bars(categories, sets, stacked=False, height=260, horizontal=False):
    """sets: [(name, values, colour)]"""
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
        W, L = 760, 150
        H = row * n + 30
        for i, cat in enumerate(categories):
            y = 8 + i * row
            out.append(f"<text x='{L - 8}' y='{y + 15}' text-anchor='end' class='ax'>{esc(str(cat))[:22]}</text>")
            x = L
            for name, vals, col in sets:
                v = max(vals[i], 0)
                w = (W - L - 40) * v / mx
                if stacked:
                    out.append(f"<rect x='{x:.1f}' y='{y}' width='{w:.1f}' height='{row - 8}' rx='3' fill='{col}'>"
                               f"<title>{esc(str(cat))} · {esc(name)}: {vals[i]:,.0f}</title></rect>")
                    if w > 22:
                        out.append(f"<text x='{x + w / 2:.1f}' y='{y + 13}' text-anchor='middle' class='in'>{vals[i]:,.0f}</text>")
                    x += w
            if not stacked:
                v = sets[0][1][i]
                w = (W - L - 60) * max(v, 0) / mx
                out.append(f"<rect x='{L}' y='{y}' width='{w:.1f}' height='{row - 8}' rx='3' fill='{sets[0][2]}'>"
                           f"<title>{esc(str(cat))}: {v:,.1f}</title></rect>"
                           f"<text x='{L + w + 6:.1f}' y='{y + 13}' class='ax'>{v:,.1f}</text>")
        return f"<svg viewBox='0 0 {W} {H}' class='chart'>{''.join(out)}</svg>" + _legend(sets)
    W, B, L = 760, 30, 34
    H = height
    ph = H - B - 10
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
                           f"<title>{esc(str(cat))} · {esc(name)}: {vals[i]:,.0f}</title></rect>")
        else:
            bw = gw * 0.8 / k
            for j, (name, vals, col) in enumerate(sets):
                h = ph * max(vals[i], 0) / mx
                out.append(f"<rect x='{x0 + gw * 0.1 + j * bw:.1f}' y='{base - h:.1f}' width='{bw * 0.92:.1f}' height='{h:.1f}' "
                           f"rx='2' fill='{col}'><title>{esc(str(cat))} · {esc(name)}: {vals[i]:,.0f}</title></rect>")
        if n <= 26 or i % max(1, n // 26) == 0:
            out.append(f"<text x='{x0 + gw / 2:.1f}' y='{H - 12}' text-anchor='middle' class='ax'>{esc(str(cat))}</text>")
    return f"<svg viewBox='0 0 {W} {H}' class='chart'>{''.join(out)}</svg>" + _legend(sets)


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
        out.append(f"<circle cx='{L + (n - 1) * step:.1f}' cy='{10 + ph * (1 - last / mx):.1f}' r='4' fill='{col}'>"
                   f"<title>{esc(name)}: {last:,.1f}</title></circle>")
    every = max(1, n // 12)
    for i in range(0, n, every):
        out.append(f"<text x='{L + i * step:.1f}' y='{height - 12}' text-anchor='middle' class='ax'>{esc(str(categories[i]))}</text>")
    return f"<svg viewBox='0 0 {W} {height}' class='chart'>{''.join(out)}</svg>" + _legend(lines)


def _legend(sets):
    if len(sets) < 2:
        return ""
    return "<div class='legend'>" + "".join(f"<span><i style='background:{c}'></i>{esc(n)}</span>" for n, _, c in sets) + "</div>"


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
svg.chart{width:100%;height:auto}.ax{fill:var(--muted);font-size:10px}.grid{stroke:var(--grid)}.in{fill:#fff;font-size:10px;font-weight:600}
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
    labels, open_n, appr_val = logic.backlog_trend(vos, yr)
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
    val = svg_lines([f"{d:%d %b}" for d in labels], [("Approved value (LKR Mn)", appr_val, "#16A34A")]) if labels else ""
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
<div class='card'><h2>Monthly activity {yr}</h2><div class='hint'>Received, taken to VOC, approved by GM.</div>
{svg_bars(MONTHS, [("Received", rec, "#0E7490"), ("Taken to VOC", voc, "#F59E0B"), ("Approved", appr, "#16A34A")])}</div>
<div class='card'><h2>Backlog trend {yr}</h2><div class='hint'>Open VOs at the end of each week.</div>{backlog}</div>
<div class='card'><h2>Cumulative approved value {yr}</h2><div class='hint'>LKR million, approved by GM.</div>{val}</div>
<div class='card'><h2>Average days per stage</h2><div class='hint'>Where files wait the longest.</div>
{svg_bars(list(sd.keys()), [("Avg days", [round(a, 1) for a, _ in sd.values()], "#7C3AED")], horizontal=True)}</div>
</div>
<div class='card'><h2>Project progress</h2><div class='hint'>Approved vs in-progress VOs per project.</div>
{svg_bars([r['project'] for r in ps], [("Approved", [r['approved_n'] for r in ps], "#16A34A"), ("In progress", [r['pending_n'] for r in ps], "#F59E0B")], stacked=True, horizontal=True)}</div>
<div class='card'><h2>All Variation Orders</h2>
<div class='tools'><input id='q' placeholder='Search VO no., project, subject…' style='flex:1;min-width:220px'>
<select id='st'><option value=''>All statuses</option>{opts_st}</select><select id='pj'><option value=''>All projects</option>{opts_pj}</select>
<span id='cnt' class='muted' style='align-self:center'></span></div>
<div class='scroll'><table id='vo'><thead><tr><th>Received</th><th>Project</th><th>VO</th><th>Subject</th><th>Amount (LKR)</th>
<th>Status</th><th>Days</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></div>
</main><footer>Read-only snapshot published by {theme.APP_NAME} v{theme.VERSION}. Open AquaVO to make changes.</footer>"""
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{theme.APP_NAME} Dashboard</title><style>{CSS}</style></head><body>{body}<script>{JS}</script></body></html>")


WEB_FILE = "AquaVO Dashboard.html"


def publish(folder, vos, scope="All VOs") -> str:
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, WEB_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(build_html(vos, scope))
    os.replace(tmp, path)
    return path
