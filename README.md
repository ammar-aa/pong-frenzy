# 🟣 Neon Pong

A modern, neon-styled take on classic Pong — built with **Python + Pygame**. Features local 2-player, vs CPU, LAN multiplayer, random battle buffs, and fully synthesized sound effects (no audio files needed).

![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![Pygame](https://img.shields.io/badge/pygame-2.x-green.svg)
![License](https://img.shields.io/badge/license-Unlicense-lightgrey.svg)

---

## ✨ Features

- 🎮 **1 Player vs CPU** — adjustable AI difficulty
- 👥 **2 Player local** — same keyboard, split controls
- 🌐 **LAN Multiplayer** — host/join over local network (UDP)
- 🎨 **Customizable colors** — pick neon colors for both paddles and the ball
- ⚡ **Random battle buffs** — Speed Surge, Slow Motion, Mega/Tiny Pad, Freeze, Curve Ball, Ghost Ball
- 📈 **Ball momentum** — rallies speed up the longer they go
- 🔊 **Synthesized sound effects** — generated at runtime with NumPy, no audio files
- 🖥️ **1920×1080** native resolution

---

## 📂 Files

| File | Description |
|---|---|
| `neon_pong.py` | Desktop game (Python + Pygame), 1920×1080 |

---

## 🚀 Getting Started

### Requirements
- Python 3.8 or newer
- `pygame`
- `numpy`

### Install dependencies
```bash
pip install pygame numpy
```

### Run the game
```bash
python neon_pong.py
```

---

## 🕹️ Controls

| Action | Key |
|---|---|
| Player 1 — Move | `W` / `S` |
| Player 2 — Move | `↑` / `↓` |
| Pause / Resume | `SPACE` |
| Back to Menu | `ESC` |

---

## 🌐 LAN Multiplayer

1. One player selects **LAN Multiplayer → Host Game** — their local IP is displayed on screen.
2. The other player selects **LAN Multiplayer → Join Game** and enters that IP.
3. Both players must be connected to the **same WiFi/network**.

> Uses UDP on port `5555`. If the connection fails, check your firewall settings or try a different network.

---

## ⚡ Buffs

Random buffs activate automatically during gameplay — no pickups to chase, just timed events:

| Buff | Effect |
|---|---|
| Speed Surge | Ball speed increases sharply |
| Slow Motion | Ball speed decreases |
| Mega Pad | Target paddle grows |
| Tiny Pad | Target paddle shrinks |
| Freeze | Target paddle is frozen |
| Curve Ball | Ball follows a winding sine-wave path |
| Ghost Ball | Ball passes through paddles |

---

## 🛠️ Building a Standalone `.exe` (Windows)

You can package `neon_pong.py` into a single `.exe` so it runs on any Windows PC without Python installed.

### 1. Install PyInstaller
```bash
pip install pyinstaller
```

### 2. Build the executable
From the folder containing `neon_pong.py`:
```bash
pyinstaller --onefile --noconsole --name "NeonPong" neon_pong.py
```

| Flag | Purpose |
|---|---|
| `--onefile` | Bundles everything into a single `.exe` |
| `--noconsole` | Hides the background console window |
| `--name` | Sets the output file name |

### 3. Find your executable
```
dist/NeonPong.exe
```
This file is fully standalone — copy it anywhere and run it directly.

### 4. (Optional) Add a custom icon
```bash
pyinstaller --onefile --noconsole --name "NeonPong" --icon=icon.ico neon_pong.py
```
Convert any image to `.ico` for free at [icoconvert.com](https://icoconvert.com).

### ⚠️ Antivirus false positives
PyInstaller `.exe` files are occasionally flagged by antivirus software as a false positive — this is a known, harmless side effect of how PyInstaller bundles Python. You can verify safety by uploading the file to [VirusTotal](https://www.virustotal.com).

---

## 📦 Repository Structure (suggested)

```
neon-pong/
├── neon_pong.py
├── README.md
├── LICENSE
└── icon.ico        (optional)
```

---

## 📜 License

This project is released under **The Unlicense** — fully public domain. No restrictions, no attribution required. Use it, modify it, sell it, do whatever you want with it. See [LICENSE](LICENSE) for the full text.

---

## 🙌 About this project

This game was built entirely by **Claude (Anthropic's AI)**, written end-to-end through conversation — no manual coding was done by hand. It's a fun side project exploring how far AI-assisted game development can go, from gameplay mechanics to neon visual effects to procedural sound synthesis. Feel free to fork it, break it, and make it your own.
