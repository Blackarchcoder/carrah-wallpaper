#!/usr/bin/env python3
"""Reproducible 4-platform release builder for CARRAH."""
import os, re, shutil, subprocess, sys, tempfile

def main():
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(repo, "app.py"), "r", encoding="utf-8") as f:
        m = re.search(r'APP_VERSION\s*=\s*"([0-9.]+)"', f.read())
    ver = sys.argv[1] if len(sys.argv) > 1 else (m.group(1) if m else "1.1.1")

    dist = os.path.expanduser("~/carrah-dist")
    os.makedirs(dist, exist_ok=True)
    base_win = os.path.join(dist, "Carrah-1.0.5-Windows-x64.zip")
    base_mac = os.path.join(dist, "Carrah-1.0.5-macOS.zip")
    if not os.path.exists(base_win):
        subprocess.run(["gh", "release", "download", "v1.0.5", "-R", "Blackarchcoder/carrah-wallpaper", "-p", "Carrah-1.0.5-Windows-x64.zip", "-D", dist], check=True)
    if not os.path.exists(base_mac):
        subprocess.run(["gh", "release", "download", "v1.0.5", "-R", "Blackarchcoder/carrah-wallpaper", "-p", "Carrah-1.0.5-macOS.zip", "-D", dist], check=True)

    code_files = ("app.py", "downloader.py", "wallpaper_engine.py", "carrah_icon.png", "carrah_icon.svg")
    for fn in ("app.py", "downloader.py", "wallpaper_engine.py"):
        subprocess.run([sys.executable, "-m", "py_compile", os.path.join(repo, fn)], check=True)

    w = tempfile.mkdtemp(prefix=f"carrah_build_{ver}_")
    starter = "/opt/carrah-wallpaper/starter_media"

    # 1. Debian .deb
    deb_root = os.path.join(w, "deb")
    for sub in ("DEBIAN", "opt/carrah-wallpaper", "usr/bin", "usr/share/applications", "usr/share/icons/hicolor/256x256/apps"):
        os.makedirs(os.path.join(deb_root, sub))
    for fn in code_files:
        shutil.copy2(os.path.join(repo, fn), os.path.join(deb_root, "opt/carrah-wallpaper", fn))
    if os.path.isdir(starter):
        shutil.copytree(starter, os.path.join(deb_root, "opt/carrah-wallpaper/starter_media"))
    shutil.copy2(os.path.join(repo, "carrah_icon.png"), os.path.join(deb_root, "usr/share/icons/hicolor/256x256/apps/carrah-wallpaper.png"))
    with open(os.path.join(deb_root, "usr/bin/carrah"), "w") as f:
        f.write("#!/usr/bin/env bash\nnohup python3 /opt/carrah-wallpaper/app.py >/dev/null 2>&1 &\n")
    os.chmod(os.path.join(deb_root, "usr/bin/carrah"), 0o755)
    with open(os.path.join(deb_root, "usr/share/applications/carrah-wallpaper.desktop"), "w") as f:
        f.write("[Desktop Entry]\nName=CARRAH\nComment=Live Music & Wallpaper for Linux OS\nExec=/usr/bin/carrah\nIcon=carrah-wallpaper\nTerminal=false\nType=Application\nCategories=AudioVideo;Video;Player;\nStartupWMClass=carrah-wallpaper\n")
    with open(os.path.join(deb_root, "DEBIAN/control"), "w") as f:
        f.write(f"Package: carrah-wallpaper\nVersion: {ver}\nSection: video\nPriority: optional\nArchitecture: all\nDepends: python3, python3-pyqt6, mpv, ffmpeg\nMaintainer: Blackarchcoder\nDescription: CARRAH Live Music & Wallpaper for Linux OS\n")
    deb_out = os.path.join(dist, f"carrah-wallpaper_{ver}_all.deb")
    subprocess.run(["dpkg-deb", "--build", deb_root, deb_out], check=True)

    # 2. Portable Linux tar.gz
    lin_d = os.path.join(w, f"carrah-wallpaper-{ver}-linux")
    os.makedirs(lin_d)
    for fn in code_files + ("README.md",):
        if os.path.exists(os.path.join(repo, fn)):
            shutil.copy2(os.path.join(repo, fn), os.path.join(lin_d, fn))
    if os.path.isdir(starter):
        shutil.copytree(starter, os.path.join(lin_d, "starter_media"))
    lin_out = os.path.join(dist, f"carrah-wallpaper-{ver}-linux.tar.gz")
    subprocess.run(["tar", "-czf", lin_out, "-C", w, f"carrah-wallpaper-{ver}-linux"], check=True)

    # 3. Full Windows x64 zip
    win_tmp = os.path.join(w, "win")
    os.makedirs(win_tmp)
    subprocess.run(["unzip", "-q", base_win, "-d", win_tmp], check=True)
    win_new = os.path.join(win_tmp, f"Carrah-{ver}-Windows-x64")
    os.rename(os.path.join(win_tmp, "Carrah-1.0.5-Windows-x64"), win_new)
    for fn in code_files:
        shutil.copy2(os.path.join(repo, fn), os.path.join(win_new, fn))
    win_out = os.path.join(dist, f"Carrah-{ver}-Windows-x64.zip")
    if os.path.exists(win_out):
        os.remove(win_out)
    subprocess.run(["zip", "-rq", win_out, f"Carrah-{ver}-Windows-x64"], cwd=win_tmp, check=True)

    # 4. Full macOS zip
    mac_tmp = os.path.join(w, "mac")
    os.makedirs(mac_tmp)
    subprocess.run(["unzip", "-q", base_mac, "-d", mac_tmp], check=True)
    mac_new = os.path.join(mac_tmp, f"Carrah-{ver}-macOS")
    os.rename(os.path.join(mac_tmp, "Carrah-1.0.5-macOS"), mac_new)
    for fn in code_files:
        shutil.copy2(os.path.join(repo, fn), os.path.join(mac_new, fn))
    shutil.copy2(os.path.join(repo, "packaging/Install & Launch Carrah.command"), os.path.join(mac_new, "Install & Launch Carrah.command"))
    mac_out = os.path.join(dist, f"Carrah-{ver}-macOS.zip")
    if os.path.exists(mac_out):
        os.remove(mac_out)
    subprocess.run(["zip", "-rq", mac_out, f"Carrah-{ver}-macOS"], cwd=mac_tmp, check=True)

    shutil.rmtree(w, ignore_errors=True)
    print(f"Built all 4 archives for v{ver} in {dist}")

if __name__ == "__main__":
    main()
