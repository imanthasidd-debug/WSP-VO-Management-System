"""Business rules for Variation Order tracking.

This module ports the logic of the original Excel macros (CreateVODashboard,
ExtractQSSectionVOs, ExtractPMUSectionVOs, ExtractReturnedPMUSectionVOs,
GenerateWeeklyVOSummary, GenerateProjectVOSummary, SearchVOByNumber) into
plain Python so it can be reused by the UI, reports and exports.
"""
from __future__ import annotations

from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------------------
# Field catalogue: (key, label, kind, excel column in the tracker sheet)
# ---------------------------------------------------------------------------
FIELDS = [
    ("received_date", "VO Received by WSP", "date", 1),
    ("project", "Project", "text", 2),
    ("location", "Location", "text", 3),
    ("contract_no", "Contract No.", "text", 4),
    ("contractor", "Contractor (M/s)", "text", 5),
    ("vo_no", "VO No.", "text", 6),
    ("vo_type", "VO Type", "text", 7),
    ("vo_type_no", "VO Type No.", "text", 8),
    ("subject", "Subject of the Variation Order", "text", 9),
    ("amt_lkr", "Submitted Amount (LKR)", "money", 10),
    ("amt_usd", "Submitted Amount (USD)", "money", 11),
    ("amt_jpy", "Submitted Amount (JPY)", "money", 12),
    ("cqs_copy", "CQS – VOC Member Copy", "date", 13),
    ("agm_copy", "AGM (P&D W/NC/SE) – VOC Member Copy", "date", 14),
    ("dgm_copy", "DGM (F / COS) – VOC Member Copy", "date", 15),
    ("voc_date", "VOC Meeting Date", "date", 16),
    ("pmu_return", "Returned to PMU for Correction", "date", 17),
    ("pmu_back", "Corrected VO Received from PMU", "date", 18),
    ("appr_lkr", "Approved Amount (LKR)", "money", 19),
    ("appr_usd", "Approved Amount (USD)", "money", 20),
    ("appr_jpy", "Approved Amount (JPY)", "money", 21),
    ("sig_cqs", "Sent for Signature – CQS", "date", 22),
    ("sig_agm", "Sent for Signature – AGM (P&D W/NC/SE)", "date", 23),
    ("sig_dgm_f", "Sent for Signature – DGM (F/COS/PC/CAM)", "date", 24),
    ("sig_dgm_pd", "Sent for Signature – DGM (P&D)", "date", 25),
    ("sig_dgm_wsp", "Sent for Signature – DGM (WSP)", "date", 26),
    ("sign_return", "Returned to PMU while Signing", "date", 27),
    ("sig_addl_gm", "Sent for Signature – Addl. GM (WSP)", "date", 28),
    ("sig_gm", "Sent for Signature – GM", "date", 29),
    ("cum_pct", "Cumulative % Increased", "pct", 30),
    ("ministry_date", "File Sent to Ministry (Cum. > 7.5%)", "date", 31),
    ("sent_pmu", "Approved VO Sent to PMU", "date", 32),
]
FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABEL = {f[0]: f[1] for f in FIELDS}
FIELD_KIND = {f[0]: f[2] for f in FIELDS}
DATE_FIELDS = [f[0] for f in FIELDS if f[2] == "date"]
MONEY_FIELDS = [f[0] for f in FIELDS if f[2] == "money"]
COL_TO_KEY = {f[3]: f[0] for f in FIELDS}
NA_ALLOWED = {"dgm_copy", "sign_return", "ministry_date", "pmu_return", "pmu_back"}

# Original Excel headers (used for round-trip export compatible with the macros)
EXCEL_HEADERS = [
    "VO Received  by WSP Date", "Project ", "Location", "Contract No. ", "Contractor\nM/s",
    "VO No. ", "VO Type", "VO  Type No. ", "Subject of the Variation Order",
    "Amount \n( Submitted)\nLKR", "Amount \n( Submitted)\nUSD", "Amount \n( Submitted)\nJPY",
    " CQS \nVOC Member\n(Copy)", " AGM (P&D -W/NC/SE)\nVOC Member \n(Copy)",
    " DGM \n(F / COS) \nVOC Member\n(Copy)", "VOC Meeting Date",
    "If any correction to be done VO returned to PMU ",
    "After corrected VOC's Comments VO Received from PMU",
    "Approved Amount \nLKR", "Approved Amount  \nUSD", "Approved Amount  \nJPY",
    "Approved VO Sent for Signature  \nCQS", "Approved VO Sent for Signature  AGM (P&D-W/NE/SE)",
    "Approved VO Sent for Signature \nDGM \n(F /COS/ PC/CAM)", "Approved VO Sent for Signature  \nDGM (P&D)",
    "Approved VO Sent for Signature  \nDGM (WSP)", "Returned Files to PMU",
    "Approved VO Sent for Signature\n Addl.GM (WSP)", "Approved VO Sent for Signature \nGM ",
    "Cumulative Percentage Increased\n%", "If  Cum: Persentage Increased 7.5% File send to Ministry",
    "Approved VO Sent to PMU", "File Status", "Time Duration for approving",
]

# ---------------------------------------------------------------------------
# Status definitions (same priority order as the CreateVODashboard macro)
# ---------------------------------------------------------------------------
APPROVED = "Approved by GM"
RECOMMENDED = "Recommended by Addl. GM (WSP)"
SIGN_RETURN = "Returned to PMU while Signing"
SIGNING = "Signing"
WSP_CORR = "Corrected – Back at WSP"
PMU_RETURN = "Returned to PMU after Meeting"
MEETING = "Taken for the Meeting"
CHECKING = "Checking"
RECEIVED = "Received at WSP"

STATUS_ORDER = [RECEIVED, CHECKING, MEETING, PMU_RETURN, WSP_CORR, SIGNING,
                SIGN_RETURN, RECOMMENDED, APPROVED]

STATUS_COLORS = {
    RECEIVED: "#64748B",
    CHECKING: "#0891B2",
    MEETING: "#D97706",
    PMU_RETURN: "#EA580C",
    WSP_CORR: "#7C3AED",
    SIGNING: "#2563EB",
    SIGN_RETURN: "#DC2626",
    RECOMMENDED: "#0D9488",
    APPROVED: "#16A34A",
}

# Stepper stages shown in the UI
STAGES = ["Received", "Checking", "VOC Meeting", "PMU Correction", "Signing", "Addl. GM", "GM Approved"]
STATUS_STEP = {
    RECEIVED: 0, CHECKING: 1, MEETING: 2, PMU_RETURN: 3, WSP_CORR: 3,
    SIGNING: 4, SIGN_RETURN: 4, RECOMMENDED: 5, APPROVED: 6,
}

AGE_BINS = [("≤20", 0, 20), ("21-30", 21, 30), ("31-40", 31, 40), ("41-50", 41, 50),
            ("51-70", 51, 70), ("71-80", 71, 80), ("81-100", 81, 100),
            ("101-120", 101, 120), (">120", 121, 10 ** 9)]

DEFAULT_OVERDUE_DAYS = 120
DEFAULT_MINISTRY_PCT = 7.5
# Active thresholds (shared settings stored in the database, set by the app at load)
OVERDUE_DAYS = DEFAULT_OVERDUE_DAYS
MINISTRY_PCT = DEFAULT_MINISTRY_PCT


def set_thresholds(overdue=None, ministry=None):
    global OVERDUE_DAYS, MINISTRY_PCT
    if overdue:
        OVERDUE_DAYS = int(overdue)
    if ministry:
        MINISTRY_PCT = float(ministry)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def has(v) -> bool:
    """True when a cell holds a real value. 'n/a' counts as *not* set."""
    if v is None:
        return False
    s = str(v).strip()
    return s != "" and s.lower() not in ("n/a", "na", "-")


def to_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S",
                "%d %b %Y", "%d.%m.%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def iso(d) -> str | None:
    d = to_date(d)
    return d.isoformat() if d else None


def fmt_date(v) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, str) and v.strip().lower() == "n/a":
        return "n/a"
    d = to_date(v)
    return d.strftime("%d %b %Y") if d else str(v)


def to_num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").replace("LKR", "").replace("Rs.", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def fmt_money(v, decimals=2) -> str:
    n = to_num(v)
    if n is None:
        return ""
    return f"{n:,.{decimals}f}"


def fmt_mn(v) -> str:
    n = to_num(v) or 0.0
    if abs(n) >= 1e9:
        return f"{n / 1e9:,.2f} Bn"
    return f"{n / 1e6:,.1f} Mn"


def norm_type(t) -> str:
    s = (t or "").strip().rstrip(":").strip()
    mapping = {"ps": "PS", "ssr": "SSR", "ewo": "EWO", "eot": "EOT", "vo": "VO",
               "claim": "Claim", "omission": "Omission", "price adj": "Price Adj."}
    return mapping.get(s.lower(), s)


# ---------------------------------------------------------------------------
# Derived values
# ---------------------------------------------------------------------------
def compute_status(vo: dict) -> str:
    if has(vo.get("sig_gm")):
        return APPROVED
    if has(vo.get("sig_addl_gm")):
        return RECOMMENDED
    if has(vo.get("sign_return")):
        return SIGN_RETURN
    if any(has(vo.get(k)) for k in ("sig_dgm_wsp", "sig_dgm_pd", "sig_dgm_f", "sig_agm", "sig_cqs")):
        return SIGNING
    if has(vo.get("pmu_back")):
        return WSP_CORR
    if has(vo.get("pmu_return")):
        return PMU_RETURN
    if has(vo.get("voc_date")):
        return MEETING
    if any(has(vo.get(k)) for k in ("dgm_copy", "agm_copy", "cqs_copy")):
        return CHECKING
    return RECEIVED


def in_qs_section(vo) -> bool:
    """Macro ExtractQSSectionVOs: col 22 set, cols 23–29 blank."""
    return has(vo.get("sig_cqs")) and not any(
        has(vo.get(COL_TO_KEY[c])) for c in range(23, 30))


def in_pmu_section(vo) -> bool:
    """Macro ExtractPMUSectionVOs: col 17 set, cols 18–29 blank."""
    return has(vo.get("pmu_return")) and not any(
        has(vo.get(COL_TO_KEY[c])) for c in range(18, 30))


def in_returned_pmu(vo) -> bool:
    """Macro ExtractReturnedPMUSectionVOs: col 27 set, cols 28–32 blank."""
    if not has(vo.get("sign_return")):
        return False
    for c in range(28, 33):
        k = COL_TO_KEY[c]
        v = vo.get(k)
        if k == "cum_pct":
            if v not in (None, ""):
                return False
        elif has(v):
            return False
    return True


def awaiting_meeting(vo) -> bool:
    return not has(vo.get("voc_date"))


def enrich(vo: dict, today: date | None = None, overdue_days=None, ministry_pct=None) -> dict:
    """Adds computed keys (prefixed with _) to a VO record."""
    today = today or date.today()
    overdue_days = overdue_days or OVERDUE_DAYS
    ministry_pct = ministry_pct or MINISTRY_PCT
    st = compute_status(vo)
    vo["_status"] = st
    vo["_step"] = STATUS_STEP[st]
    vo["_progress"] = round(STATUS_STEP[st] / (len(STAGES) - 1) * 100)
    rd = to_date(vo.get("received_date"))
    gm = to_date(vo.get("sig_gm"))
    vo["_year"] = rd.year if rd else None
    vo["_age"] = (today - rd).days if (rd and not gm) else None
    vo["_cycle"] = (gm - rd).days if (rd and gm) else None
    vo["_days"] = vo["_age"] if vo["_age"] is not None else vo["_cycle"]
    vo["_pending"] = st != APPROVED
    vo["_overdue"] = bool(vo["_age"] is not None and vo["_age"] > overdue_days)
    pct = to_num(vo.get("cum_pct"))
    if pct is not None and abs(pct) <= 1.5:   # stored as a fraction (0.0977)
        pct_val = pct * 100
    else:
        pct_val = pct
    vo["_pct"] = pct_val
    vo["_pct_src"] = "entered" if pct_val is not None else None
    vo["_ministry"] = bool(pct_val is not None and pct_val > ministry_pct)
    vo["_issues"] = validate(vo)
    vo["_month"] = rd.month if rd else None
    vo["_qs"] = in_qs_section(vo)
    vo["_pmu"] = in_pmu_section(vo)
    vo["_ret_pmu"] = in_returned_pmu(vo)
    vo["_await_voc"] = awaiting_meeting(vo)
    vo["_type"] = norm_type(vo.get("vo_type"))
    vo["_vo_ref"] = vo_reference(vo)
    return vo


def vo_reference(vo) -> str:
    parts = []
    if has(vo.get("vo_no")):
        parts.append(f"VO {vo['vo_no']}")
    t = norm_type(vo.get("vo_type"))
    if t:
        parts.append(f"{t} {vo.get('vo_type_no') or ''}".strip())
    return " · ".join(parts)


# ---------------------------------------------------------------------------
# Aggregations used by the dashboard / reports
# ---------------------------------------------------------------------------
def kpis(vos):
    total = len(vos)
    approved = sum(1 for v in vos if v["_status"] == APPROVED)
    pmu = sum(1 for v in vos if v["_status"] in (PMU_RETURN, SIGN_RETURN))
    return {
        "total": total,
        "approved": approved,
        "pending": total - approved,
        "pmu": pmu,
        "qs": sum(1 for v in vos if v["_qs"]),
        "await_voc": sum(1 for v in vos if v["_await_voc"]),
        "overdue": sum(1 for v in vos if v["_overdue"]),
        "ministry": sum(1 for v in vos if v["_ministry"]),
        "submitted": sum(to_num(v.get("amt_lkr")) or 0 for v in vos),
        "approved_amt": sum(approved_value(v) for v in vos if v["_status"] == APPROVED),
        "avg_cycle": _avg([v["_cycle"] for v in vos if v["_cycle"] is not None]),
        "avg_age": _avg([v["_age"] for v in vos if v["_age"] is not None]),
    }


def approved_value(v) -> float:
    """Approved LKR amount when recorded, otherwise the submitted amount."""
    a = to_num(v.get("appr_lkr"))
    if a is None:
        a = to_num(v.get("amt_lkr"))
    return a or 0.0


def _avg(lst):
    lst = [x for x in lst if x is not None]
    return sum(lst) / len(lst) if lst else 0.0


def status_counts(vos):
    c = Counter(v["_status"] for v in vos)
    return OrderedDict((s, c.get(s, 0)) for s in STATUS_ORDER)


def age_histogram(vos):
    counts = OrderedDict((b[0], 0) for b in AGE_BINS)
    for v in vos:
        a = v["_age"]
        if a is None:
            continue
        for label, lo, hi in AGE_BINS:
            if a <= hi:
                counts[label] += 1
                break
    return counts


def pending_value_by_status(vos):
    """(submitted LKR, number of VOs) not yet approved by GM, per current file status in workflow order."""
    out = OrderedDict((s, [0.0, 0]) for s in STATUS_ORDER if s != APPROVED)
    for v in vos:
        acc = out.get(v["_status"])
        if acc is not None:
            acc[0] += to_num(v.get("amt_lkr")) or 0.0
            acc[1] += 1
    return OrderedDict((s, (a, n)) for s, (a, n) in out.items())


def type_counts(vos):
    c = Counter(v["_type"] or "Other" for v in vos)
    return OrderedDict(c.most_common())


def project_summary(vos):
    """Port of GenerateProjectVOSummary + extra columns."""
    d = OrderedDict()
    for v in vos:
        p = (v.get("project") or "").strip()
        if not p:
            continue
        r = d.setdefault(p, {"project": p, "count": 0, "approved_n": 0, "approved": 0.0,
                             "pending": 0.0, "cycles": []})
        r["count"] += 1
        if v["_status"] == APPROVED:
            r["approved_n"] += 1
            r["approved"] += approved_value(v)
        else:
            r["pending"] += to_num(v.get("amt_lkr")) or 0.0
        if v["_cycle"] is not None:
            r["cycles"].append(v["_cycle"])
    out = []
    for r in d.values():
        r["total"] = r["approved"] + r["pending"]
        r["pct"] = (r["approved"] / r["total"] * 100) if r["total"] > 0 else 0.0
        r["avg_cycle"] = _avg(r.pop("cycles"))
        r["pending_n"] = r["count"] - r["approved_n"]
        out.append(r)
    return out


def iso_week(d: date) -> int:
    return d.isocalendar()[1]


def weekly_summary(vos, year: int):
    """Port of GenerateWeeklyVOSummary (ISO weeks, Monday start)."""
    rec = [0] * 54
    voc = [0] * 54
    appr = [0] * 54
    for v in vos:
        for key, arr in (("received_date", rec), ("voc_date", voc), ("sig_gm", appr)):
            d = to_date(v.get(key))
            if d and d.isocalendar()[0] == year:
                arr[iso_week(d)] += 1
    return rec[1:53], voc[1:53], appr[1:53]


def monthly_summary(vos, year: int | None):
    """Counts per month: received, taken to VOC, approved by GM."""
    rec = [0] * 12
    voc = [0] * 12
    appr = [0] * 12
    for v in vos:
        for key, arr in (("received_date", rec), ("voc_date", voc), ("sig_gm", appr)):
            d = to_date(v.get(key))
            if d and (year is None or d.year == year):
                arr[d.month - 1] += 1
    return rec, voc, appr


STAGE_SPANS = [
    ("Receipt → VOC Meeting", "received_date", "voc_date"),
    ("VOC Meeting → Sent for Signature", "voc_date", "sig_cqs"),
    ("CQS → AGM Signature", "sig_cqs", "sig_agm"),
    ("AGM → Addl. GM (WSP)", "sig_agm", "sig_addl_gm"),
    ("Addl. GM → GM Approval", "sig_addl_gm", "sig_gm"),
]


def stage_durations(vos):
    """Average days spent between workflow milestones (bottleneck analysis)."""
    out = OrderedDict()
    for label, a, b in STAGE_SPANS:
        vals = []
        for v in vos:
            da, db = to_date(v.get(a)), to_date(v.get(b))
            if da and db and db >= da:
                vals.append((db - da).days)
        out[label] = (_avg(vals), len(vals))
    return out


def search_text(vo) -> str:
    keys = ("project", "location", "contract_no", "contractor", "vo_no", "vo_type",
            "vo_type_no", "subject", "remarks")
    return " ".join(str(vo.get(k) or "") for k in keys).lower() + " " + vo.get("_status", "").lower()


# ---------------------------------------------------------------------------
# Data quality – workflow date order checks
# ---------------------------------------------------------------------------
DATE_RULES = [
    ("received_date", "cqs_copy"), ("received_date", "agm_copy"), ("received_date", "voc_date"),
    ("voc_date", "pmu_return"), ("pmu_return", "pmu_back"), ("voc_date", "sig_cqs"),
    ("sig_cqs", "sig_agm"), ("sig_agm", "sig_addl_gm"), ("sig_addl_gm", "sig_gm"),
    ("sig_cqs", "sig_gm"), ("sig_gm", "sent_pmu"), ("received_date", "sig_gm"),
]


def validate(vo) -> list[str]:
    """Returns human readable warnings for dates that are out of workflow order."""
    out = []
    for a, b in DATE_RULES:
        da, db_ = to_date(vo.get(a)), to_date(vo.get(b))
        if da and db_ and db_ < da:
            out.append(f"'{FIELD_LABEL[b]}' ({fmt_date(db_)}) is before '{FIELD_LABEL[a]}' ({fmt_date(da)})")
    rd = to_date(vo.get("received_date"))
    if rd and rd > date.today() + timedelta(days=1):
        out.append("Received date is in the future")
    return out


# ---------------------------------------------------------------------------
# Contracts – automatic cumulative % increase
# ---------------------------------------------------------------------------
import re as _re


def norm_key(s) -> str:
    return _re.sub(r"\s+", "", str(s or "")).upper()


def apply_contracts(vos, contracts):
    """Calculates the cumulative % increase per contract from its original value.
    An entered 'Cumulative %' always wins; otherwise the calculated figure is used."""
    cmap = {norm_key(c["contract_no"]): c for c in contracts if c.get("contract_no")}
    approved_tot = defaultdict(float)
    for v in vos:
        v["_ckey"] = norm_key(v.get("contract_no"))
        if v["_status"] == APPROVED:
            approved_tot[v["_ckey"]] += approved_value(v)
    for v in vos:
        c = cmap.get(v["_ckey"])
        v["_cum_calc"] = None
        ov = to_num(c.get("original_value")) if c else None
        if ov:
            base = approved_tot[v["_ckey"]] - (approved_value(v) if v["_status"] == APPROVED else 0)
            v["_cum_calc"] = (base + approved_value(v)) / ov * 100
        if v["_pct"] is None and v["_cum_calc"] is not None:
            v["_pct"] = v["_cum_calc"]
            v["_pct_src"] = "calculated"
        v["_ministry"] = bool(v["_pct"] is not None and v["_pct"] > MINISTRY_PCT)
    return vos


def contract_summary(vos, contracts):
    cmap = OrderedDict()
    for c in contracts:
        cmap[norm_key(c["contract_no"])] = dict(c)
    for v in vos:
        k = norm_key(v.get("contract_no"))
        if not k:
            continue
        if k not in cmap:
            cmap[k] = {"id": None, "contract_no": v.get("contract_no"), "project": v.get("project"),
                       "contractor": v.get("contractor"), "location": v.get("location"), "original_value": None}
    rows = []
    for k, c in cmap.items():
        mine = [v for v in vos if v.get("_ckey", norm_key(v.get("contract_no"))) == k]
        appr = sum(approved_value(v) for v in mine if v["_status"] == APPROVED)
        pend = sum(to_num(v.get("amt_lkr")) or 0 for v in mine if v["_status"] != APPROVED)
        ov = to_num(c.get("original_value"))
        r = dict(c)
        r.update({
            "vo_count": len(mine), "approved_n": sum(1 for v in mine if v["_status"] == APPROVED),
            "approved_value": appr, "pending_value": pend,
            "cum_pct": (appr / ov * 100) if ov else None,
            "projected_pct": ((appr + pend) / ov * 100) if ov else None,
            "_vo_ids": [v["id"] for v in mine if v.get("id")],
        })
        r["_ministry"] = bool(r["cum_pct"] is not None and r["cum_pct"] > MINISTRY_PCT)
        r["_status_txt"] = ("No original value" if not ov else
                            ("Ministry referral" if r["_ministry"] else
                             ("Near limit" if (r["projected_pct"] or 0) > MINISTRY_PCT else "Within limit")))
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------
def backlog_trend(vos, year=None, step_days=7):
    """Open (not GM-approved) VOs and cumulative approved value at each week end."""
    recs = [(to_date(v.get("received_date")), to_date(v.get("sig_gm")), approved_value(v)) for v in vos]
    recs = [r for r in recs if r[0]]
    if not recs:
        return [], [], []
    today = date.today()
    if year:
        start, end = date(year, 1, 1), min(date(year, 12, 31), today)
    else:
        start, end = min(r[0] for r in recs), today
    if end < start:
        end = start
    labels, open_n, appr_val = [], [], []
    d = start + timedelta(days=(6 - start.weekday()))       # first Sunday
    while True:
        cut = min(d, end)
        labels.append(cut)
        open_n.append(sum(1 for r, g, _ in recs if r <= cut and (g is None or g > cut)))
        appr_val.append(sum(val for r, g, val in recs if g and g <= cut and (not year or g.year == year)) / 1e6)
        if cut >= end:
            break
        d += timedelta(days=step_days)
    return labels, open_n, appr_val


def voc_calendar(vos, year):
    c = Counter()
    for v in vos:
        d = to_date(v.get("voc_date"))
        if d and d.year == year:
            c[d] += 1
    return c


# ---------------------------------------------------------------------------
# Register archive  <->  tracker linking
# ---------------------------------------------------------------------------
def _first_int(s):
    m = _re.search(r"\d+", str(s or ""))
    return str(int(m.group())) if m else None


def link_register(reg_rows, vos):
    """Matches inward-register entries to tracker VOs on contract no. + VO no."""
    idx = defaultdict(list)
    for v in vos:
        n = _first_int(v.get("vo_no"))
        if n:
            idx[(norm_key(v.get("contract_no")), n)].append(v)
    for v in vos:
        v["_reg"] = []
    for r in reg_rows:
        r["_vo_id"] = None
        n = _first_int(r.get("vo_no"))
        if not n:
            continue
        hits = idx.get((norm_key(r.get("contract_no")), n))
        if hits:
            best = hits[0]
            rd = to_date(r.get("entry_iso"))
            if len(hits) > 1 and rd:
                best = min(hits, key=lambda v: abs(((to_date(v.get("received_date")) or rd) - rd).days))
            r["_vo_id"] = best.get("id")
            best["_reg"].append(r)
    return reg_rows


# ---------------------------------------------------------------------------
# Name clean-up helpers
# ---------------------------------------------------------------------------
def similar_groups(values_counts: dict) -> list[list[str]]:
    """Groups names that only differ by case, spacing or punctuation."""
    g = defaultdict(list)
    for v in values_counts:
        g[_re.sub(r"[^a-z0-9]", "", str(v).lower())].append(v)
    return [sorted(vs, key=lambda x: -values_counts[x]) for vs in g.values() if len(vs) > 1]
