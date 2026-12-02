"""SQLite persistence layer: VOs, history, contracts, attachments, users, register archive."""
from __future__ import annotations

import getpass
import glob
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
from datetime import date, datetime

from . import logic

VO_COLUMNS = logic.FIELD_KEYS + ["remarks", "planned_voc"]

# Folder / file names kept next to the database. The old 'AquaVO …' names are still used where such a
# folder already exists, so a shared database keeps working for PCs that run an older version.
ATT_DIR, ATT_DIR_OLD = "WSP VO Attachments", "AquaVO Attachments"
BAK_DIR, BAK_DIR_OLD = "WSP VO Backups", "AquaVO Backups"
BAK_PREFIX, BAK_PREFIX_OLD = "WSP VO auto-backup ", "AquaVO-auto-"


def pick_dir(folder: str, new: str, old: str) -> str:
    n, o = os.path.join(folder, new), os.path.join(folder, old)
    return o if (not os.path.isdir(n) and os.path.isdir(o)) else n


def is_auto_backup(name: str) -> bool:
    return name.endswith(".db") and name.startswith((BAK_PREFIX, BAK_PREFIX_OLD))
CONTRACT_COLUMNS = ["contract_no", "project", "location", "contractor", "original_value", "currency",
                    "start_date", "completion_date", "notes"]
ROLES = ["Admin", "Editor", "Viewer"]

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS vo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    {", ".join(f"{k} {'REAL' if logic.FIELD_KIND.get(k) in ('money', 'pct') else 'TEXT'}" for k in logic.FIELD_KEYS + ["remarks"])},
    created_at TEXT, updated_at TEXT, updated_by TEXT
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, vo_id INTEGER, ts TEXT, user TEXT, action TEXT, details TEXT
);
CREATE INDEX IF NOT EXISTS ix_history_vo ON history(vo_id);
CREATE TABLE IF NOT EXISTS register (
    id INTEGER PRIMARY KEY AUTOINCREMENT, year INTEGER, entry_date TEXT, entry_iso TEXT, seq TEXT,
    project TEXT, contract_no TEXT, vo_no TEXT, description TEXT, amount TEXT, copies TEXT,
    voc_dates TEXT, comments TEXT, comments_received TEXT, officers TEXT, sent_pmu TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, contract_no TEXT UNIQUE, project TEXT, location TEXT,
    contractor TEXT, original_value REAL, currency TEXT, start_date TEXT, completion_date TEXT,
    notes TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, vo_id INTEGER, filename TEXT, stored TEXT, size INTEGER,
    added_at TEXT, added_by TEXT
);
CREATE INDEX IF NOT EXISTS ix_att_vo ON attachments(vo_id);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE, full_name TEXT,
    role TEXT, salt TEXT, pw_hash TEXT, active INTEGER DEFAULT 1, created_at TEXT, last_login TEXT
);
"""

ACTIVE_USER: str | None = None       # set after login


def current_user() -> str:
    if ACTIVE_USER:
        return ACTIVE_USER
    try:
        return getpass.getuser()
    except Exception:
        return "user"


def _now():
    return datetime.now().isoformat(timespec="seconds")


def hash_password(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


class Database:
    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=20)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._ensure_columns("vo", {"planned_voc": "TEXT"})
        self.conn.commit()

    def _ensure_columns(self, table, cols: dict):
        have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
        for c, t in cols.items():
            if c not in have:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {c} {t}")

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def reconnect(self) -> bool:
        """Re-open the database file (after Windows sleep a network-share handle can go stale).
        Keeps the old connection if the file cannot be reached yet."""
        try:
            new = sqlite3.connect(self.path, timeout=20)
            new.row_factory = sqlite3.Row
            new.execute("SELECT 1 FROM meta LIMIT 1").fetchall()
        except Exception:
            return False
        old, self.conn = self.conn, new
        try:
            old.close()
        except Exception:
            pass
        return True

    @property
    def folder(self):
        return os.path.dirname(self.path)

    def data_version(self) -> int:
        """Changes whenever *another* connection (e.g. another PC) commits."""
        try:
            return self.conn.execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return -1

    # ------------------------------------------------------------------ VO
    def list_vos(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM vo ORDER BY received_date, id")]

    def get_vo(self, vo_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM vo WHERE id=?", (vo_id,)).fetchone()
        return dict(r) if r else None

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM vo").fetchone()[0]

    @staticmethod
    def _clean(data: dict) -> dict:
        out = {}
        for k in VO_COLUMNS:
            v = data.get(k)
            if isinstance(v, str):
                v = v.strip() or None
            out[k] = v
        return out

    def insert_vo(self, data: dict, action="Created", log=True, commit=True) -> int:
        d = self._clean(data)
        now = _now()
        cols = list(d.keys()) + ["created_at", "updated_at", "updated_by"]
        vals = list(d.values()) + [now, now, current_user()]
        cur = self.conn.execute(
            f"INSERT INTO vo ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
        vid = cur.lastrowid
        if log:
            self._log(vid, action, logic.vo_reference(d) or d.get("subject") or "")
        if commit:
            self.conn.commit()
        return vid

    def update_vo(self, vo_id: int, data: dict, commit=True) -> list[str]:
        old = self.get_vo(vo_id) or {}
        d = {k: v for k, v in self._clean(data).items() if k in data}
        changes = []
        for k, v in d.items():
            ov = old.get(k)
            if (ov in (None, "") and v in (None, "")) or ov == v:
                continue
            if isinstance(ov, (int, float)) and isinstance(v, (int, float)) and abs(ov - v) < 1e-9:
                continue
            label = logic.FIELD_LABEL.get(k, k.replace("_", " ").title())
            changes.append(f"{label}: {self._disp(k, ov)} → {self._disp(k, v)}")
        if not changes:
            return []
        sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
        self.conn.execute(f"UPDATE vo SET {sets} WHERE id=?", list(d.values()) + [_now(), current_user(), vo_id])
        self._log(vo_id, "Updated", "\n".join(changes))
        if commit:
            self.conn.commit()
        return changes

    def bulk_set(self, ids, key, value) -> int:
        n = 0
        for i in ids:
            if self.update_vo(i, {key: value}, commit=False):
                n += 1
        self.conn.commit()
        return n

    @staticmethod
    def _disp(k, v):
        if v in (None, ""):
            return "—"
        kind = logic.FIELD_KIND.get(k)
        if kind == "date" or k == "planned_voc":
            return logic.fmt_date(v)
        if kind == "money":
            return logic.fmt_money(v)
        if kind == "pct" and isinstance(v, (int, float)):
            return f"{v * 100:.2f}%" if abs(v) <= 1.5 else f"{v:.2f}%"
        s = str(v)
        return s if len(s) < 60 else s[:57] + "…"

    def delete_vo(self, vo_id: int, commit=True):
        old = self.get_vo(vo_id) or {}
        for a in self.list_attachments(vo_id):
            self.delete_attachment(a["id"], commit=False)
        self.conn.execute("DELETE FROM vo WHERE id=?", (vo_id,))
        self._log(vo_id, "Deleted", f"{old.get('project') or ''} {logic.vo_reference(old)}")
        if commit:
            self.conn.commit()

    def delete_all_vos(self):
        self.conn.execute("DELETE FROM vo")
        self.conn.execute("DELETE FROM history")
        self.conn.commit()

    @staticmethod
    def _match_key(d):
        def n(x):
            return str(x).strip().lower() if x not in (None, "") else ""
        return (n(d.get("project")), n(d.get("contract_no")), n(d.get("vo_no")),
                n(logic.norm_type(d.get("vo_type"))), n(d.get("vo_type_no")), n(d.get("received_date")))

    def match_index(self) -> dict:
        """One-pass index used by merge imports (avoids O(n²) look-ups)."""
        return {self._match_key(dict(r)): r["id"] for r in self.conn.execute(
            "SELECT id, project, contract_no, vo_no, vo_type, vo_type_no, received_date FROM vo")}

    def find_match(self, data: dict) -> int | None:
        return self.match_index().get(self._match_key(data))

    def find_duplicates(self, data: dict, exclude_id=None) -> list[dict]:
        """Same contract + VO no. + type + type no. (ignores dates)."""
        def n(x):
            return str(x).strip().lower() if x not in (None, "") else ""
        key = (logic.norm_key(data.get("contract_no")), n(data.get("vo_no")),
               n(logic.norm_type(data.get("vo_type"))), n(data.get("vo_type_no")))
        if not key[1]:
            return []
        out = []
        for r in self.conn.execute("SELECT id, project, contract_no, vo_no, vo_type, vo_type_no, received_date FROM vo"):
            k2 = (logic.norm_key(r["contract_no"]), n(r["vo_no"]), n(logic.norm_type(r["vo_type"])), n(r["vo_type_no"]))
            if k2 == key and r["id"] != exclude_id:
                out.append(dict(r))
        return out

    def distinct(self, col: str) -> list[str]:
        if col not in VO_COLUMNS:
            return []
        cur = self.conn.execute(
            f"SELECT DISTINCT TRIM({col}) FROM vo WHERE {col} IS NOT NULL AND TRIM({col})<>'' ORDER BY 1")
        return [r[0] for r in cur.fetchall()]

    def value_counts(self, col: str) -> dict:
        if col not in VO_COLUMNS:
            return {}
        cur = self.conn.execute(
            f"SELECT TRIM({col}), COUNT(*) FROM vo WHERE {col} IS NOT NULL AND TRIM({col})<>'' GROUP BY TRIM({col}) ORDER BY 1")
        return {r[0]: r[1] for r in cur.fetchall()}

    def rename_values(self, col: str, olds: list[str], new: str) -> int:
        """Merges several spellings of a name into one (VOs and contracts)."""
        if col not in VO_COLUMNS or not olds:
            return 0
        n = 0
        q = ",".join("?" * len(olds))
        ids = [r[0] for r in self.conn.execute(f"SELECT id FROM vo WHERE TRIM({col}) IN ({q})", olds)]
        for i in ids:
            if self.update_vo(i, {col: new}, commit=False):
                n += 1
        if col in CONTRACT_COLUMNS:
            for o in olds:
                if o != new:
                    try:
                        self.conn.execute(f"UPDATE contracts SET {col}=? WHERE TRIM({col})=?", (new, o))
                    except sqlite3.IntegrityError:
                        self.conn.execute(f"DELETE FROM contracts WHERE TRIM({col})=?", (o,))
        self._log(None, "Cleaned names", f"{col}: {', '.join(olds)} → {new} ({n} VOs)")
        self.conn.commit()
        return n

    # ------------------------------------------------------------- history
    def _log(self, vo_id, action, details):
        self.conn.execute("INSERT INTO history (vo_id, ts, user, action, details) VALUES (?,?,?,?,?)",
                          (vo_id, _now(), current_user(), action, details))

    def log(self, vo_id, action, details):
        self._log(vo_id, action, details)
        self.conn.commit()

    def history(self, vo_id: int) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM history WHERE vo_id=? ORDER BY id DESC", (vo_id,))]

    def recent_activity(self, limit=12) -> list[dict]:
        cur = self.conn.execute(
            "SELECT h.*, v.project, v.vo_no, v.vo_type, v.vo_type_no FROM history h "
            "LEFT JOIN vo v ON v.id=h.vo_id ORDER BY h.id DESC LIMIT ?", (limit,))
        return [dict(r) for r in cur.fetchall()]

    # ------------------------------------------------------------ register
    def list_register(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM register ORDER BY year, id")]

    def replace_register_year(self, year: int, rows: list[dict], commit=True):
        self.conn.execute("DELETE FROM register WHERE year=?", (year,))
        cols = ["year", "entry_date", "entry_iso", "seq", "project", "contract_no", "vo_no", "description",
                "amount", "copies", "voc_dates", "comments", "comments_received", "officers", "sent_pmu"]
        for r in rows:
            r = dict(r)
            r["year"] = year
            if isinstance(r.get("officers"), (dict, list)):
                r["officers"] = json.dumps(r["officers"], ensure_ascii=False)
            self.conn.execute(f"INSERT INTO register ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                              [r.get(c) for c in cols])
        if commit:
            self.conn.commit()

    # ----------------------------------------------------------- contracts
    def list_contracts(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM contracts ORDER BY project, contract_no")]

    def save_contract(self, data: dict) -> int:
        d = {k: (data.get(k).strip() if isinstance(data.get(k), str) else data.get(k)) for k in CONTRACT_COLUMNS}
        if not d.get("contract_no"):
            raise ValueError("Contract number is required")
        cid = data.get("id")
        if cid:
            self.conn.execute(f"UPDATE contracts SET {', '.join(f'{k}=?' for k in d)}, updated_at=? WHERE id=?",
                              list(d.values()) + [_now(), cid])
        else:
            cur = self.conn.execute(
                f"INSERT INTO contracts ({', '.join(d)}, updated_at) VALUES ({', '.join('?' * (len(d) + 1))})",
                list(d.values()) + [_now()])
            cid = cur.lastrowid
        self._log(None, "Contract saved", f"{d['contract_no']} – original value {logic.fmt_money(d.get('original_value'))}")
        self.conn.commit()
        return cid

    def delete_contract(self, cid: int):
        self.conn.execute("DELETE FROM contracts WHERE id=?", (cid,))
        self.conn.commit()

    def sync_contracts_from_vos(self) -> int:
        have = {logic.norm_key(r[0]) for r in self.conn.execute("SELECT contract_no FROM contracts")}
        added = 0
        rows = self.conn.execute(
            "SELECT TRIM(contract_no) c, project, location, contractor, COUNT(*) n FROM vo "
            "WHERE contract_no IS NOT NULL AND TRIM(contract_no)<>'' GROUP BY TRIM(contract_no), project "
            "ORDER BY n DESC").fetchall()
        for r in rows:
            k = logic.norm_key(r["c"])
            if k in have:
                continue
            have.add(k)
            self.conn.execute("INSERT INTO contracts (contract_no, project, location, contractor, currency, updated_at) "
                              "VALUES (?,?,?,?,?,?)", (r["c"], r["project"], r["location"], r["contractor"], "LKR", _now()))
            added += 1
        self.conn.commit()
        return added

    # ---------------------------------------------------------- attachments
    @property
    def attachments_dir(self):
        return pick_dir(self.folder, ATT_DIR, ATT_DIR_OLD)

    def list_attachments(self, vo_id) -> list[dict]:
        rows = [dict(r) for r in self.conn.execute("SELECT * FROM attachments WHERE vo_id=? ORDER BY id", (vo_id,))]
        for r in rows:
            r["path"] = os.path.join(self.attachments_dir, r["stored"])
        return rows

    def attachment_counts(self) -> dict:
        return {r[0]: r[1] for r in self.conn.execute("SELECT vo_id, COUNT(*) FROM attachments GROUP BY vo_id")}

    def add_attachment(self, vo_id, src: str) -> int:
        folder = os.path.join(self.attachments_dir, str(vo_id))
        os.makedirs(folder, exist_ok=True)
        base = os.path.basename(src)
        name, ext = os.path.splitext(base)
        target = base
        i = 2
        while os.path.exists(os.path.join(folder, target)):
            target = f"{name} ({i}){ext}"
            i += 1
        shutil.copy2(src, os.path.join(folder, target))
        stored = f"{vo_id}/{target}"
        cur = self.conn.execute(
            "INSERT INTO attachments (vo_id, filename, stored, size, added_at, added_by) VALUES (?,?,?,?,?,?)",
            (vo_id, target, stored, os.path.getsize(src), _now(), current_user()))
        self._log(vo_id, "Attachment added", target)
        self.conn.commit()
        return cur.lastrowid

    def delete_attachment(self, att_id, commit=True):
        r = self.conn.execute("SELECT * FROM attachments WHERE id=?", (att_id,)).fetchone()
        if not r:
            return
        try:
            os.remove(os.path.join(self.attachments_dir, r["stored"]))
        except OSError:
            pass
        self.conn.execute("DELETE FROM attachments WHERE id=?", (att_id,))
        self._log(r["vo_id"], "Attachment removed", r["filename"])
        if commit:
            self.conn.commit()

    # ---------------------------------------------------------------- users
    def list_users(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT id, username, full_name, role, active, created_at, last_login FROM users ORDER BY username")]

    def users_enabled(self) -> bool:
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE active=1").fetchone()[0] > 0

    def save_user(self, data: dict, password: str | None = None) -> int:
        uid = data.get("id")
        if data.get("role") not in ROLES:
            raise ValueError("Invalid role")
        if uid:
            self.conn.execute("UPDATE users SET username=?, full_name=?, role=?, active=? WHERE id=?",
                              (data["username"].strip(), data.get("full_name"), data["role"],
                               1 if data.get("active", 1) else 0, uid))
        else:
            if not password:
                raise ValueError("A password is required for new users")
            cur = self.conn.execute("INSERT INTO users (username, full_name, role, active, created_at) VALUES (?,?,?,?,?)",
                                    (data["username"].strip(), data.get("full_name"), data["role"], 1, _now()))
            uid = cur.lastrowid
        if password:
            salt = secrets.token_hex(16)
            self.conn.execute("UPDATE users SET salt=?, pw_hash=? WHERE id=?", (salt, hash_password(password, salt), uid))
        self._log(None, "User saved", f"{data['username']} ({data['role']})")
        self.conn.commit()
        return uid

    def delete_user(self, uid):
        self.conn.execute("DELETE FROM users WHERE id=?", (uid,))
        self.conn.commit()

    def verify_user(self, username: str, password: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),)).fetchone()
        if not r or not r["salt"]:
            return None
        if not secrets.compare_digest(hash_password(password, r["salt"]), r["pw_hash"]):
            return None
        self.conn.execute("UPDATE users SET last_login=? WHERE id=?", (_now(), r["id"]))
        self.conn.commit()
        return {k: r[k] for k in ("id", "username", "full_name", "role")}

    # ---------------------------------------------------------------- meta
    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_meta(self, key, value):
        self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", (key, "" if value is None else str(value)))
        self.conn.commit()

    # -------------------------------------------------------------- backup
    def backup_to(self, dest: str):
        bk = sqlite3.connect(dest)
        with bk:
            self.conn.backup(bk)
        bk.close()

    @property
    def backups_dir(self):
        return pick_dir(self.folder, BAK_DIR, BAK_DIR_OLD)

    def rolling_backup(self, keep=7) -> str | None:
        """One automatic backup per day, keeping the newest `keep` files."""
        return Database.rolling_backup_of(self.path, keep)

    @staticmethod
    def rolling_backup_of(db_path: str, keep=7) -> str | None:
        """Same as rolling_backup but with its own connection, so it can run on a worker thread
        (used when closing, so an unreachable shared folder can never stop the program closing)."""
        try:
            bdir = pick_dir(os.path.dirname(db_path), BAK_DIR, BAK_DIR_OLD)
            os.makedirs(bdir, exist_ok=True)
            prefix = BAK_PREFIX_OLD if os.path.basename(bdir) == BAK_DIR_OLD else BAK_PREFIX
            dest = os.path.join(bdir, f"{prefix}{date.today():%Y-%m-%d}.db")
            tmp = dest + ".part"            # written fully first, so a cut-off backup never replaces a good one
            src = sqlite3.connect(db_path, timeout=5)
            try:
                bk = sqlite3.connect(tmp)
                with bk:
                    src.backup(bk)
                bk.close()
            finally:
                src.close()
            os.replace(tmp, dest)
            files = sorted((f for f in glob.glob(os.path.join(bdir, "*.db")) if is_auto_backup(os.path.basename(f))),
                           key=lambda f: os.path.basename(f)[-13:-3])     # by the YYYY-MM-DD in the name
            for f in files[:-keep]:
                try:
                    os.remove(f)
                except OSError:
                    pass
            return dest
        except Exception:
            return None

    @staticmethod
    def restore(src: str, dest: str):
        test = sqlite3.connect(src)
        try:
            test.execute("SELECT COUNT(*) FROM vo").fetchone()
        finally:
            test.close()
        shutil.copyfile(src, dest)
