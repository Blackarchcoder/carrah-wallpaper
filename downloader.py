import hashlib
import json
import os
import random
import re
import shutil
import subprocess
try:
    from PyQt6.QtCore import QThread, pyqtSignal
except Exception:
    from PyQt5.QtCore import QThread, pyqtSignal
import sys
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

if os.name == "nt":
    _orig_run = subprocess.run
    _orig_popen = subprocess.Popen
    def _win_kw():
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        return {"startupinfo": si, "creationflags": 0x08000000}
    def _silent_run(*a, **kw):
        merged = {**_win_kw(), **kw}
        return _orig_run(*a, **merged)
    def _silent_popen(*a, **kw):
        merged = {**_win_kw(), **kw}
        return _orig_popen(*a, **merged)
    subprocess.run = _silent_run
    subprocess.Popen = _silent_popen

def _find_tool(name: str) -> str:
    base = os.path.dirname(os.path.abspath(__file__))
    exe = f"{name}.exe" if IS_WIN else name
    for p in (os.path.join(base, "bin", exe), os.path.expanduser(f"~/.local/bin/{exe}")):
        if os.path.exists(p):
            return p
    return shutil.which(exe) or shutil.which(name) or exe


AUDIO_EXTS = (".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma", ".alac", ".aiff", ".aif")
VIDEO_EXTS = (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".wmv", ".flv", ".ts", ".mts", ".m2ts", ".ogv", ".3gp", ".mpg", ".mpeg")
MEDIA_EXTS = AUDIO_EXTS + VIDEO_EXTS

def is_audio_only(file_path: str) -> bool:
    return file_path.lower().endswith(AUDIO_EXTS)

def _extract_embedded_art(media_path: str, thumb_path: str) -> bool:
    try:
        raw_img = thumb_path + ".raw"
        for args in (
            [_find_tool("ffmpeg"), "-y", "-i", media_path, "-an", "-c:v", "copy", raw_img + ".jpg"],
            [_find_tool("ffmpeg"), "-y", "-i", media_path, "-map", "0:v", "-frames:v", "1", raw_img + ".png"],
        ):
            subprocess.run(args, capture_output=True, check=False)
            for ext in (".jpg", ".png"):
                cand = raw_img + ext
                if os.path.exists(cand) and os.path.getsize(cand) > 0:
                    subprocess.run(
                        [
                            _find_tool("ffmpeg"), "-y", "-i", cand,
                            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=#090906",
                            "-q:v", "2", thumb_path,
                        ],
                        capture_output=True,
                        check=False,
                    )
                    try:
                        os.remove(cand)
                    except OSError:
                        pass
                    if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
                        return True

        # Direct binary ID3 APIC / JPEG scanner for MP3 files
        try:
            with open(media_path, "rb") as f:
                header = f.read(3 * 1024 * 1024)
            jpg_start = header.find(b"\xff\xd8\xff")
            jpg_end = header.find(b"\xff\xd9", jpg_start) if jpg_start != -1 else -1
            if jpg_start != -1 and jpg_end != -1 and (jpg_end - jpg_start) > 2048:
                raw_jpg = thumb_path + ".apic.jpg"
                with open(raw_jpg, "wb") as out:
                    out.write(header[jpg_start : jpg_end + 2])
                subprocess.run(
                    [
                        _find_tool("ffmpeg"), "-y", "-i", raw_jpg,
                        "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=#090906",
                        "-q:v", "2", thumb_path,
                    ],
                    capture_output=True,
                    check=False,
                )
                try:
                    os.remove(raw_jpg)
                except OSError:
                    pass
                if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
                    return True
        except Exception:
            pass
        return False

    except Exception:
        return False

def _generate_styled_cover(media_path: str, thumb_path: str) -> str:
    # 100% thread-safe pure-Python PPM -> JPG generator (never touches Qt GUI thread)
    try:
        w, h = 640, 360
        seed = int(hashlib.md5(os.path.basename(media_path).encode("utf-8")).hexdigest()[:8], 16)
        rng = random.Random(seed)

        num_bars = 48
        bar_heights = [rng.randint(18, 130) for _ in range(num_bars)]
        bar_colors = [(192, 38, 211) if i % 2 == 0 else (153, 27, 27) for i in range(num_bars)]

        bar_w = 8
        gap = 4
        total_w = num_bars * (bar_w + gap)
        start_x = (w - total_w) // 2
        cy = h // 2

        bg = bytes((9, 9, 6))
        border = bytes((136, 19, 55))
        rows = []
        for y in range(h):
            if y < 8 or y >= h - 8:
                rows.append(border * w)
                continue
            row = bytearray(bg * w)
            row[0:24] = border * 8
            row[(w - 8) * 3 : w * 3] = border * 8
            dy = abs(y - cy)
            for idx, bh in enumerate(bar_heights):
                if dy <= bh:
                    x0 = start_x + idx * (bar_w + gap)
                    c = bytes(bar_colors[idx]) * bar_w
                    row[x0 * 3 : (x0 + bar_w) * 3] = c
            rows.append(bytes(row))

        ppm_path = thumb_path + ".ppm"
        with open(ppm_path, "wb") as f:
            f.write(f"P6\n{w} {h}\n255\n".encode("ascii"))
            f.write(b"".join(rows))

        ff = _find_tool("ffmpeg")
        if ff:
            try:
                subprocess.run(
                    [ff, "-y", "-i", ppm_path, "-vf", "scale=1280:720", "-q:v", "2", thumb_path],
                    capture_output=True,
                    check=False,
                )
            except Exception:
                pass
        if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
            try:
                os.remove(ppm_path)
            except OSError:
                pass
            return thumb_path
        if os.path.exists(ppm_path) and os.path.getsize(ppm_path) > 0:
            return ppm_path
    except Exception:
        pass
    return ""

def ensure_thumbnail(media_path: str, thumb_dir: str) -> str:
    os.makedirs(thumb_dir, exist_ok=True)
    digest = hashlib.md5(os.path.abspath(media_path).encode("utf-8")).hexdigest()[:12]
    thumb_path = os.path.join(thumb_dir, f"{digest}.jpg")
    if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
        return thumb_path

    if is_audio_only(media_path):
        if _extract_embedded_art(media_path, thumb_path):
            return thumb_path
        return _generate_styled_cover(media_path, thumb_path)
    else:
        try:
            ff = _find_tool("ffmpeg")
            if ff:
                for seek in ("00:00:05", "00:00:01", "00:00:00"):
                    subprocess.run(
                        [
                            ff, "-y", "-ss", seek, "-i", media_path,
                            "-vframes", "1",
                            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=#090906",
                            "-q:v", "2", thumb_path,
                        ],
                        capture_output=True,
                        check=False,
                    )
                    if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
                        return thumb_path
        except Exception:
            pass
        return _generate_styled_cover(media_path, thumb_path)
    return ""

def scan_library(library_dir: str, meta_file: str) -> dict:
    os.makedirs(library_dir, exist_ok=True)
    thumb_dir = os.path.join(library_dir, ".thumbs")
    data = {
        "items": [],
        "theme": "Magenta",
        "last_video": "",
        "muted": False,
        "volume": 65,
        "eq": [0, 0, 0, 0, 0],
    }

    if os.path.exists(meta_file):
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                data.update(json.load(f))
        except Exception:
            pass

    existing_map = {
        item["path"]: item
        for item in data.get("items", [])
        if os.path.exists(item.get("path", ""))
    }
    updated_items = []

    for root, dirs, files in os.walk(library_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in sorted(files):
            if fname.lower().endswith(MEDIA_EXTS):
                full_path = os.path.abspath(os.path.join(root, fname))
                thumb = ensure_thumbnail(full_path, thumb_dir)
                if full_path in existing_map:
                    entry = existing_map[full_path]
                    entry["thumb"] = thumb
                    entry["is_audio"] = is_audio_only(full_path)
                else:
                    clean_title = os.path.splitext(fname)[0].replace("_", " ").strip()
                    entry = {
                        "title": clean_title,
                        "path": full_path,
                        "thumb": thumb,
                        "is_audio": is_audio_only(full_path),
                    }
                updated_items.append(entry)

    data["items"] = updated_items
    save_metadata(meta_file, data)
    return data

def import_local_files(paths: list, library_dir: str) -> int:
    os.makedirs(library_dir, exist_ok=True)
    copied = 0
    for src in paths:
        if os.path.isdir(src):
            for root, _, files in os.walk(src):
                for f in files:
                    if f.lower().endswith(MEDIA_EXTS):
                        full_src = os.path.join(root, f)
                        dst = os.path.join(library_dir, f)
                        if not os.path.exists(dst):
                            shutil.copy2(full_src, dst)
                            copied += 1
        elif os.path.isfile(src) and src.lower().endswith(MEDIA_EXTS):
            dst = os.path.join(library_dir, os.path.basename(src))
            if os.path.abspath(src) != os.path.abspath(dst) and not os.path.exists(dst):
                shutil.copy2(src, dst)
                copied += 1
    return copied

def save_metadata(meta_file: str, data: dict):
    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

class DownloadWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, url: str, library_dir: str, audio_only_mode: bool = False):
        super().__init__()
        clean_url = url.strip()
        if "youtube.com" in clean_url and "&list=" in clean_url:
            clean_url = clean_url.split("&list=")[0]
        elif "youtu.be/" in clean_url and "?list=" in clean_url:
            clean_url = clean_url.split("?list=")[0]
        self.url = clean_url
        self.library_dir = os.path.abspath(library_dir)
        self.audio_only_mode = audio_only_mode

    def _run_yt_cmd(self, yt_bin: str, out_tmpl: str, extra_args: list):
        if self.audio_only_mode:
            fmt_args = [
                "-f", "bestaudio/best",
                "--extract-audio",
                "--audio-format", "m4a",
                "--embed-thumbnail",
            ]
        else:
            fmt_args = [
                "-S", "res:1080,vcodec:h264,acodec:m4a",
                "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
                "--merge-output-format", "mp4",
                "--embed-thumbnail",
            ]

        cmd = [
            yt_bin,
            "--ffmpeg-location", os.path.dirname(_find_tool("ffmpeg")) or ".",
            "--newline",
            "--no-playlist",
            "--no-part",
            "--force-overwrites",
            *fmt_args,
            *extra_args,
            "-o", out_tmpl,
            self.url,
        ]
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
        )
        pct_re = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")
        last_err = ""
        for line in proc.stdout:
            if "ERROR:" in line:
                last_err = line.strip()
            m = pct_re.search(line)
            if m:
                pct = int(float(m.group(1)))
                self.progress.emit(pct, f"Downloading... {pct}%")
            elif "Merging formats" in line or "ExtractAudio" in line or _find_tool("ffmpeg") in line:
                self.progress.emit(99, "Finalizing media & cover art...")
        proc.wait()
        return proc.returncode, last_err

    def run(self):
        try:
            yt_bin = _find_tool("yt-dlp")
            os.makedirs(self.library_dir, exist_ok=True)
            raw_u = self.url.strip()
            parts = [p for p in re.split(r"(?=https?://)", raw_u) if p.strip()]
            if parts:
                raw_u = parts[-1].strip()
            self.url = raw_u
            out_tmpl = os.path.join(self.library_dir, "%(title).80s [%(id)s].%(ext)s")

            browser = ""
            for name, paths in [
                ("chrome", ["~/.config/google-chrome"]),
                ("chromium", ["~/.config/chromium", "~/snap/chromium/common/chromium"]),
                ("brave", ["~/.config/BraveSoftware/Brave-Browser"]),
                ("firefox", ["~/.mozilla/firefox", "~/snap/firefox/common/.mozilla/firefox"]),
                ("edge", ["~/.config/microsoft-edge"]),
            ]:
                if any(os.path.exists(os.path.expanduser(p)) for p in paths):
                    browser = name
                    break

            js_args = []
            if shutil.which("deno"):
                js_args = ["--js-runtimes", "deno", "--remote-components", "ejs:github"]
            elif shutil.which("node"):
                js_args = ["--js-runtimes", "node", "--remote-components", "ejs:github"]

            # 1. Native yt-dlp default (auto-uses visionos/default cleanly without stale overrides)
            # 2. Explicit visionos + web_safari fallback
            # 3. JS runtime + EJS challenge solver
            # 4. Authenticated browser session fallback
            attempts = [
                [],
                ["--extractor-args", "youtube:player_client=visionos,web_safari,default"],
            ]
            if js_args:
                attempts.append(js_args)
            if browser:
                attempts.append(["--cookies-from-browser", browser])

            first_err = ""
            for extra in attempts:
                rc, err = self._run_yt_cmd(yt_bin, out_tmpl, extra)
                if rc == 0:
                    self.progress.emit(100, "Saved to library!")
                    self.finished_ok.emit("Download complete")
                    return
                if err and not first_err:
                    first_err = err

            self.failed.emit(first_err or "yt-dlp failed to download this URL.")
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateYtDlpWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def run(self):
        try:
            self.progress.emit(20, "Clearing yt-dlp player cache...")
            cache_dir = os.path.expanduser("~/.cache/yt-dlp")
            if os.path.isdir(cache_dir):
                shutil.rmtree(cache_dir, ignore_errors=True)

            local_bin_dir = os.path.expanduser("~/.local/bin")
            os.makedirs(local_bin_dir, exist_ok=True)
            local_yt = os.path.join(local_bin_dir, "yt-dlp")

            if os.path.exists(local_yt) and os.path.getsize(local_yt) > 1000000 and os.access(local_yt, os.W_OK):
                self.progress.emit(60, "Updating standalone yt-dlp binary...")
                res = subprocess.run(
                    [local_yt, "-U", "--rm-cache-dir"],
                    capture_output=True, text=True, timeout=60, check=False
                )
                if res.returncode == 0:
                    ver = subprocess.run([local_yt, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
                    self.progress.emit(100, f"yt-dlp ready ({ver})")
                    self.finished_ok.emit(f"yt-dlp updated ({ver})")
                    return

            self.progress.emit(50, "Checking for latest yt-dlp via pip...")
            pip_res = subprocess.run(
                ["python3", "-m", "pip", "install", "--user", "--upgrade", "--break-system-packages", "yt-dlp"],
                capture_output=True, text=True, timeout=45, check=False
            )
            yt_cmd = local_yt if os.path.exists(local_yt) else (shutil.which("yt-dlp") or "yt-dlp")
            if pip_res.returncode == 0:
                ver = subprocess.run([yt_cmd, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
                self.progress.emit(100, f"yt-dlp ready ({ver})")
                self.finished_ok.emit(f"yt-dlp updated ({ver})")
                return

            self.progress.emit(70, "Downloading latest yt-dlp Linux binary...")
            tmp_yt = local_yt + ".tmp"
            url = "/".join(["https://github.com", "yt-dlp", "yt-dlp", "releases", "latest", "download", "yt-dlp_linux"])
            try:
                import urllib.request
                req = urllib.request.Request(url, headers={"User-Agent": "CARRAH-Wallpaper/1.1"})
                with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_yt, "wb") as out_f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)
            except Exception:
                pass
            if not os.path.exists(tmp_yt) or os.path.getsize(tmp_yt) < 1000000:
                if os.path.exists(tmp_yt):
                    os.remove(tmp_yt)
                yt_fallback = shutil.which("yt-dlp")
                if yt_fallback:
                    ver = subprocess.run([yt_fallback, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
                    if ver:
                        self.progress.emit(100, f"yt-dlp ready ({ver})")
                        self.finished_ok.emit(f"yt-dlp ready ({ver})")
                        return
                self.failed.emit("Could not update yt-dlp (check network).")
                return

            os.chmod(tmp_yt, 0o755)
            os.replace(tmp_yt, local_yt)
            ver = subprocess.run([local_yt, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
            self.progress.emit(100, f"yt-dlp ready ({ver})")
            self.finished_ok.emit(f"yt-dlp updated ({ver})")
        except Exception as exc:
            self.failed.emit(str(exc))
