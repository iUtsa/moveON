"""Back up every file MoveON touches in the destination profile, and put it back on undo."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

DEFAULT_ROOT = Path.home() / "MoveON-Backups"


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


class Backup:
    def __init__(self, root: Path, browser_key: str, user_data_dir: Path, dst_dir: str, src_dir: str,
                 enabled: bool = True):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = Path(root) / f"{stamp}_{dst_dir.replace(' ', '_')}"
        self.profile_path = Path(user_data_dir) / dst_dir
        self.enabled = enabled
        self._seen: set[str] = set()
        self.manifest = {
            "format": 1,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "browser": browser_key,
            "user_data_dir": str(user_data_dir),
            "profile_dir": dst_dir,
            "from_profile_dir": src_dir,
            "saved": [],    # files that existed and were copied here first
            "created": [],  # files that did not exist and were added by MoveON
            "restored": False,
        }

    def protect(self, path: Path) -> None:
        """Call before changing or deleting `path` (inside the destination profile)."""
        if not self.enabled:
            return
        rel = path.relative_to(self.profile_path).as_posix()
        if rel in self._seen:
            return
        self._seen.add(rel)
        if path.exists() or path.is_symlink():
            _copy(path, self.dir / "files" / rel)
            self.manifest["saved"].append(rel)
        else:
            self.manifest["created"].append(rel)
        self.save()

    def save(self) -> None:
        if not self.enabled:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "manifest.json").write_text(json.dumps(self.manifest, indent=2), encoding="utf-8")


def list_backups(root: Path = DEFAULT_ROOT, include_restored: bool = False) -> list[tuple[Path, dict]]:
    """Backups, newest first."""
    out = []
    if not Path(root).is_dir():
        return out
    for d in sorted(Path(root).iterdir(), reverse=True):
        m = d / "manifest.json"
        if not m.exists():
            continue
        try:
            manifest = json.loads(m.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if include_restored or not manifest.get("restored"):
            out.append((d, manifest))
    return out


def restore(backup_dir: Path) -> dict:
    """Put the destination profile back exactly as it was before the move."""
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    profile = Path(manifest["user_data_dir"]) / manifest["profile_dir"]
    for rel in manifest["created"]:
        _remove(profile / rel)
    for rel in manifest["saved"]:
        _remove(profile / rel)
        _copy(backup_dir / "files" / rel, profile / rel)
    manifest["restored"] = True
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
