# ReplayMachine
A menu for arcade cabinets, made for real arcade controls and upright tube monitors. It runs on a Raspberry Pi 4 on top of [RetroPie](https://retropie.org.uk) 4.8: pick a game with the joystick, press a button, play.

![The menu: categories with their logos, and the buttons explained at the bottom](docs/menu.png)

> **Work in progress.** There is no installer yet, that is the plan for version 1.0. No games, game logos, screenshots or emulators are included.

## Features
**Menu**
- Games in categories, with Favorites, Greatest Hits and A to Z. Group them by genre, publisher or year.
- A simple menu with only your favorites, as tiles, logos or a carousel.
- Knows what a game is called, who made it and when: looked up when you add it, and kept. A game without a logo gets its title as one.
- Attract mode when nobody is there, and the sound of a game while you rest on it.

**Playing**
- Volume, coins and leaving a game with the cabinet's own buttons. Every button's job can be changed.
- Can switch a ServoStik between 4-way and 8-way for each game.

**Phone page**
- Watch and play from a phone or computer at home, add games, change categories, logos and all settings. Protected by a PIN.

**Looking after a tube monitor**
- Evens out a burned-in picture. Goes dark and closes forgotten games.

**Updates**
- By themselves, if you want: when nobody has touched the cabinet for a while, or only between two times of day. Never during a game.

## How to use it
| | |
|---|---|
| Open the settings | Hold 1P Start and pull the stick down in the menu |
| Only favorites / all games | Hold 1P Start and push the stick up in the menu |
| Volume | Hold 1P Start and push left or right |
| Add games | Copy them into the network folder `roms/arcade`, or use the phone page |
| Phone page | Settings > Network shows the address |
| Updates | Settings > Updates. Or by hand: save the missing files from the branch [`cab`](../../tree/cab) unopened into the network folder `all` |

## More
- [What is new](kit/CHANGELOG.md)
- [Changing the program](docs/BUILDING.md)
- License: [MIT](LICENSE). [Licenses](licenses) of the parts made by others: the menu is a changed copy of [RetroPie's EmulationStation](https://github.com/RetroPie/EmulationStation) (our changes are in `es/`) with pugixml, NanoSVG and RapidJSON inside; JSMpeg; the fonts Press Start 2P and Tiny5. Everything else, the look included, was made for ReplayMachine
