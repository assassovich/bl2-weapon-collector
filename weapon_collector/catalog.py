"""Persistent, exact-model part unlocks. No Unreal dependencies."""
from dataclasses import dataclass
import json
import logging
import os
import re
import tempfile
from time import time_ns
from pathlib import Path
from uuid import uuid4
from .i18n import tr


_AUTO_LIMIT = 5
_AUTO_NAME = re.compile(r"auto-\d{20}-[0-9a-f]{32}\.bak")
_BACKUP_PREFIXES = ("auto-", "before-reset-", "before-restore-")
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Backup:
    path: Path
    data: bytes
    rows: frozenset
    modified_ns: int


class Catalog:
    def __init__(self, path, *, auto_backup=False):
        self.path = Path(path)
        self.auto_backup = auto_backup

    @property
    def backup_dir(self):
        return self.path.with_name(self.path.stem + "-backups")

    @staticmethod
    def key(model, slot, part):
        return model.casefold(), slot, part.casefold()

    @classmethod
    def _decode(cls, data):
        raw = json.loads(data.decode("utf-8"))
        if (not isinstance(raw, dict) or type(raw.get("schema")) is not int
                or raw["schema"] != 1 or not isinstance(raw.get("parts"), list)):
            raise ValueError("Unsupported weapon catalog")
        rows = raw["parts"]
        if any(not isinstance(r, list) or len(r) != 3 or any(not isinstance(v, str) or not v for v in r) for r in rows):
            raise ValueError("Invalid weapon catalog")
        return {cls.key(*r) for r in rows}

    def snapshot(self):
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    def read(self):
        data = self.snapshot()
        return self._decode(data) if data is not None else set()

    def _backup_paths(self, prefix):
        return (p for p in self.backup_dir.glob(prefix + "*.bak") if not p.is_symlink() and p.is_file())

    def list_backups(self):
        backups = []
        for prefix in _BACKUP_PREFIXES:
            for path in self._backup_paths(prefix):
                try:
                    modified = path.stat().st_mtime_ns
                    data = path.read_bytes()
                    backups.append(Backup(path, data, frozenset(self._decode(data)), modified))
                except (OSError, ValueError, RecursionError):
                    continue
        return sorted(backups, key=lambda b: (b.modified_ns, b.path.name), reverse=True)

    @staticmethod
    def _write_bytes(data, directory, prefix, suffix):
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="wb", dir=directory, prefix=prefix,
                                         suffix=suffix, delete=False) as f:
            path = Path(f.name)
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            except Exception:
                f.close()
                path.unlink(missing_ok=True)
                raise
        return path

    def _record_auto_backup(self):
        enabled = self.auto_backup() if callable(self.auto_backup) else self.auto_backup
        if not enabled:
            return
        # A secondary backup failure cannot roll back an already committed donor mutation.
        try:
            data = self.path.read_bytes()
            self._decode(data)
            path = self.backup_dir / f"auto-{time_ns():020d}-{uuid4().hex}.bak"
            tmp = self._write_bytes(data, self.backup_dir, ".collector-", ".tmp")
            try:
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
            automatic = (p for p in self._backup_paths("auto-") if _AUTO_NAME.fullmatch(p.name))
            for old in sorted(automatic, reverse=True)[_AUTO_LIMIT:]:
                old.unlink(missing_ok=True)
        except (OSError, ValueError, RecursionError) as exc:
            _LOG.warning("Could not write or rotate automatic catalog backup: %s", exc)

    def reset(self, expected):
        original = self.snapshot()
        rows = self._decode(original) if original is not None else set()
        if rows != expected:
            raise ValueError(tr("err.catalog_confirm"))
        if not rows:
            return 0, None
        backup = self._write_bytes(original, self.backup_dir, "before-reset-", ".bak")
        tmp = self._stage(set())
        try:
            if self.snapshot() != original:
                raise ValueError(tr("err.catalog_confirm"))
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)
        return len(rows), backup

    def restore(self, backup, expected):
        """Restore only the validated bytes offered at confirmation, not a newer file."""
        path = backup.path
        if (path.parent != self.backup_dir or path.suffix != ".bak"
                or not path.name.startswith(_BACKUP_PREFIXES) or path.is_symlink()):
            raise ValueError(tr("err.catalog_confirm"))
        try:
            data = path.read_bytes()
        except FileNotFoundError as exc:
            raise ValueError(tr("err.catalog_confirm")) from exc
        if data != backup.data or self.snapshot() != expected:
            raise ValueError(tr("err.catalog_confirm"))
        count = len(self._decode(data))
        if data == expected:
            return count, None
        previous = None
        if expected is not None:
            previous = self._write_bytes(expected, self.backup_dir, "before-restore-", ".bak")
        tmp = self._write_bytes(data, self.path.parent, ".collector-", ".tmp")
        try:
            if self.snapshot() != expected:
                raise ValueError(tr("err.catalog_confirm"))
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)
        return count, previous

    def has(self, model, slot, part):
        return self.key(model, slot, part) in self.read()

    def rows(self, model, slot, current, choices):
        unlocked = self.read()
        return [(p, "installed" if p.casefold() == current.casefold() else
                 "unlocked" if self.key(model, slot, p) in unlocked else "locked") for p in choices]

    def can_apply(self, model, slot, part, choices):
        return part.casefold() in {p.casefold() for p in choices} and self.has(model, slot, part)

    def salvage(self, model, slot, part, remove, restore=lambda: None):
        return bool(self.salvage_parts(model, [(slot, part)], remove, restore))

    def salvage_parts(self, model, parts, remove, restore=lambda: None):
        return self._commit_parts(model, parts, remove, restore, apply_if_known=False)[1]

    def exchange(self, model, slot, removed, apply, restore):
        # Remember a compatible outgoing part only when the swap succeeds.
        parts = [(slot, removed)] if removed else []
        return self._commit_parts(model, parts, apply, restore, apply_if_known=True)[0]

    def salvage_batch(self, expected, discoveries, remove, restore):
        rows = self.read()
        if rows != expected:
            raise ValueError(tr("err.catalog_list"))
        additions = {self.key(*entry) for entry in discoveries} - rows
        tmp = self._stage(rows | additions) if additions else None
        try:
            try:
                remove()
                if tmp is not None:
                    os.replace(tmp, self.path)
            except Exception:
                restore()
                raise
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        if additions:
            self._record_auto_backup()
        return len(additions)

    def _stage(self, rows):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                         prefix=".collector-", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            try:
                json.dump({"schema": 1, "parts": sorted(rows)}, f, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            except Exception:
                f.close()
                tmp.unlink(missing_ok=True)
                raise
        return tmp

    def _commit_parts(self, model, parts, apply, restore, *, apply_if_known):
        rows = self.read()
        discovered = {}
        for slot, part in parts:
            key = self.key(model, slot, part)
            if key not in rows:
                discovered.setdefault(key, (slot, part))
        if not discovered:
            if not apply_if_known:
                return False, []
            try:
                return bool(apply()), []
            except Exception:
                restore()
                raise
        tmp = self._stage(rows | discovered.keys())
        try:
            try:
                if not apply():
                    return False, []
                os.replace(tmp, self.path)
            except Exception:
                restore()
                raise
        finally:
            tmp.unlink(missing_ok=True)
        self._record_auto_backup()
        return True, list(discovered.values())
