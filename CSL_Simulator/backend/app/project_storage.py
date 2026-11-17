"""One project-owned data root, independent of checkout and agent working directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil


def data_root():
    root = Path(os.environ.get("OPENWAM_DATA_ROOT", str(Path.home() / "OpenWAM-data"))).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    marker = root / ".openwam-storage.json"
    try:
        with marker.open("x", encoding="utf-8") as stream:
            json.dump({"project": "OpenWAM", "schema": 1}, stream)
    except FileExistsError:
        pass
    if json.loads(marker.read_text(encoding="utf-8")).get("project") != "OpenWAM":
        raise ValueError("保管先は別プロジェクトに属しています")
    return root


def project_dir(*parts):
    root = data_root()
    path = root.joinpath(*parts).resolve()
    if path == root or not path.is_relative_to(root):
        raise ValueError("OpenWAM専用保管先の外には保存できません")
    path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_output_dir(repo):
    # Concurrent checkouts retain separate transient filenames inside the same root.
    key = hashlib.sha256(str(Path(repo).resolve()).casefold().encode()).hexdigest()[:12]
    return project_dir("active", "runtime", "legacy", key)


def cache_dir():
    root = data_root()
    requested = os.environ.get("OPENWAM_CACHE_DIR")
    if requested:
        path = Path(requested).expanduser().resolve()
        if not path.is_relative_to(root) or path == root:
            raise ValueError("OPENWAM_CACHE_DIRはOpenWAM専用保管先の中に指定してください")
        path.mkdir(parents=True, exist_ok=True)
        return path
    return project_dir("active", "cache", "legacy")


def ensure_headroom(required_bytes=5 * 1024**3):
    free = shutil.disk_usage(data_root()).free
    if free < required_bytes:
        raise OSError(f"OpenWAM保管先の空き容量不足: {free / 1024**3:.2f} GiB。新しい計算を開始しません。")


def cache_write_allowed(path, incoming_bytes):
    # Bypass optional new cache copies; never silently delete scientific evidence.
    try:
        size = sum(p.stat().st_size for p in Path(path).glob("*") if p.is_file())
        return size + incoming_bytes <= 1024**3 and shutil.disk_usage(data_root()).free - incoming_bytes >= 5 * 1024**3
    except OSError:
        return False
