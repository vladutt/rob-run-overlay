# Rob Run Overlay

A Windows companion for **ROB RUN**. It marks the items in your inventory that belong to a collection, tells you where to
get the rest, and keeps the numbers you need in one panel.

## Start here

1. Install [Python 3.12](https://www.python.org/downloads/) (64-bit) and tick **"Add python.exe to PATH"** in the installer.
2. [**Download the ZIP**](https://github.com/vladutt/rob-run-overlay/archive/refs/heads/main.zip) and extract all of it to a folder.
3. Double-click **`Start overlay.bat`**. This is the file that starts the program.

The first start installs the libraries it needs, which can take a minute. It also makes a **Rob Run Overlay** shortcut with an
icon in the same folder: use that from then on, or copy it to your desktop. If something is missing, the window tells you what.

You need Windows 10 or 11. Windows may warn about a file from the internet: the program is open source, so you can read what it
does before you choose to run it.

![Stars on collection items](docs/overlay.png)

## What it does

**In the game**

- **Marks collection items** in your bag, safes, storages and car trunks, for all 34 collections and not only the active
  ones. The scan starts by itself when you open the inventory, or with a hotkey (F8 by default).
- **Shows where to get an item.** Hover a collection item, also on the collection table, to see the shops that sell it and
  the buildings where it can be looted.
- **Shows how many Mini Drills a key needs.** Hover the key and the number appears in its tooltip.

| Hover an item | Hover a key |
| --- | --- |
| ![Places under an item tooltip](docs/item.png) | ![Mini Drills in a key tooltip](docs/key.png) |

**In the panel**

- **Collections:** click an item once you have delivered it, and it is no longer marked unless another collection needs it.
- **Plants:** timers for your grow tables, with a sound and a note over the game when they are ready.
- **Decoders:** the base defense of every fence, house, garage and workshop, and how many decoders it takes.
- **Your choice** of collection types, a small star or a full frame, the hotkey, and starting together with the game.

![Collections](docs/panel.png)

| Plant timers | Decoders |
| --- | --- |
| ![Plant timers](docs/plants.png) | ![Decoders per building](docs/decoders.png) |

## Use

1. Set the game to **Borderless** or **Windowed**.
2. Start the overlay (`Start overlay.bat` or the shortcut). A short tutorial opens the first time; the **?** button shows it again.
3. Minimize the panel and play. Closing the panel stops the overlay.

The panel opens in a Microsoft Edge window, or in your default browser if Edge is missing. If something goes wrong, the
details are in `overlay.log`.

## Is it allowed?

ROB RUN uses Easy Anti-Cheat. This program does not read the game's memory, inject code, change game files or send input.
It does capture the screen, draw windows over the game, read the mouse position, and check whether Tab or I is pressed
while the game is active.

**It has not been approved by the game's developers or by Easy Anti-Cheat, and nobody can promise that it is allowed.**
Check the game's rules and use it at your own risk.

## Privacy

Everything runs on your computer and nothing is uploaded. Screenshots stay in memory, except the latest full scan, which is
kept in `last_scan.jpg`. It shows your whole game window, chat included, so look at it before sharing it.

## Good to know

- Hover notes for items and keys need the game in English.
- The collections and all numbers are from December 2026. A game update can change them.
- Places, drills, grow times and defense values come from the community. Loot is by chance.
- If an update redraws an item, it may not be marked until its new icon is added.
- The panel does not read the collection table; you tick items yourself. Collection numbers may differ from the game's.

## Sources and license

Data: the collections as listed by [OutputLag](https://outputlag.com/guides/rob-run-collection-table/) and
[Timesaver](https://timesaver.gg/blog/rob-run-collections), [ROB RUN Wiki](https://robrunwiki.com/en/items/) (item names, sizes and places,
shortened and grouped by building),
[robrun.info](https://robrun.info/items/), [robrun.city](https://robrun.city/raid) (drills and defense) and
[RobRun Companion](https://robruncompanion.com/guides/weed-grow-time/) (grow times). Panel font:
[Saira](https://github.com/Omnibus-Type/Saira), [SIL Open Font License](data/font/OFL.txt).

The program is released under the [GNU General Public License v3.0](LICENSE).

An unofficial fan project, not affiliated with the game's developers. ROB RUN, its icons (some read from the game's own
files) and its screenshots belong to their respective owners.
