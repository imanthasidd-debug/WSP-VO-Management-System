# WSP VO Management System – Variation Order Monitoring (NWSDB)

Windows 10/11 desktop application that replaces the *Variation Order* Excel workbook and its macros.
Version 1.3.0. (Earlier versions were called *AquaVO*.)

## Pages
| Page | What it does |
|---|---|
| **Dashboard** | KPI cards, approval progress, status & type doughnuts, pending-age histogram, monthly activity, backlog trend, value awaiting approval by stage, stage bottlenecks, VOC meeting calendar, project progress, recent activity. Charts show their values (on bars, slices and line ends, plus series totals in the legends); labels that would not fit are left out. **Every card, bar, slice and calendar day is clickable** and opens the matching VOs. |
| **Timeline** | Gantt view – one bar per VO coloured by time spent in each stage; hover for details, click to open. |
| **Weekly Monitor** | Weekly receipts vs VOC meetings, cumulative lines, heat-map table (click a week to drill in). |
| **Project Summary** | Approved vs pending value and average approval time per project. |
| **VO Register** | Search, filters, **group by** project/status/type/contract/month, column chooser (saved per user), totals row, **inline date editing** (select a date cell and click again / F2), copy (Ctrl+C), print preview, export, bulk "set today's date". |
| **Work Queues** | QS Section, PMU correction, Returned while signing, Awaiting VOC, Overdue, Ministry referral, **Date warnings** – each printable/exportable. |
| **Meeting Planner** | Build the VOC agenda, save it as PDF, print or e-mail it (Outlook draft), then record the meeting date for all agenda VOs in one click. |
| **Contracts** | Original contract values → automatic cumulative % increase and Ministry (> limit) flag. |
| **Register Archive** | Yearly inward VO REGISTER sheets (read-only), automatically linked to tracker VOs (contract + VO no.). |
| **Data & Settings** | Import wizard, Excel/PDF reports, e-mail summary, web dashboard, database, backups, data-quality tools, limits, theme, **notifications**, users, updates. |

## Notifications
A bell at the top right shows unread alerts and a "today at a glance" summary; alerts also appear as
Windows pop-ups when the program is in the background (click one to open the bell panel).
You are told when:
* a VO becomes overdue, or will within N days (default 7);
* a VOC meeting planned on the Meeting Planner is a week away, on the next working day, today –
  and afterwards if the meeting date was not recorded;
* a file is returned to PMU while signing;
* a VO needs Ministry referral and has not been sent;
* an approved VO is not sent to PMU after 3 days;
* a file waits at PMU or the QS section longer than N days (default 14);
* plus a **daily summary** at a set time (default 08:30).

Each alert is shown once per PC. On the first start, conditions that already exist are recorded quietly
(they are in the daily summary) so the bell is not flooded. Settings: Data & Settings → Notifications.

## VO pop-up
Workflow stepper, key facts (amounts, days, cumulative %), date-order warnings, duplicate and
"changed by someone else" checks, unsaved-changes prompt, previous/next navigation (Alt+←/→),
Save & New, **Timeline**, **Attachments** (drag & drop, stored next to the database), **Inward Register** links
and full **History**.

## Sharing & safety
* Data: one SQLite file (default `%LOCALAPPDATA%\WSP VO Management System\WSP VO.db`). Put it on a shared
  folder for team use – other PCs' changes appear automatically.
  On first start, version 1.2 copies the old `%LOCALAPPDATA%\AquaVO` folder there (the old folder is kept).
* Automatic daily backup on close (last 7 kept in `WSP VO Backups` next to the database). Next to a shared
  database that already has `AquaVO Attachments` / `AquaVO Backups` folders, those folders keep being used
  so PCs with older versions still find them.
* Optional sign-in with roles **Admin / Editor / Viewer** (Data & Settings → Users & Access).
  This controls actions inside the program; protect the shared folder with Windows permissions too.
* **Web dashboard**: publishes `WSP VO Dashboard.html` (self-contained, read-only, light/dark) to a shared
  folder for management – no installation needed to view it. An old `AquaVO Dashboard.html` there is turned
  into a link to the new page.
* **Auto-update**: put `WSP VO Management System Setup x.y.z.exe` into the update folder set in Data & Settings;
  PCs are offered it at start-up.
* Log file: `%LOCALAPPDATA%\WSP VO Management System\WSP VO.log` (start/close, wake-up from sleep, errors).

## Building
```
powershell -ExecutionPolicy Bypass -File build.ps1
```
Produces `dist\WSP VO Management System\WSP VO Management System.exe` and
`Output\WSP VO Management System Setup <version>.exe` (needs Inno Setup 6).
Set `AQUAVO_SIGN_PFX` / `AQUAVO_SIGN_PASS` to code-sign both files with your certificate (requires signtool from the Windows SDK).

Run from source: `pip install -r requirements.txt` then `python main.py`.

User guide (PDF): `python tools\capture_guide_screens.py` (screenshots from a copy of the local data, into
`docs\guide_images`), then `python tools\make_user_guide.py` → `Output\WSP VO Management System User Guide v<version>.pdf`.
For testing, `AQUAVO_DB` points the program at another database and `AQUAVO_SETTINGS` at a separate settings key.
