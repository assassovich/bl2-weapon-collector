from dataclasses import dataclass

GEAR = frozenset(("WillowWeapon", "WillowShield", "WillowClassMod", "WillowGrenadeMod", "WillowArtifact"))


def can_route(mode, shop_type, kind, buyback):
    return mode == 1 and shop_type in (0, 1, 2) and kind in GEAR and not buyback


def with_purchase_hint(text, key, label):
    hint = f'[{key}] {label}'
    return text if hint in text else f'{text}    {hint}'


@dataclass(frozen=True)
class Item:
    uid: int
    kind: str
    readied: bool


class Purchase:
    def __init__(self, owner, item, currency, wallet, existing_ids):
        self.owner, self.item, self.currency, self.wallet = owner, item, currency, wallet
        self.existing_ids = existing_ids
        self.price = None

    def receipt(self, owner, currency, price):
        if owner == self.owner and currency == self.currency and price > 0:
            self.price = price if self.price is None else -1

    def match(self, wallet, backpack):
        if not (self.price and self.price > 0 and self.wallet - wallet == self.price):
            return None
        if self.item.uid in self.existing_ids:
            return None
        matches = [i for i in backpack if i.uid == self.item.uid]
        if matches == [self.item] and not matches[0].readied:
            return matches[0]
        return None
