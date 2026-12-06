"""Guest-owned backpack workshop in public online sessions."""
from . import lan_workshop as lan, runtime as rt
from .i18n import tr


def public_guest(pc):
    try:
        found = lan.objects(pc)
        if found is None:
            return None
        bag, identities = found
        world = pc.WorldInfo
        if int(world.NetMode) != 3 or int(pc.Role) != 2 or not pc.IsInPublicOnlineGame():
            return None
        if not world.GRI:
            return None
        peers = tuple(world.GRI.PRIArray)
        if len(peers) < 2 or not all(peers) or pc.PlayerReplicationInfo not in peers:
            return None
        host = str(pc.GetServerNetworkAddress()).strip()
        if not host or host.casefold() == 'none':
            return None
        return bag, (identities, host, tuple(sorted(lan.addr(x) for x in peers)))
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None


class Session:
    def __init__(self, current, anchor, classify=None):
        self.current, self.anchor = current, anchor
        self.classify = classify

    def get(self, *, connected=True):
        pc = self.current()
        if not connected:
            found = lan.objects(pc)
            if found and found[1] == self.anchor[0]:
                return pc, found[0]
            raise ValueError(tr('public.changed'))
        found = (self.classify or public_guest)(pc)
        if not found or found[1] != self.anchor:
            raise ValueError(tr('public.changed'))
        return pc, found[0]

    def actor(self, key):
        pc, bag = self.get()
        gun = rt.selected(bag, key)
        if not lan.eligible(pc,gun):
            raise ValueError(tr('err.protected'))
        return pc, gun

    def preview(self, key, slot, part, expected, catalog):
        pc, item = self.actor(key)
        checked, bag = self.get()
        if checked != pc or slot not in lan.slot_order(item):
            raise ValueError(tr('err.protected'))
        clone = rt.preview_in_inventory(pc,bag,key,slot,part,expected,catalog,
                                       allow_locked=True,reselect_names=True,local_only=True)
        try:
            self.get()
            return clone
        except BaseException:
            clone.Destroy()
            raise

    def install(self, key, part, catalog, slot, expected):
        return lan.install(self, key, part, catalog, slot, expected, local_preview=True)


def open_session(pc,current):
    found = public_guest(pc)
    return Session(current, found[1]) if found else None


def coop_participant(pc):
    """Identify a local player in a playable listen-host or guest session."""
    try:
        found = lan.objects(pc)
        if not found:
            return None
        bag, identities = found
        world = pc.WorldInfo
        mode, role = int(world.NetMode), int(pc.Role)
        if (mode, role) not in ((2, 3), (3, 2)) or not world.GRI:
            return None
        peers = tuple(world.GRI.PRIArray)
        if not all(peers) or pc.PlayerReplicationInfo not in peers:
            return None
        if len(peers) < 2 and (mode == 3 or not rt.public_online(pc)):
            return None
        # The live replication info anchors the session even when Steam relay
        # sessions don't expose a server IP or aren't advertised as public.
        return bag, (identities, mode, lan.addr(world.GRI), tuple(sorted(lan.addr(x) for x in peers)))
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None


def open_coop_session(pc, current):
    found = coop_participant(pc)
    return Session(current, found[1], coop_participant) if found else None
