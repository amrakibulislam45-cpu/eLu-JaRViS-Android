"""
File Manager. All operations are restricted to FILES_ROOT (phone shared storage
after Android All files access is granted) and the app's own data folder, so the assistant can
never touch system files. Deletion moves files into a recycle folder first.
"""
import hashlib
import os
import shutil
import time
from pathlib import Path

from .. import config


class FileError(Exception):
    pass


CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp", ".svg"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".3gp"},
    "Audio": {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".amr"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md", ".epub"},
    "Spreadsheets": {".xls", ".xlsx", ".csv", ".ods"},
    "Presentations": {".ppt", ".pptx", ".odp"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "APKs": {".apk", ".xapk"},
    "Code": {".py", ".js", ".html", ".css", ".java", ".c", ".cpp", ".kt", ".json", ".sh", ".php"},
}


def roots():
    r = {"storage": config.FILES_ROOT.resolve(), "jarvis": config.DATA_DIR.resolve()}
    return r


def resolve(path: str = "", root: str = "storage") -> Path:
    base = roots().get(root)
    if base is None:
        raise FileError("অজানা root")
    p = (base / (path or "").lstrip("/")).resolve()
    if p != base and base not in p.parents:
        raise FileError("এই ফোল্ডারের বাইরে যাওয়ার অনুমতি নেই")
    return p


def _rel(p: Path, root: str) -> str:
    return str(p.relative_to(roots()[root])) if p != roots()[root] else ""


def _entry(p: Path, root: str):
    try:
        st = p.stat()
    except OSError:
        return None
    return {"name": p.name, "path": _rel(p, root), "dir": p.is_dir(), "size": st.st_size if p.is_file() else None,
            "modified": st.st_mtime, "ext": p.suffix.lower()}


def list_dir(path: str = "", root: str = "storage", show_hidden: bool = False):
    p = resolve(path, root)
    if not p.exists():
        raise FileError("ফোল্ডার পাওয়া যায়নি")
    if not p.is_dir():
        raise FileError("এটি ফোল্ডার নয়")
    items = []
    try:
        for c in p.iterdir():
            if not show_hidden and c.name.startswith("."):
                continue
            e = _entry(c, root)
            if e:
                items.append(e)
    except PermissionError:
        raise FileError("অনুমতি নেই। Android Settings থেকে All files access permission দিন।")
    items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"root": root, "path": _rel(p, root), "items": items}


def search(query: str, root: str = "storage", path: str = "", limit: int = 200, ext: str = None):
    base = resolve(path, root)
    q = query.lower().strip()
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "Android"]
        for name in filenames + dirnames:
            if q in name.lower() and (not ext or name.lower().endswith(ext.lower())):
                e = _entry(Path(dirpath) / name, root)
                if e:
                    out.append(e)
                if len(out) >= limit:
                    return out
    return out


def make_dir(path: str, root: str = "storage"):
    p = resolve(path, root)
    p.mkdir(parents=True, exist_ok=True)
    return _entry(p, root)


def write_file(path: str, content: str, root: str = "storage", overwrite: bool = False):
    p = resolve(path, root)
    if p.exists() and not overwrite:
        raise FileError("ফাইলটি আগে থেকেই আছে")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return _entry(p, root)


def save_bytes(path: str, data: bytes, root: str = "storage"):
    p = resolve(path, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return _entry(p, root)


def rename(path: str, new_name: str, root: str = "storage"):
    if "/" in new_name or new_name in ("", ".", ".."):
        raise FileError("অবৈধ নাম")
    p = resolve(path, root)
    if not p.exists():
        raise FileError("ফাইল পাওয়া যায়নি")
    target = p.with_name(new_name)
    if target.exists():
        raise FileError("এই নামে আগে থেকেই আছে")
    p.rename(target)
    return _entry(target, root)


def move(src: str, dest_dir: str, root: str = "storage", copy: bool = False):
    s = resolve(src, root)
    d = resolve(dest_dir, root)
    if not s.exists():
        raise FileError("উৎস ফাইল পাওয়া যায়নি")
    d.mkdir(parents=True, exist_ok=True)
    target = d / s.name
    if target.exists():
        target = d / f"{s.stem}_{int(time.time())}{s.suffix}"
    if copy:
        if s.is_dir():
            shutil.copytree(s, target)
        else:
            shutil.copy2(s, target)
    else:
        shutil.move(str(s), str(target))
    return _entry(target, root)


def delete(path: str, root: str = "storage"):
    """Moves into .jarvis_trash inside the root (recoverable)."""
    p = resolve(path, root)
    if not p.exists():
        raise FileError("ফাইল পাওয়া যায়নি")
    if p == roots()[root]:
        raise FileError("root ফোল্ডার মুছা যাবে না")
    trash = roots()[root] / ".jarvis_trash"
    trash.mkdir(exist_ok=True)
    target = trash / f"{int(time.time())}_{p.name}"
    shutil.move(str(p), str(target))
    return {"trashed": str(target.name)}


def organize(path: str, root: str = "storage", dry_run: bool = False):
    """Sorts files of a folder into category subfolders (Images, Videos, ...)."""
    base = resolve(path, root)
    if not base.is_dir():
        raise FileError("ফোল্ডার নয়")
    moves = []
    for f in base.iterdir():
        if not f.is_file() or f.name.startswith("."):
            continue
        cat = next((c for c, exts in CATEGORIES.items() if f.suffix.lower() in exts), None)
        if not cat:
            continue
        dest = base / cat
        moves.append({"file": f.name, "to": cat})
        if not dry_run:
            dest.mkdir(exist_ok=True)
            target = dest / f.name
            if target.exists():
                target = dest / f"{f.stem}_{int(time.time())}{f.suffix}"
            shutil.move(str(f), str(target))
    return {"folder": _rel(base, root), "moved": len(moves), "moves": moves, "dry_run": dry_run}


def storage_usage():
    out = {}
    for name, p in roots().items():
        try:
            u = shutil.disk_usage(p)
            out[name] = {"total": u.total, "used": u.used, "free": u.free}
        except OSError:
            pass
    return out


def sha256(path: str, root: str = "storage"):
    p = resolve(path, root)
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
