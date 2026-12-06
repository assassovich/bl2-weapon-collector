"""Wishlist IDs are shared across saves; matching never uses localized names."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def visible_rarity(raw):
    # BL2's native RarityLevelColors has two orange Legendary rows: 5 and
    # 7–10. In particular 6 is the separately colored E-tech row, not orange.
    # Leave all other scores distinct, including special/unknown colors.
    raw = int(raw)
    return 5 if 7 <= raw <= 10 else raw


def wish_key(model, rarity, slot, part):
    return model.casefold(), visible_rarity(rarity), slot, part.casefold()


@dataclass(frozen=True)
class LootSignature:
    model: str
    rarity: int
    parts: tuple


@dataclass(frozen=True)
class LootMatch:
    new: tuple
    wanted: tuple


def classify(drop, wishes, known):
    new, wanted = [], []
    for slot, part in dict.fromkeys(drop.parts):
        model, rarity, slot, normalized = wish_key(drop.model, drop.rarity, slot, part)
        if (model, slot, normalized) in known:
            continue
        row = slot, part
        new.append(row)
        if (model, rarity, slot, normalized) in wishes:
            wanted.append(row)
    return LootMatch(tuple(new), tuple(wanted))


class WishlistChanged(ValueError):
    pass


class Wishlist:
    def __init__(self, path):
        self.path = Path(path)

    def snapshot(self):
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    @staticmethod
    def _decode_raw(snapshot):
        if snapshot is None:
            return set()
        data = json.loads(snapshot.decode('utf-8'))
        if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('parts'), list):
            raise ValueError('Invalid wishlist')
        rows = data['parts']
        if any(not isinstance(row, list) or len(row) != 4 or type(row[1]) is not int or
               any(not isinstance(row[i], str) or not row[i] for i in (0, 2, 3)) for row in rows):
            raise ValueError('Invalid wishlist row')
        return {(model.casefold(), rarity, slot, part.casefold()) for model, rarity, slot, part in rows}

    def read(self):
        return {wish_key(*row) for row in self._decode_raw(self.snapshot())}

    def parts_for(self, model, rarity, slot):
        group = (model.casefold(), visible_rarity(rarity), slot)
        return {part for m,r,s,part in self.read() if (m,r,s) == group}

    def toggle(self, model, rarity, slot, part):
        key = wish_key(model, rarity, slot, part)
        rows = self._decode_raw(self.snapshot())
        # Keep schema 1 and raw scores on disk. Existing marks work without a
        # migration, and old builds can still read newly saved rows.
        aliases = {row for row in rows if wish_key(*row) == key}
        add = not aliases
        if add:
            rows.add((key[0], int(rarity), key[2], key[3]))
        else:
            rows.difference_update(aliases)
        staged = self._stage_rows(rows)
        try:
            os.replace(staged, self.path)
        finally:
            staged.unlink(missing_ok=True)
        return add

    def reset_plan(self):
        snapshot = self.snapshot()
        return snapshot, self._count(snapshot)

    @classmethod
    def _count(cls, snapshot):
        return len({wish_key(*row) for row in cls._decode_raw(snapshot)})

    def reset(self, expected):
        if self.snapshot() != expected:
            raise WishlistChanged('Wishlist changed after the confirmation was opened')
        count = self._count(expected)
        if not count:
            return 0
        staged = self._stage_rows(())
        try:
            backup = self.path.with_name(self.path.stem + '-backups')
            self._stage(expected, backup, 'before-reset-', '.bak')
            if self.snapshot() != expected:
                raise WishlistChanged('Wishlist changed after the confirmation was opened')
            os.replace(staged, self.path)
        finally:
            staged.unlink(missing_ok=True)
        return count

    def _stage_rows(self, rows):
        data = (json.dumps({'schema': 1, 'parts': sorted(rows)}, indent=2) + '\n').encode('utf-8')
        return self._stage(data, self.path.parent, '.wishlist-', '.tmp')

    @staticmethod
    def _stage(data, directory, prefix, suffix):
        directory.mkdir(parents=True, exist_ok=True)
        staged = None
        try:
            with NamedTemporaryFile(mode='wb', dir=directory, prefix=prefix, suffix=suffix, delete=False) as f:
                staged = Path(f.name)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            return staged
        except BaseException:
            if staged is not None:
                staged.unlink(missing_ok=True)
            raise
