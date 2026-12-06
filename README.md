# Weapon Collector for Borderlands 2

Two independently downloadable Willow2 Python SDK mods for **Borderlands 2 on PC**.

| Mod | What it does | Download | Illustrated guide |
| --- | --- | --- | --- |
| **Weapon Collector** | Dismantle spare gear, collect its compatible parts, and preview and install them in the native item inspector. | [0.8.9 release](https://github.com/assassovich/bl2-weapon-collector/releases/tag/weapon-collector-v0.8.9) | [Install and use the workshop](docs/weapon-collector.md) |
| **PickupAsTrash: Shop & Loot** | Buy one selected item as trash, hold Secondary Use to collect loot, and optionally auto-dismantle new pickups. Requires Tominator's original PickupAsTrash; Weapon Collector is optional. | [1.4.0 release](https://github.com/assassovich/bl2-weapon-collector/releases/tag/pickup-as-trash-vendor-v1.4.0) | [Install and use the add-on](docs/pickup-as-trash-vendor.md) |

Install the [Willow2 Python SDK](https://bl-sdk.github.io/willow2-mod-db/) first. Download the named `.sdkmod` file under **Assets**, not GitHub's **Source code** ZIP. Put the `.sdkmod` in `sdk_mods` without extracting it, restart the game, and enable it in **Mods**. The add-on's guide lists its additional requirements.

## Build from source

With Python 3.11 or newer, run from the repository root:

```console
python tools/build_sdkmods.py
python -m unittest discover -s tests -p test_release_layout.py
python tools/test_core.py
python tools/test_addon.py
```

This builds two installable archives into `dist/`. Testing and packaging do not require the game, and do not touch installed mods or saves. To verify a download, compare its SHA-256 with the corresponding release notes.

## Credits and bug reports

Weapon Collector and the Shop & Loot add-on are maintained by [assassovich](https://github.com/assassovich). Thanks to Tominator for the [original PickupAsTrash](https://bl-sdk.github.io/willow2-mod-db/mods/pickupastrash/), to apple1417 for its Enums and Structs dependencies, and to the Willow2 SDK community. None of those packages, game files, or player saves are bundled here.

Report issues through [GitHub Issues](https://github.com/assassovich/bl2-weapon-collector/issues). Describe your SDK/mod versions, what you did, and whether you were solo, hosting, or joining. Please do not post saves, full logs, private paths, addresses, or crash dumps.
