# AquaVO – Variation Order Monitoring System (NWSDB)

Windows 10/11 desktop application that replaces the *Variation Order* Excel workbook and its macros.
Version 1.1.0.

## Pages
| Page | What it does |
|---|---|
| **Dashboard** | KPI cards, approval progress, status & type doughnuts, pending-age histogram, monthly activity, backlog trend, cumulative approved value, stage bottlenecks, VOC meeting calendar, project progress, recent activity. **Every card, bar, slice and calendar day is clickable** and opens the matching VOs. |
| **Timeline** | Gantt view – one bar per VO coloured by time spent in each stage; hover for details, click to open. |
| **Weekly Monitor** | Weekly receipts vs VOC meetings, cumulative lines, heat-map table (click a week to drill in). |
| **Project Summary** | Approved vs pending value and average approval time per project. |
| **VO Register** | Search, filters, **group by** project/status/type/contract/month, column chooser (saved per user), totals row, **inline date editing** (select a date cell and click again / F2), copy (Ctrl+C), print preview, export, bulk "set today's date". |
| **Work Queues** | QS Section, PMU correction, Returned while signing, Awaiting VOC, Overdue, Ministry referral, **Date warnings** – each printable/exportable. |
| **Meeting Planner** | Build the VOC agenda, save it as PDF, print or e-mail it (Outlook draft), then record the meeting date for all agenda VOs in one click. |
| **Contracts** | Original contract values → automatic cumulative % increase and Ministry (> limit) flag. |
| **Register Archive** | Yearly inward VO REGISTER sheets, automatically linked to tracker VOs (contract + VO no.). |
| **Data & Settings** | Import wizard, Excel/PDF reports, e-mail summary, web dashboard, database, backups, data-quality tools, limits, theme, users, updates. |

## VO pop-up
Workflow stepper, key facts (amounts, days, cumulative %), date-order warnings, duplicate and
"changed by someone else" checks, unsaved-changes prompt, previous/next navigation (Alt+←/→),
Save & New, **Timeline**, **Attachments** (drag & drop, stored next to the database), **Inward Register** links
and full **History**.

## Sharing & safety
* Data: one SQLite file (default `%LOCALAPPDATA%\AquaVO\AquaVO.db`). Put it on a shared folder for team use –
  other PCs' changes appear automatically.
* Automatic daily backup on close (last 7 kept in `AquaVO Backups` next to the database).
* Optional sign-in with roles **Admin / Editor / Viewer** (Data & Settings → Users & Access).
  This controls actions inside AquaVO; protect the shared folder with Windows permissions too.
* **Web dashboard**: publishes `AquaVO Dashboard.html` (self-contained, read-only, light/dark) to a shared
  folder for management – no installation needed to view it.
* **Auto-update**: put `AquaVO-Setup-x.y.z.exe` into the update folder set in Data & Settings; PCs are offered it at start-up.
* Overdue / returned-file alerts appear as Windows notifications at start-up.

## Building
```
powershell -ExecutionPolicy Bypass -File build.ps1
```
Produces `dist\AquaVO\AquaVO.exe` and `Output\AquaVO-Setup-<version>.exe` (needs Inno Setup 6).
Set `AQUAVO_SIGN_PFX` / `AQUAVO_SIGN_PASS` to code-sign both files with your certificate (requires signtool from the Windows SDK).

Run from source: `pip install -r requirements.txt` then `python main.py`.
