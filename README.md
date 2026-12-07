# Willow2 Mods for Borderlands 2

Three independently downloadable Willow2 Python SDK mods for **Borderlands 2 on PC**.

| Mod | What it does | Download | Illustrated guide |
| --- | --- | --- | --- |
| **Weapon Collector** | Dismantle spare gear, collect its compatible parts, and preview and install them in the native item inspector. | [0.8.9 release](https://github.com/assassovich/bl2-weapon-collector/releases/tag/weapon-collector-v0.8.9) | [Install and use the workshop](docs/weapon-collector.md) |
| **PickupAsTrash: Shop & Loot** | Tap Secondary Use to pick up one item as trash. In solo play, buy one item as trash or hold to collect loot. Weapon Collector is optional for auto-dismantling. | [1.4.3 release](https://github.com/assassovich/bl2-weapon-collector/releases/tag/pickup-as-trash-vendor-v1.4.3) | [Controls and BASA troubleshooting](docs/pickup-as-trash-vendor.md) |
| **Field Storage — Bank & Stash** | Open the native character bank or shared stash with rebindable shortcuts. No storage resources are loaded at startup. | [0.4.0 preview](https://github.com/assassovich/bl2-weapon-collector/releases/tag/field-storage-v0.4.0) | [Controls and co-op limitations](docs/field-storage.md) |

Install the [Willow2 Python SDK](https://bl-sdk.github.io/willow2-mod-db/) first. If downloading a published release, use the named `.sdkmod` file under **Assets**, not GitHub's **Source code** ZIP. Put the `.sdkmod` in `sdk_mods` without extracting it, restart the game, and enable it in **Mods**. For Shop & Loot, disable the older PickupAsTrash if installed.

## Build from source

With Python 3.11 or newer, run from the repository root:

```console
python tools/build_sdkmods.py
python -m unittest discover -s tests -p test_release_layout.py
python tools/test_core.py
python tools/test_addon.py
python -m unittest discover -s tests/field_storage
```

This builds three installable archives into `dist/`. Testing and packaging do not require the game, and do not touch installed mods or saves. To verify a download, compare its SHA-256 with the corresponding release notes.

## Credits and bug reports

Maintained by [assassovich](https://github.com/assassovich). Thanks to Tominator for the [original PickupAsTrash](https://bl-sdk.github.io/willow2-mod-db/mods/pickupastrash/), to PyrexBLJ for [Bank & Stash Anywhere](https://bl-sdk.github.io/willow2-mod-db/mods/bankstashanywherebasa/), and to the Willow2 SDK community. Neither original mod, its libraries, nor any game files or player saves are bundled here.

Report issues through [GitHub Issues](https://github.com/assassovich/bl2-weapon-collector/issues). Describe your SDK/mod versions, what you did, and whether you were solo, hosting, or joining. Please do not post saves, full logs, private paths, addresses, or crash dumps.
