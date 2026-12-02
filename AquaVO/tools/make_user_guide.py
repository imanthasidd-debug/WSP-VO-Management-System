"""Builds the PDF user guide:  Output/WSP VO Management System User Guide v<version>.pdf

Uses Qt only (QTextDocument + QPdfWriter), like the program's own PDF reports. Screenshots come from
docs/guide_images (make them with tools/capture_guide_screens.py).

    python tools/make_user_guide.py
"""
import html
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, "docs", "guide_images")
sys.path.insert(0, ROOT)

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPageLayout, QPageSize, QPainter,  # noqa: E402
                           QPdfWriter, QPen, QTextDocument)
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.AA_Use96Dpi)      # lay images out at 96 dpi whatever the Windows display scaling
app = QApplication.instance() or QApplication(sys.argv)
from aquavo import theme  # noqa: E402
from aquavo.widgets import app_logo_pixmap  # noqa: E402

VERSION = theme.VERSION
OUT = os.path.join(ROOT, "Output", f"WSP VO Management System User Guide v{VERSION}.pdf")
PW, PH = 794, 1123                    # A4 at 96 dpi
ML, MR, MT, MB = 66, 66, 84, 76
CW, CH = PW - ML - MR, PH - MT - MB
NAVY, TEAL, MUTED, TEXT = "#0B1F3A", "#0E7490", "#64748B", "#1E293B"

# ------------------------------------------------------------------------------------------- mini markup
def fmt(s: str) -> str:
    """Escape, then **bold**, [[UI label]], {{Key}}."""
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[\[(.+?)\]\]", rf"<span style='font-weight:600; color:{TEAL}'>\1</span>", s)
    s = re.sub(r"\{\{(.+?)\}\}", r"<span style='font-family:Consolas; font-weight:600; color:#0B1F3A'>\1</span>", s)
    return s.replace("\n", "<br>")


C = []          # content: list of (kind, *args)
def h1(t): C.append(("h1", t))
FORCE_BREAK = set()            # sub-headings that always start a new page


def h2(t, new_page=False):
    C.append(("h2", t))
    if new_page:
        FORCE_BREAK.add(t)
def h3(t): C.append(("h3", t))
def p(t): C.append(("p", t))
def ul(*items): C.append(("ul", items))
def ol(*items): C.append(("ol", items))
def img(name, caption, width=CW): C.append(("img", name, caption, width))
def table(headers, rows, widths=None): C.append(("table", headers, rows, widths))
def tip(t): C.append(("box", "Tip", t, "#06B6D4", "#ECFEFF"))
def note(t): C.append(("box", "Note", t, "#F59E0B", "#FFF7ED"))
def important(t): C.append(("box", "Important", t, "#DC2626", "#FEF2F2"))


# =========================================================================================== CONTENT
h1("Introduction")
h2("What the program does")
p("**WSP VO Management System** keeps track of every Variation Order (VO) received by the WSP section of the "
  "National Water Supply & Drainage Board – from the day it arrives, through the VOC meeting, corrections at "
  "PMU and the signing chain, until it is approved by the GM and sent back to PMU. It replaces the "
  "“Variation Order” Excel workbook and its macros.")
ul("One record per VO with all its dates, amounts, documents and full change history.",
   "The file status is worked out automatically from the dates – you never type it.",
   "Dashboard, charts, work queues and reports that are always up to date.",
   "A Meeting Planner for the VOC agenda, and notifications at the important times.",
   "Can be shared by the whole section through one database file on a shared folder.")
h2("What’s new in version 1.3.0")
ul("**Values on the charts.** Bars show their value, stacked bars also show their total, doughnut slices show "
   "their number of VOs and line charts show the latest value at the end of the line. Labels that would not fit "
   "are left out, so the charts stay easy to read – point at a bar or slice to see its exact value.",
   "**Totals in the chart legends,** e.g. “Received (159)” or “Overdue (78)”.",
   "**New Dashboard chart – Value Awaiting Approval by Stage:** the LKR million of submitted value not yet approved "
   "by the GM, for each file status, with the number of VOs. It replaces the “Cumulative Approved Value” chart.",
   "The web dashboard for management shows the same values and the new chart.",
   "Week numbers under the Weekly Activity chart are readable again, and the VOC Meeting Calendar is no longer cut "
   "off on wide screens.")
h2("Words used in this guide")
table(["Term", "Meaning"], [
    ["VO", "Variation Order – a change to a contract (quantities, new items, time, claims…) that needs approval."],
    ["VOC / VOC meeting", "The committee that reviews VOs at its meetings. VOC members receive a copy of each VO before the meeting."],
    ["PMU", "Project Management Unit – the project office that submits the VO. Files are returned to PMU for corrections."],
    ["CQS / QS section", "Chief Quantity Surveyor – the first signature after the VOC meeting."],
    ["AGM, DGM, Addl. GM, GM", "The signing officers: Assistant / Deputy / Additional General Manager and the General Manager."],
    ["Cumulative %", "Total value of approved VOs on a contract divided by the original contract value."],
    ["Ministry referral", "When the cumulative % of a contract is above the limit (7.5 % by default) the file must be sent to the Ministry."],
    ["Overdue", "A VO not yet approved by the GM more than 120 days (adjustable) after it was received."],
], [150, CW - 150])
h2("How a VO moves through the system")
p("Each VO shows a workflow bar with seven stages: [[Received]] → [[Checking]] → [[VOC Meeting]] → "
  "[[PMU Correction]] → [[Signing]] → [[Addl. GM]] → [[GM Approved]]. The **file status** comes from the "
  "most advanced date that has been filled in:")
table(["File status", "Shown when this date is entered"], [
    ["Received at WSP", "Only the date the VO was received by WSP."],
    ["Checking", "A copy was sent to a VOC member (CQS, AGM or DGM copy)."],
    ["Taken for the Meeting", "VOC meeting date."],
    ["Returned to PMU after Meeting", "Returned to PMU for correction."],
    ["Corrected – Back at WSP", "Corrected VO received back from PMU."],
    ["Signing", "Sent for signature to CQS, AGM, DGM (F/COS/PC/CAM), DGM (P&D) or DGM (WSP)."],
    ["Returned to PMU while Signing", "Returned to PMU during the signing process."],
    ["Recommended by Addl. GM (WSP)", "Sent for signature to the Addl. GM (WSP)."],
    ["Approved by GM", "Sent for signature to the GM – the VO counts as approved."],
], [190, CW - 190])

# -------------------------------------------------------------------------------------------
h1("Installing and starting")
h2("Installing")
ol("Run **WSP VO Management System Setup " + VERSION + ".exe**.",
   "If Windows shows “Windows protected your PC”, click [[More info]] and then [[Run anyway]] "
   "(the installer is not digitally signed).",
   "Choose whether to install **for all users** of the PC (needs administrator rights) or **only for me** "
   "(no administrator rights needed).",
   "Follow the steps. Tick [[Create a desktop shortcut]] if you want one.",
   "Start the program from the desktop shortcut or the Start menu: **WSP VO Management System**.")
h2("Installing a new version")
p("Install the new version **on top of the old one** – you do not need to uninstall first, and **no data is "
  "lost**. The installer only replaces the program files. Your data is kept in a separate folder that the "
  "installer never touches: the database (all VOs, contracts, register archive and history), the attachments, "
  "the automatic backups, your users and limits, and your settings (filter, columns, theme, notifications).")
ol("Close WSP VO Management System on this PC.",
   "Recommended: make an extra copy first with Data & Settings → [[Backup now…]] (the program also keeps the "
   "last 7 daily backups automatically).",
   "Run **WSP VO Management System Setup x.y.z.exe** and click through it. It installs into the same folder as "
   "before.",
   "Start the program. The version number is shown at the bottom of the menu (e.g. “159 VOs · v1.3.0”) – check "
   "that the number of VOs is the same as before.")
note("Even **uninstalling** the program does not delete the data. To remove the data as well, delete the folder "
     "%LOCALAPPDATA%\\WSP VO Management System by hand – only do this if you have a backup.")
p("On a shared setup new versions can also be installed automatically on every PC (see 13.10).")
h2("The first start")
ul("A splash screen appears while the data loads.",
   "If sign-in has been switched on (see 13.9) you are asked for your user name and password.",
   "With an empty database you are offered [[Import Excel workbook…]] or [[Start empty]] (see 13.1).",
   "A **daily summary** pop-up may appear (see chapter 12).")
h2("Closing")
p("Click the window’s close button (X). When the program closes it makes the day’s automatic backup. "
  "It always closes within a few seconds – even if a shared folder is not reachable, for example after the "
  "PC woke up from sleep.")

# -------------------------------------------------------------------------------------------
h1("The main window")
img("main_window_callouts", "The main window (Dashboard page) with its main controls")
table(["", "Control", "What it does"], [
    ["1", "Menu", "Opens a page. Pages are grouped into OVERVIEW, WORK and DATA."],
    ["2", "Menu button (≡)", "Makes the menu narrow (icons only) or wide again."],
    ["3", "Filter", "Year and project. The filter applies to every page. Click × to clear it."],
    ["4", "Bell", "Notifications – the red number is the count of unread alerts (chapter 12)."],
    ["5", "Moon / sun", "Switches between light and dark colours. [[Refresh]] next to it reloads the data ({{F5}})."],
    ["6", "New VO", "Opens an empty VO form ({{Ctrl+N}})."],
    ["7", "Status line", "Number of VOs and the program version. Point at it to see where the database is."],
], [22, 110, CW - 132])
h2("Keyboard shortcuts")
table(["Keys", "Action"], [
    ["Ctrl+N", "New VO"], ["Ctrl+F", "Search in the VO Register"], ["F5", "Reload the data"],
    ["Ctrl+1 … Ctrl+9", "Open the 1st … 9th page of the menu (Dashboard … Register Archive)"],
    ["Ctrl+S / Esc", "In a VO window: save / close"],
    ["Alt+← / Alt+→", "In a VO window: previous / next VO of the list it was opened from"],
    ["Ctrl+C", "In a table: copy the selected rows (paste into Excel or an e-mail)"],
    ["F2", "In the VO Register: change the selected date cell"],
], [150, CW - 150])
tip("Almost everything that shows a number is clickable: a KPI card, a chart bar or slice, a calendar day or a "
    "queue – it opens the matching VOs in the VO Register.")

# -------------------------------------------------------------------------------------------
h1("Dashboard")
img("dashboard", "Dashboard")
p("The Dashboard gives a live overview of all VOs (or of the year / project chosen in the filter).")
ul("**KPI cards:** Total VOs, Approved by GM, In Progress, Files at PMU, At QS Section, Awaiting VOC Meeting, "
   "Value Submitted (LKR) and Overdue. Click a card to list those VOs.",
   "**Overall approval progress:** VOs approved by the GM, average approval time, VOs still in progress.",
   "**Charts:** VOs by file status and by type, pending approval duration (red = overdue), monthly activity, "
   "backlog trend, value awaiting approval by stage (LKR million held at each file status), stage bottlenecks, "
   "VOC meeting calendar, project progress and recent activity. Values are written on the bars and slices, and "
   "series totals appear in brackets in the legends. Click any bar, slice or calendar day to see its VOs.",
   "[[Save as image]] saves the whole dashboard as a PNG picture, e.g. for a presentation.")
h2("Reading the charts")
p("Every chart shows its figures: the value on each bar, the total at the end of stacked bars, the number of VOs "
  "on each doughnut slice and the latest value at the end of a line. Series totals are in brackets in the legend. "
  "Small bars and slices without room for a label have none – point at them to see the value in a tooltip.")
img("chart_status", "VOs by File Status – the number of VOs on each slice, the total in the centre", 420)
img("chart_monthly", "Monthly Activity – the value above every bar, year totals in the legend")
img("chart_value_stage", "Backlog Trend and the new Value Awaiting Approval by Stage chart")
table(["Chart", "What it shows"], [
    ["VOs by File Status / by Type", "Number of VOs in each status or type – on the slices and in the list beside "
     "them (with %). The total is in the centre."],
    ["Pending Approval Duration", "VOs not yet approved by the GM, grouped by days since receipt. The number above "
     "each bar is the count; red bars are overdue."],
    ["Monthly Activity", "VOs received, taken to the VOC meeting and approved by the GM in each month. Year totals "
     "are in brackets in the legend."],
    ["Backlog Trend", "Open (not yet approved) VOs at the end of each week; the label at the end is the latest figure."],
    ["Value Awaiting Approval by Stage", "LKR million of submitted value not yet approved by the GM, for each file "
     "status, with the number of VOs (e.g. “440.1 Mn · 25 VOs”). The total is at the top right of the card. Shows "
     "where the money is held up."],
    ["Average Days per Workflow Stage", "Average days between the workflow steps – the longest bar is the bottleneck."],
    ["Project Progress", "Approved (green) and in-progress (amber) VOs per project; the number at the end of each bar "
     "is the project’s total."],
], [150, CW - 150])
note("Omission VOs have negative amounts, so a stage or project can show a negative value (the bar then points to "
     "the left of zero). Values are net totals – the same figures as in the tables.")

# -------------------------------------------------------------------------------------------
h1("VO Register")
img("register", "VO Register – every VO in one table")
p("The VO Register lists all VOs. Double-click a row (or select it and click [[Open]]) to open the VO.")
h2("Finding VOs")
ul("**Search box** ({{Ctrl+F}}): VO No., project, contract, contractor, subject… – results appear while you type.",
   "**Status** and **type** lists narrow the list; [[Clear]] removes all filters.",
   "**Group** by project, file status, VO type, contract, contractor or received month.",
   "Click a column header to sort. The bottom row shows totals for the rows shown.")
h2("Buttons")
table(["Button", "What it does"], [
    ["Columns", "Show or hide columns (or right-click a column header). Your layout is remembered."],
    ["Copy", "Copies the selected rows ({{Ctrl+C}}) – paste into Excel or an e-mail."],
    ["Print", "Print preview of the rows shown."],
    ["Export", "Saves the rows shown to an Excel file."],
    ["Open / Delete / New VO", "Open the selected VO, delete the selected VO(s), or add a new one."],
], [140, CW - 140])
h2("Quick editing")
ul("**Change a date directly in the table:** select a date cell and click it again (or press {{F2}}).",
   "**Right-click** one or more rows for: [[Open / Edit]], [[Copy rows]], [[Duplicate as new VO]], "
   "[[Set today's date for N VO(s)…]] (choose the step, e.g. “Sent for Signature – CQS”), "
   "[[Add to meeting plan…]] and [[Delete]].",
   "A flag in the first column marks VOs with attachments, date warnings or a Ministry referral.")

# -------------------------------------------------------------------------------------------
h1("Adding and editing a VO")
p("Click [[New VO]] ({{Ctrl+N}}) or double-click a VO anywhere in the program. The VO window opens:")
img("vo_dialog", "The VO window – General Details", 600)
h2("Top of the window")
ul("**Header:** VO number and type, project, contract, contractor and the current file status.",
   "**Workflow bar:** the seven stages; completed stages are ticked, the current one is circled.",
   "**Key facts:** submitted and approved amounts, days pending (red when overdue), cumulative % of the contract "
   "and number of attachments.")
h2("Tabs")
table(["Tab", "What you enter or see"], [
    ["General Details", "Received date, project, location, contract no., contractor, VO no., VO type and type no., subject, submitted amounts (LKR / USD / JPY), remarks."],
    ["Review & VOC Meeting", "Copies sent to the VOC members (CQS, AGM, DGM), VOC meeting date, returned to PMU for correction, corrected VO received back."],
    ["Signing & Approval", "Sent for signature to CQS, AGM, DGMs, Addl. GM and GM; returned to PMU while signing; approved amounts; cumulative %; file sent to Ministry; approved VO sent to PMU."],
    ["Timeline", "Every recorded step with the days taken between steps (red = more than 30 days)."],
    ["Attachments", "Scanned letters, BOQ sheets, approvals… Drag files in or click [[Add files…]]. [[Open]], [[Open folder]], [[Remove]]."],
    ["Inward Register", "Entries of the yearly VO REGISTER with the same contract and VO number (chapter 11)."],
    ["History", "Every change ever made to this VO – what, when and by whom."],
], [130, CW - 130])
img("vo_dialog_signing", "Signing & Approval tab", 560)
h2("Entering dates")
ul("Click the date to type it, or open the calendar with the small arrow.",
   "The calendar button next to a date sets it to **today**; the × button clears it (or press {{Delete}}).",
   "Some steps have an **N/A** tick box for files where that step does not apply (e.g. no DGM copy).")
h2("Saving")
ul("[[Save]] ({{Ctrl+S}}) saves and keeps the window open; [[Save & New]] saves and starts a new, empty VO; "
   "[[Close]] ({{Esc}}) closes – if you changed something you are asked to Save, Discard or Cancel.",
   "The arrows at the top right (or {{Alt+←}} / {{Alt+→}}) move to the previous / next VO of the list you came from.",
   "[[Delete]] removes the VO (you are asked to confirm).")
p("While saving the program checks your work:")
ul("**Project** must be filled in.",
   "**Possible duplicate** – another VO has the same contract, VO number and type. Check it, then [[Save anyway]] or cancel.",
   "**Date order warnings** – for example a signature date before the VOC meeting. These are usually typing mistakes; "
   "all of them are listed in Work Queues → Date Warnings.",
   "**Changed by someone else** – another user saved this VO after you opened it. Choose [[Overwrite]] to keep your "
   "version, or cancel, close the VO and open it again to see their changes.")
img("vo_dialog_timeline", "Timeline tab – how long each step took", 560)

# -------------------------------------------------------------------------------------------
h1("Work Queues")
img("queues", "Work Queues")
p("Work Queues show what needs action now – one tab per queue, with the number of files in brackets. Each list "
  "can be printed or exported; double-click a row to open the VO.")
table(["Queue", "Which VOs"], [
    ["At QS Section", "Approved VO sent to CQS for signature, but not yet forwarded to AGM or higher."],
    ["At PMU for Correction", "Returned to PMU after the VOC meeting; corrected file not yet received back."],
    ["Returned while Signing", "Returned to PMU during the signing process and not yet re-submitted."],
    ["Awaiting VOC Meeting", "Not yet taken to a VOC meeting – plan them on the Meeting Planner."],
    ["Overdue", "Pending GM approval for longer than the overdue limit (120 days by default)."],
    ["Ministry Referral", "Cumulative increase of the contract above the limit (7.5 % by default)."],
    ["Date Warnings", "Workflow dates out of order (e.g. signed before the VOC meeting) – usually typing mistakes."],
], [150, CW - 150])

# -------------------------------------------------------------------------------------------
h1("Meeting Planner")
img("meetings", "Meeting Planner – candidates on the left, the agenda on the right")
p("Use the Meeting Planner to prepare a VOC meeting and to record it afterwards.")
ol("Choose the [[Meeting date]] and check the [[Venue]].",
   "The left list shows the **candidates** – VOs not yet taken to a VOC meeting, oldest first. Select one or more "
   "({{Ctrl}}/{{Shift}}+click) and click [[Add to agenda]], or [[Add all]].",
   "To take a VO off the agenda, select it on the right and click [[Remove]].",
   "Share the agenda: [[Agenda PDF]] saves it as a PDF, [[Print]] prints it, [[E-mail]] opens an Outlook draft.",
   "After the meeting click [[Meeting held – record date]]. The VOC meeting date is filled in for every VO on the "
   "agenda in one step.")
ul("[[Planned meetings]] lists dates that already have an agenda – pick one to open it again.",
   "You can also add VOs from the VO Register: right-click → [[Add to meeting plan…]].",
   "The program reminds you a week before, the working day before and on the day of the meeting – and afterwards "
   "if the meeting has not been recorded (chapter 12).")

# -------------------------------------------------------------------------------------------
h1("Timeline, Weekly Monitor and Project Summary")
h2("Timeline")
img("timeline", "Timeline – one bar per VO")
ul("One bar per VO, coloured by the time spent in each stage: receipt → VOC meeting, VOC → signing (including PMU "
   "corrections), signing (CQS → DGMs) and Addl. GM → GM. Hatched parts are still waiting; the red line is today.",
   "[[Show]]: In progress, All VOs, Approved by GM or Overdue only. [[Sort by]]: days pending, received date or project.",
   "Point at a bar for details; click it to open the VO.")
h2("Weekly Monitor")
img("weekly", "Weekly Monitor")
ul("Files received by WSP and VOs taken to VOC meetings, week by week (ISO weeks) for the year chosen in the top filter.",
   "Cards for the year’s totals and for this week; cumulative progress; a heat-map table by week.",
   "Click a bar or a week to see its VOs. [[Print table]] prints the weekly table.")
h2("Project Summary")
img("projects", "Project Summary")
p("For each project: number of VOs, approved and in progress, approved and pending value, total submitted, "
  "% approved and the average approval time. Double-click a project to see its VOs.")
img("chart_projects", "Project Summary charts – values and totals on the bars")
ul("**Value by Project:** approved (green) and pending (amber) LKR million, with the net total at the end of each bar.",
   "**Average Approval Time:** days from receipt at WSP to the GM signature, written at the end of each bar.")

# -------------------------------------------------------------------------------------------
h1("Contracts")
img("contracts", "Contracts")
p("Enter each contract’s **original value** once – the program then calculates the cumulative % increase of every "
  "contract and flags contracts above the Ministry limit.")
ol("Click [[Add missing contracts]] to create a record for every contract number used by the VOs.",
   "Double-click a contract (or use [[New contract]]) and enter its **original value**, currency and dates.",
   "Read the columns: approved and pending VO value, [[Cum. % (approved)]], [[If pending approved]] (what the % "
   "would become if all pending VOs were approved) and [[Limit check]].")
p("The cumulative % also appears in each VO window and drives the Ministry Referral queue and notification. "
  "[[Print]] and [[Export]] are available.")

# -------------------------------------------------------------------------------------------
h1("Register Archive")
img("archive", "Register Archive")
p("The Register Archive is a **read-only** copy of the yearly **VO REGISTER** sheets of the Excel workbook – the "
  "inward log where each VO file was written down when it arrived (date, number, project, contract, VO no., "
  "description, amount, copies, VOC meeting date, comments, officer dates, sent to PMU).")
ul("Entries are linked to tracker VOs with the same **contract no. + VO no.** – these show **✔ VO** in the first "
   "column. Double-click a linked entry to open its VO; the VO window lists its entries on the Inward Register tab.",
   "Filter by year, or show only linked / not linked entries. [[Not linked]] is a useful check: files written in "
   "the register that have no VO in the tracker (or whose numbers are typed differently).",
   "[[Print]] and [[Export]] the entries shown.")
note("The archive is filled by **Import from Excel** (with the register option ticked) and is changed only by "
     "importing again. The 2025 data of the workbook exists only as a register sheet, so 2025 appears here – not on "
     "the Dashboard, which uses the VO tracker.")

# -------------------------------------------------------------------------------------------
h1("Notifications")
p("The program tells you about the important moments, so that nothing is forgotten.")
h2("The bell")
img("bell_panel", "The notification panel under the bell", 330)
ul("The **bell** at the top right shows the number of unread alerts in red. Click it to open the panel.",
   "**Today at a glance** – the number of overdue VOs, files returned while signing, Ministry referrals not yet "
   "sent, files at PMU and the QS section, and VOs awaiting a VOC meeting. Click a box to open that queue.",
   "**Alerts** – unread ones first, most important first. Click an alert to open the VO (or the Meeting Planner); "
   "it is then marked as read. [[Mark all as read]] clears the red number.",
   "The gear (⚙) opens the notification settings.")
h2("Windows pop-ups")
p("When the program is open in the background (or minimised) alerts also appear as **Windows notifications**. Click "
  "one to open the bell panel. If you are working in the program at that moment, a small message appears at the "
  "bottom right of the window instead.")
h2("When you are notified")
table(["Alert", "When"], [
    ["VOC meeting today / tomorrow", "A meeting planned on the Meeting Planner is today, or on the next working day (Friday → Monday)."],
    ["VOC meeting on …", "A planned meeting is within the next week."],
    ["Record the VOC meeting", "A planned meeting date has passed but the meeting date was not recorded."],
    ["Overdue in N days", "A VO will become overdue within 7 days (adjustable)."],
    ["VO is overdue", "A VO has passed the overdue limit."],
    ["Returned to PMU while signing", "A file was returned to PMU during signing."],
    ["Ministry referral needed", "The contract’s cumulative % is above the limit and the file has not been sent to the Ministry."],
    ["Approved VO not sent to PMU", "The GM approved the VO 3 or more days ago but it is not marked as sent to PMU."],
    ["Waiting at PMU / at the QS section", "A file has been at PMU (correction) or at the QS section longer than 14 days (adjustable)."],
], [180, CW - 180])
h2("Daily summary")
p("Once a day – at **08:30** by default, or when you open the program later – a pop-up summarises the day: "
  "meetings, overdue VOs, returned files, Ministry referrals and the number of new alerts.")
h2("Good to know")
ul("Each alert is shown **once per PC**. Read alerts stay in the list for 14 days, or as long as they are unread.",
   "On the very first start, problems that already exist (e.g. VOs that are already overdue) are recorded quietly "
   "and appear in the daily summary – so you are not flooded with old alerts. From then on every new event is an alert.",
   "Changes made by **another PC** on a shared database can also raise alerts.")
h2("Notification settings")
img("settings_notifications", "Data & Settings → Notifications", 400)
ul("[[Show Windows pop-up notifications]] – switch the pop-ups on or off (the bell always collects the alerts).",
   "[[Daily summary at]] – on/off and the time.",
   "[[Warn before a VO becomes overdue]] and [[Remind when a file waits at PMU / QS over]] – number of days "
   "(0 = off).",
   "[[Tell me when…]] – choose which kinds of alert you want.",
   "[[Send a test pop-up]] checks that Windows shows the pop-ups.")
tip("No pop-ups? Check Windows Settings → System → Notifications: notifications must be on for "
    "“WSP VO Management System”, and Do not disturb / Focus must be off.")

# -------------------------------------------------------------------------------------------
h1("Data & Settings")
img("settings", "Data & Settings")
h2("Import from Excel")
img("import_wizard", "Import from Excel", 470)
ol("Click [[Import Excel workbook…]] and [[Browse…]] to choose the workbook (.xlsm or .xlsx).",
   "Check the **preview**: number of VOs found, register years, warnings.",
   "Choose how to import: **Merge** – update VOs that already exist and add new ones (recommended), or **Replace** – "
   "delete all current VOs and their history, then import (you are asked to confirm).",
   "Tick [[Also import the yearly 'VO REGISTER' sheets into the Register Archive]] if wanted.",
   "Click [[Import]]. The import runs in the background with a progress bar.")
p("The workbook must contain the VO tracker sheet – the sheet whose cell A1 is “VO Received by WSP Date”, e.g. "
  "**26 Variation** – and may contain yearly **VO REGISTER** sheets (A1 = “VO REGISTER”, the year in the sheet name).")
h2("Reports")
table(["Button", "Result"], [
    ["Full Excel report…", "An Excel workbook that rebuilds every sheet the old macros produced, with charts."],
    ["Tracker (Excel layout)…", "All VOs in the same columns as the original “26 Variation” sheet."],
    ["Management report (PDF)…", "A PDF with the dashboard and all action lists – for management."],
    ["E-mail summary (Outlook)", "Opens an Outlook e-mail with a summary, ready to send."],
], [170, CW - 170])
h2("Web dashboard (for management)")
p("Publishes a read-only dashboard page, **WSP VO Dashboard.html**, to a shared folder. Anyone with access to the "
  "folder can open it in a web browser – no installation needed. [[Choose folder…]] once, then [[Publish now]], or "
  "tick [[Publish automatically after every change]]. [[Open in browser]] shows the page.")
h2("Database")
p("All data lives in **one database file**. The card shows where it is. [[Open / switch…]] uses another database "
  "file (e.g. on a shared folder), [[Create new…]] starts an empty one and [[Show in Explorer]] opens its folder. "
  "See chapter 14 for working as a team.")
h2("Backup & Restore")
ul("An **automatic backup** is made every day when the program closes; the last 7 are kept in the "
   "**WSP VO Backups** folder next to the database.",
   "[[Backup now…]] saves a copy wherever you want (e.g. a USB drive). [[Open backups folder]] shows the automatic ones.",
   "[[Restore…]] replaces the current data with a backup (Admin only).",
   "[[Clear all VO data…]] deletes all VOs – only for starting again (Admin only, asks for confirmation).")
h2("Data quality")
p("Shows the number of VOs with date-order warnings, groups of similar names (e.g. “GAMIWSS” and “Gamiwss”) and "
  "contracts without an original value. [[Clean up names…]] merges different spellings of the same project, "
  "location, contractor or contract so that charts and totals are correct.")
h2("Preferences")
ul("[[Overdue after]] (days) and [[Ministry referral above]] (%) – click [[Apply limits]]. These limits are "
   "**shared by everyone** using the database and can be changed by an Admin only.",
   "[[Theme]] – light or dark (this PC only).")
h2("Notifications")
p("See chapter 12.")
h2("Users & Access")
p("Sign-in is **off** until the first user is added – then everyone must sign in. Click [[Manage users…]] and add an "
  "**Admin** first.")
table(["Role", "Can do"], [
    ["Admin", "Everything, including limits, restore, clearing data, users and the update folder."],
    ["Editor", "Add and change VOs, plan meetings, import, reports."],
    ["Viewer", "Look at everything, print and export – no changes."],
], [90, CW - 90])
note("Sign-in controls what people can do inside the program. It does not encrypt the database file – protect the "
     "shared folder with Windows permissions as well.")
h2("Updates")
ol("An Admin chooses an **update folder** on the shared drive ([[Choose folder…]]).",
   "Copy the new installer (**WSP VO Management System Setup x.y.z.exe**) into that folder.",
   "When each PC starts the program it offers [[Install update]]; the program closes, updates itself and starts again. "
   "[[Check now]] looks for an update immediately.")

# -------------------------------------------------------------------------------------------
h1("Working as a team")
p("The whole section can work on the same data at the same time:")
ol("Put the database on a shared network folder: copy **WSP VO.db** and its **WSP VO Attachments** folder there "
   "(close the program first), or use [[Create new…]] in that folder and import the workbook.",
   "On every PC: Data & Settings → Database → [[Open / switch…]] and choose the shared file.",
   "Changes made on one PC appear on the others within a few seconds – a message “Updated with changes made on "
   "another PC” is shown.",
   "Optionally switch on sign-in (13.9) and set the web dashboard and update folders once.")
table(["Shared by everyone (stored in the database)", "Per PC"], [
    ["VOs, contracts, register archive, history, attachments list", "Which database file to use"],
    ["Overdue and Ministry limits", "Theme (light / dark)"],
    ["Users and roles", "Notification settings and read/unread alerts"],
    ["Web dashboard folder, update folder, meeting venue", "Column layouts, window size, menu width"],
], [CW // 2, CW - CW // 2])
tip("If two people edit the same VO at the same time, the second one to save is warned “Changed by someone else” and "
    "decides whether to overwrite – nothing is overwritten silently.")

# -------------------------------------------------------------------------------------------
h1("Troubleshooting and questions")
h3("“Windows protected your PC” when installing")
p("The installer is not digitally signed. Click [[More info]] → [[Run anyway]].")
h3("The program does not respond or does not close after the PC slept")
p("The program notices when Windows wakes up, reconnects to the database and always closes "
  "within a few seconds. If it still happens, send the log file to the developer: "
  "%LOCALAPPDATA%\\WSP VO Management System\\WSP VO.log (type the path into the File Explorer address bar).")
h3("I don’t get pop-up notifications")
p("Check Data & Settings → Notifications ([[Show Windows pop-up notifications]]), then Windows Settings → System → "
  "Notifications (allowed for WSP VO Management System, Do not disturb off). Use [[Send a test pop-up]]. The bell "
  "collects all alerts even when pop-ups are off.")
h3("Why are there no 2025 VOs on the Dashboard?")
p("The Excel workbook has a VO tracker sheet only for 2026 (“26 Variation”). 2025 exists only as the inward "
  "VO REGISTER sheet, which is kept in the **Register Archive** (chapter 11).")
h3("A VO shows a date warning")
p("Two dates are in an unusual order, e.g. a signature before the VOC meeting. Open the VO and correct the date – "
  "or leave it if it is really correct. All warnings are listed in Work Queues → Date Warnings.")
h3("Moving to a new PC")
p("Install the program on the new PC. Copy **WSP VO.db** and the **WSP VO Attachments** folder from the old PC "
  "(see the table below) and choose the file with Data & Settings → Database → [[Open / switch…]]. "
  "With a shared database just point the new PC to it.")
h3("Restoring a backup")
p("Data & Settings → Backup & Restore → [[Restore…]] (Admin) and choose a backup file – automatic backups are named "
  "“WSP VO auto-backup YYYY-MM-DD.db”.")
h2("Where things are stored")
table(["What", "Where"], [
    ["Database (single PC)", "%LOCALAPPDATA%\\WSP VO Management System\\WSP VO.db"],
    ["Attachments", "Folder “WSP VO Attachments” next to the database"],
    ["Automatic backups (last 7)", "Folder “WSP VO Backups” next to the database"],
    ["Log file", "%LOCALAPPDATA%\\WSP VO Management System\\WSP VO.log"],
    ["Web dashboard", "“WSP VO Dashboard.html” in the folder chosen in Data & Settings"],
    ["Settings (this PC)", "Windows registry: HKEY_CURRENT_USER\\Software\\NWSDB\\AquaVO"],
    ["Program files", "The folder chosen during installation – usually C:\\Program Files\\NWSDB\\… (all users) or "
     "%LOCALAPPDATA%\\Programs\\NWSDB\\… (only you). Replaced by every new version; contains no data."],
], [170, CW - 170])


# =========================================================================================== RENDERING
CSS = f"""
body {{ color: {TEXT}; }}
h1 {{ font-size: 21pt; color: {NAVY}; font-weight: 700; margin-top: 0px; margin-bottom: 10px; }}
h2 {{ font-size: 13pt; color: {TEAL}; font-weight: 700; margin-top: 16px; margin-bottom: 5px; }}
h3 {{ font-size: 11pt; color: {NAVY}; font-weight: 700; margin-top: 12px; margin-bottom: 3px; }}
p {{ margin-top: 0px; margin-bottom: 7px; line-height: 135%; }}
li {{ margin-bottom: 4px; line-height: 130%; }}
td {{ line-height: 125%; }}
"""


def esc_cell(s):
    return fmt(s)


IMG_SIZES = {fn[:-4]: (QImage(os.path.join(IMG, fn)).width(), QImage(os.path.join(IMG, fn)).height())
             for fn in os.listdir(IMG) if fn.endswith(".png")}


def render(toc_pages, breaks):
    """HTML for contents + body. toc_pages: {heading_index: page} (None = placeholders)."""
    out = []
    # contents
    out.append(f"<h1 style='margin-bottom:14px'>Contents</h1>")
    rows = []
    n1 = n2 = 0
    for i, (kind, *a) in enumerate(x for x in C if x[0] in ("h1", "h2")):
        if kind == "h1":
            n1, n2 = n1 + 1, 0
            num, title, style = f"{n1}", a[0], f"font-weight:700; color:{NAVY}; font-size:10.5pt"
            pad = "padding-top:7px"
        else:
            n2 += 1
            num, title, style = f"{n1}.{n2}", a[0], f"color:{TEXT}"
            pad = ""
        pg = "00" if toc_pages is None else str(toc_pages.get(i, ""))
        indent = "" if kind == "h1" else "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
        rows.append(f"<tr><td style='{style}; {pad}'>{indent}{num}&nbsp;&nbsp;{html.escape(title)}</td>"
                    f"<td align='right' style='{style}; {pad}'>{pg}</td></tr>")
    out.append(f"<table width='100%' cellspacing='0' cellpadding='2'>{''.join(rows)}</table>")
    # body
    n1 = n2 = fig = hidx = 0
    for item in C:
        kind = item[0]
        if kind in ("h1", "h2", "h3"):
            brk = kind == "h1" or hidx in breaks or item[1] in FORCE_BREAK
            pb = "page-break-before: always;" if brk else ""
            if kind == "h1":
                n1, n2 = n1 + 1, 0
                out.append(f"<h1 style='{pb}'><span style='color:{TEAL}'>{n1}</span>&nbsp;&nbsp;{html.escape(item[1])}</h1>"
                           f"<table width='100%' cellspacing='0' cellpadding='0' style='margin-bottom:6px'><tr>"
                           f"<td bgcolor='{TEAL}' style='font-size:1pt'>&nbsp;</td></tr></table>")
            elif kind == "h2":
                n2 += 1
                out.append(f"<h2 style='{pb}'>{n1}.{n2}&nbsp;&nbsp;{html.escape(item[1])}</h2>")
            else:
                out.append(f"<h3 style='{pb}'>{html.escape(item[1])}</h3>")
            hidx += 1
        elif kind == "p":
            out.append(f"<p>{fmt(item[1])}</p>")
        elif kind in ("ul", "ol"):
            tag = kind
            out.append(f"<{tag} style='margin-top:0px; margin-bottom:8px; -qt-list-indent:1'>"
                       + "".join(f"<li>{fmt(x)}</li>" for x in item[1]) + f"</{tag}>")
        elif kind == "img":
            _, name, cap, width = item
            fig += 1
            iw, ih = IMG_SIZES[name]
            out.append(f"<table align='center' cellspacing='0' cellpadding='0' border='1' "
                       f"style='border-color:#CBD5E1; border-style:solid; margin-top:4px'><tr><td style='line-height:100%'>"
                       f"<img src='img:{name}' width='{int(width)}' height='{int(width * ih / iw)}'></td></tr></table>"
                       f"<p align='center' style='color:{MUTED}; font-size:8.5pt; margin-top:4px; margin-bottom:10px'>"
                       f"Figure {fig} – {html.escape(cap)}</p>")
        elif kind == "table":
            _, headers, rows, widths = item
            ws = widths or [CW // len(headers)] * len(headers)
            th = "".join(f"<td width='{w}' bgcolor='{NAVY}' style='color:white; font-weight:600'>{html.escape(h)}</td>"
                         for h, w in zip(headers, ws))
            body = ""
            for r_i, r in enumerate(rows):
                bg = "#F3F7FB" if r_i % 2 else "#FFFFFF"
                body += "<tr>" + "".join(
                    f"<td width='{w}' bgcolor='{bg}' style='{'font-weight:600; color:' + NAVY if c_i == 0 else ''}'>{esc_cell(c)}</td>"
                    for c_i, (c, w) in enumerate(zip(r, ws))) + "</tr>"
            out.append(f"<table width='100%' cellspacing='0' cellpadding='5' border='1' "
                       f"style='border-color:#DCE4EE; border-style:solid; border-collapse:collapse; margin-bottom:10px'>"
                       f"<tr>{th}</tr>{body}</table>")
        elif kind == "box":
            _, label, text, accent, bg = item
            out.append(f"<table width='100%' cellspacing='0' cellpadding='8' style='margin-top:4px; margin-bottom:10px'>"
                       f"<tr><td width='4' bgcolor='{accent}'></td><td bgcolor='{bg}'>"
                       f"<b style='color:{accent}'>{label}.</b> {fmt(text)}</td></tr></table>")
    return "<html><body>" + "".join(out) + "</body></html>"


def make_doc(writer, html_text):
    doc = QTextDocument()
    doc.documentLayout().setPaintDevice(writer)
    f = QFont("Segoe UI")
    f.setPointSizeF(9.6)
    doc.setDefaultFont(f)
    doc.setDocumentMargin(0)
    doc.setDefaultStyleSheet(CSS)
    for fn in os.listdir(IMG):
        if fn.endswith(".png"):
            doc.addResource(QTextDocument.ImageResource, QUrl(f"img:{fn[:-4]}"), QImage(os.path.join(IMG, fn)))
    doc.setHtml(html_text)
    doc.setPageSize(QSizeF(CW, CH))
    return doc


def headings(doc):
    """[(level, top_y)] for every h1/h2/h3 block in document order (contents table has none)."""
    res = []
    lay = doc.documentLayout()
    b = doc.begin()
    while b.isValid():
        lvl = b.blockFormat().headingLevel()
        if lvl and b.text().strip() and b.text().strip() != "Contents":
            res.append((lvl, lay.blockBoundingRect(b).top()))
        b = b.next()
    return res


def new_writer(path):
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    w.setResolution(96)
    w.setTitle(f"WSP VO Management System – User Guide (v{VERSION})")
    w.setCreator("WSP VO Management System")
    return w


def layout_passes(writer):
    breaks, toc = set(), None
    for _ in range(5):
        doc = make_doc(writer, render(toc, breaks))
        hs = headings(doc)
        # keep small headings with what follows: move a heading that starts in the last 130 px of a page
        new_breaks = set(breaks)
        for i, (lvl, y) in enumerate(hs):
            if lvl in (2, 3) and (CH - (y % CH)) < 130:
                new_breaks.add(i)
        # page numbers for the contents (physical page: cover = 1, contents start at 2)
        toc_map, k = {}, 0
        for i, (lvl, y) in enumerate(hs):
            if lvl in (1, 2):
                toc_map[k] = int(y // CH) + 2
                k += 1
        if new_breaks == breaks and toc_map == toc:
            return doc, hs
        breaks, toc = new_breaks, toc_map
    return make_doc(writer, render(toc, breaks)), headings(doc)


def draw_cover(pt: QPainter):
    g = QLinearGradient(0, 0, PW, 560)
    g.setColorAt(0, QColor("#0B1F3A"))
    g.setColorAt(1, QColor("#0E7490"))
    pt.fillRect(QRectF(0, 0, PW, 560), g)
    pt.save()                       # keep the see-through circles from affecting the images drawn later
    pt.setPen(Qt.NoPen)
    for i, a in enumerate((26, 18, 12)):
        pt.setBrush(QColor(6, 182, 212, a))
        pt.drawEllipse(QPointF(PW - 120 + i * 40, 120 + i * 50), 260 - i * 40, 260 - i * 40)
    pt.restore()
    pt.drawPixmap(QRectF(ML, 110, 120, 120), app_logo_pixmap(240), QRectF(0, 0, 240, 240))

    def text(x, y, s, size, color, bold=False, w=PW - 2 * ML):
        f = QFont("Segoe UI")
        f.setPointSizeF(size)
        f.setBold(bold)
        pt.setFont(f)
        pt.setPen(QColor(color))
        pt.drawText(QRectF(x, y, w, 200), Qt.AlignLeft | Qt.TextWordWrap, s)

    text(ML, 262, "WSP VO Management System", 30, "white", True)
    text(ML, 322, "User Guide", 22, "#7DD3FC", True)
    text(ML, 372, "Variation Order Monitoring System", 13, "#CFE8F3")
    text(ML, 470, f"Version {VERSION}  ·  {date.today():%B %Y}", 11, "#A5C8DD")
    shot = QImage(os.path.join(IMG, "dashboard.png"))
    if not shot.isNull():
        w = PW - 2 * ML - 40
        h = w * shot.height() / shot.width()
        r = QRectF(ML + 20, 600, w, min(h, 340))
        pt.setPen(QPen(QColor("#CBD5E1"), 1))
        pt.drawImage(r, shot, QRectF(0, 0, shot.width(), shot.width() * r.height() / r.width()))
        pt.setBrush(Qt.NoBrush)
        pt.drawRect(r)
    text(ML, PH - 130, "National Water Supply & Drainage Board", 12, NAVY, True)
    text(ML, PH - 106, "WSP Section", 11, MUTED)


def draw_frame(pt, page_no, total, section):
    f = QFont("Segoe UI")
    f.setPointSizeF(8)
    pt.setFont(f)
    pt.setPen(QColor(MUTED))
    pt.drawText(QRectF(ML, 34, CW, 20), Qt.AlignLeft | Qt.AlignVCenter, "WSP VO Management System – User Guide")
    pt.drawText(QRectF(ML, 34, CW, 20), Qt.AlignRight | Qt.AlignVCenter, section)
    pt.setPen(QPen(QColor("#DCE4EE"), 1))
    pt.drawLine(QPointF(ML, 58), QPointF(PW - MR, 58))
    pt.drawLine(QPointF(ML, PH - 52), QPointF(PW - MR, PH - 52))
    pt.setPen(QColor(MUTED))
    pt.drawText(QRectF(ML, PH - 48, CW, 20), Qt.AlignLeft | Qt.AlignVCenter, f"NWSDB · WSP Section · Version {VERSION}")
    pt.drawText(QRectF(ML, PH - 48, CW, 20), Qt.AlignRight | Qt.AlignVCenter, f"Page {page_no} of {total}")


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".part"
    writer = new_writer(tmp)
    doc, hs = layout_passes(writer)
    h1_titles = [x[1] for x in C if x[0] == "h1"]
    h1_pages = [int(y // CH) for (lvl, y) in hs if lvl == 1]
    pages = doc.pageCount()
    total = pages + 1
    pt = QPainter(writer)
    pt.setRenderHint(QPainter.Antialiasing)
    pt.setRenderHint(QPainter.SmoothPixmapTransform)
    draw_cover(pt)
    for i in range(pages):
        writer.newPage()
        section = "Contents"
        for t, pg in zip(h1_titles, h1_pages):
            if pg <= i:
                section = t
        pt.save()
        pt.translate(ML, MT - i * CH)
        doc.drawContents(pt, QRectF(0, i * CH, CW, CH))
        pt.restore()
        draw_frame(pt, i + 2, total, section)
    pt.end()
    del writer
    os.replace(tmp, OUT)
    print(f"{OUT}  ({total} pages)")


if __name__ == "__main__":
    main()
