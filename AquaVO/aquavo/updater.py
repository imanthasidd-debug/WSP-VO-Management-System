"""Auto-update: looks for a newer 'AquaVO-Setup-x.y.z.exe' in a shared folder."""
from __future__ import annotations

import glob
import os
import re
import subprocess

from . import theme


def _ver(s):
    return tuple(int(x) for x in s.split("."))


def find_update(folder: str | None):
    """Returns (version_str, installer_path) when a newer installer exists, else None."""
    if not folder or not os.path.isdir(folder):
        return None
    best = None
    for p in glob.glob(os.path.join(folder, "AquaVO-Setup-*.exe")):
        m = re.search(r"AquaVO-Setup-(\d+\.\d+\.\d+)\.exe$", os.path.basename(p), re.I)
        if not m:
            continue
        v = m.group(1)
        if _ver(v) > _ver(theme.VERSION) and (best is None or _ver(v) > _ver(best[0])):
            best = (v, p)
    return best


def launch_installer(path):
    """Starts the installer (it closes the running app itself via Inno Setup's restart manager)."""
    subprocess.Popen([path, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"], close_fds=True)
