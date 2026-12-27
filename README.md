# CARRAH — Live Music & Wallpaper for Linux OS (v1.1.8)

**Dedicated to Carole (Mom) & Tarrah (Sister)**

![CARRAH Live Preview](preview.png)

CARRAH is a lightweight, native Linux live wallpaper and ambient music studio built with **PyQt6** and **mpv**. Pin high-definition looping videos directly to your desktop background layer—complete with stereo audio, a 5-band equalizer, offline ID3/waveform cover cards, and built-in media importing.

---

[![Get it from the Snap Store](https://snapcraft.io/en/dark/install.svg)](https://snapcraft.io/carrah-wallpaper)

```bash
sudo snap install carrah-wallpaper
```

## Included "Batteries-Included" Starter Pack (7 Tracks)
No empty library on first launch—CARRAH v1.1.8 ships with **7 loudness-normalized (`-16 LUFS`) live wallpapers and cello pieces** ready to play out of the box:

1. **Cozy Hearth Fireplace (Crackling Wood)** — Full-screen 1080p seamless hearth loop
2. **Roaring Stone Fireplace (Deep Hearth)** — Warm ambient flame roar and crackle
3. **Molten Lava Flow (Sub-Bass Rumble)** — Deep low-end volcanic rumble mastered for tactile bass
4. **Midnight Thunderstorm (Rain on Glass)** — Dark moody window rain with distant rolling thunder
5. **Dark Night Storm (Heavy Downpour & Thunder)** — Intense night storm ambience
6. **Haydn — Cello Concerto in C Major (I. Moderato)** — Dedicated to Carole & Tarrah
7. **Dark Neoclassical Cello — When Silence Watches** — Atmospheric solo cello suite

---

## Features
- **Isolated Family Profiles, PIN Lock & Kids Safe Mode:** Create separate libraries per family member, protect profiles with a salted SHA-256 PIN, lock downloads/deletes in Kids Safe Mode, or delete custom profiles cleanly from the Security menu.
- **1-Click Opt-In Updater (`Update CARRAH` & `Update yt-dlp`):** Updates are never forced—click **Update CARRAH** anytime to stage and verify the latest app code without touching your `library/`, `profiles/`, or PINs. Every past release (`v1.0.5`, `v1.1.0`, `v1.1.8`) remains permanently available on the **Releases** page for older setups.
- **True Desktop Layer Pinning:** Uses persistent `mpv` IPC + `_NET_WM_WINDOW_TYPE_DESKTOP` (`wmctrl`/`xdotool`) so desktop icons and panels stay cleanly above your live wallpaper.
- **5-Band Equalizer & Volume Control:** Real-time audio shaping with presets (*Flat*, *Dark Club / Bass*, *Deep Sub*, *Vocal / Clear*).
- **Media Library & Importer:** Add local `.mp4`, `.mkv`, `.webm`, `.mp3`, `.flac`, or `.wav` files/folders, or fetch media via `yt-dlp`.
- **Automatic Cover & Cyber-Waveform Cards:** Extracts embedded album art or generates clean visual thumbnails automatically.

---

## Installation (Ubuntu / Debian & Linux)

### Option 1: Debian / Ubuntu `.deb` Package (Recommended)
Download `carrah-wallpaper_1.1.8_all.deb` from the **[Releases](https://github.com/Blackarchcoder/carrah-wallpaper/releases)** page and install:
```bash
sudo apt install ./carrah-wallpaper_1.1.8_all.deb
```

### Option 2: Portable Linux Bundle (`.tar.gz`)
Download `carrah-wallpaper-1.1.8-linux.tar.gz` from **[Releases](https://github.com/Blackarchcoder/carrah-wallpaper/releases)**, extract, and run the installer:
```bash
tar -xzf carrah-wallpaper-1.1.8-linux.tar.gz
cd carrah-wallpaper-1.1.8-linux
chmod +x install.sh && ./install.sh
```

### Launch
Open **CARRAH Live Wallpaper** from your Applications menu, or launch from any terminal:
```bash
carrah
```

---

### Option 3: Windows 10 / 11 (64-bit)
Download [Carrah-1.1.8-Windows-x64.zip](https://github.com/Blackarchcoder/carrah-wallpaper/releases/download/v1.1.8/Carrah-1.1.8-Windows-x64.zip), extract the folder, and double-click **`Launch Carrah.vbs`** (Python, PyQt6, `mpv`, `ffmpeg`, `yt-dlp`, and all 7 starter tracks are pre-bundled).

### Option 4: macOS (Apple Silicon & Intel)
Download [Carrah-1.1.8-macOS.zip](https://github.com/Blackarchcoder/carrah-wallpaper/releases/download/v1.1.8/Carrah-1.1.8-macOS.zip), extract the folder, and double-click **`Install & Launch Carrah.command`**.

- **First-Launch Gatekeeper Note (Unsigned Open-Source Build):** If macOS says *"cannot be opened because it is from an unidentified developer"*, click **OK**, open **System Settings -> Privacy & Security**, scroll down and click **Open Anyway** (or run `xattr -cr /path/to/Carrah-1.1.8-macOS` in Terminal).

## Bug Reports, Install Help & Questions
- **GitHub Issues:** Open an issue in the **[Issues](https://github.com/Blackarchcoder/carrah-wallpaper/issues)** tab with your Linux distro, desktop environment (X11/Wayland), and terminal output.
- **Direct Email:** `carrah.dev@proton.me`
