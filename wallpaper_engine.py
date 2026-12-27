import glob, json, os, shutil, socket, subprocess, sys, time
from downloader import is_audio_only

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

def _find_bin(name: str) -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    exe = f"{name}.exe" if IS_WIN else name
    for p in (os.path.join(base_dir, "bin", exe), os.path.expanduser(f"~/.local/bin/{exe}"), f"/opt/homebrew/bin/{exe}", f"/usr/local/bin/{exe}"):
        if os.path.exists(p):
            return p
    return shutil.which(exe) or shutil.which(name) or ""

def _win_subproc_kwargs():
    if not IS_WIN:
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    return {"startupinfo": si, "creationflags": 0x08000000}

class WallpaperEngine:
    EQ_FREQS = [60, 230, 910, 4000, 14000]

    def __init__(self):
        self.mpv_process = None
        self.ipc_sock = ""
        self.is_video_mode = False
        self._has_external_audio = False
        self.current_item = None
        self.paused = False
        self.eq_gains = [0, 0, 0, 0, 0]

    def _get_windows_workerw(self):
        if not IS_WIN:
            return None
        try:
            import ctypes
            from ctypes import wintypes
            u32 = ctypes.windll.user32
            progman = u32.FindWindowW("Progman", None)
            if not progman:
                return None
            res = ctypes.c_ulong()
            u32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0x0, 1000, ctypes.byref(res))
            u32.SendMessageTimeoutW(progman, 0x052C, 0x0, 0x0, 0x0, 1000, ctypes.byref(res))
            time.sleep(0.05)
            holder = []
            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def cb(hwnd, _lp):
                if u32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                    w = u32.FindWindowExW(None, hwnd, "WorkerW", None) or u32.FindWindowExW(progman, None, "WorkerW", None)
                    if w:
                        holder.append(w)
                return True
            u32.EnumWindows(cb, 0)
            return holder[0] if holder else (u32.FindWindowExW(progman, None, "WorkerW", None) or progman)
        except Exception:
            return None

    def _set_static_wallpaper(self, image_path: str):
        if not image_path or not os.path.exists(image_path):
            return
        if IS_WIN:
            try:
                import ctypes
                ctypes.windll.user32.SystemParametersInfoW(20, 0, os.path.abspath(image_path), 3)
            except Exception:
                pass
            return
        if IS_MAC:
            img = os.path.abspath(image_path).replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'tell application "System Events" to tell every desktop to set picture to "{img}"'], capture_output=True)
            return
        wp_dir = os.environ.get("SNAP_USER_COMMON") or "/tmp"
        for f in glob.glob(os.path.join(wp_dir, "carrah_wp_*.jpg")):
            try: os.remove(f)
            except OSError: pass
        wp = os.path.join(wp_dir, f"carrah_wp_{int(time.time() * 1000)}.jpg")
        try: shutil.copy2(image_path, wp)
        except Exception: wp = os.path.abspath(image_path)
        if os.environ.get("SNAP") or os.environ.get("WAYLAND_DISPLAY"):
            try:
                from PyQt6.QtDBus import QDBusConnection, QDBusMessage, QDBusUnixFileDescriptor
                fd_num = os.open(wp, os.O_RDONLY)
                try:
                    qfd = QDBusUnixFileDescriptor(fd_num)
                finally:
                    os.close(fd_num)
                if qfd.isValid():
                    msg = QDBusMessage.createMethodCall(
                        "org.freedesktop.portal.Desktop",
                        "/org/freedesktop/portal/desktop",
                        "org.freedesktop.portal.Wallpaper",
                        "SetWallpaperFile",
                    )
                    msg.setArguments(["", qfd, {"set-on": "both", "show-preview": False}])
                    QDBusConnection.sessionBus().call(msg)
            except Exception:
                pass
        if shutil.which("gsettings"):
            try:
                for k in ("picture-uri", "picture-uri-dark"):
                    subprocess.run(["gsettings", "set", "org.gnome.desktop.background", k, f"file://{wp}"], capture_output=True)
                subprocess.run(["gsettings", "set", "org.gnome.desktop.background", "picture-options", "zoom"], capture_output=True)
            except Exception:
                pass

    def _build_af_string(self, gains: list) -> str:
        if not any(float(g) != 0.0 for g in gains):
            return ""
        return "lavfi=[" + ",".join(f"equalizer=f={f}:width_type=q:width=1.2:g={float(g):.1f}" for f, g in zip(self.EQ_FREQS, gains)) + "]"

    def _send_ipc(self, command: list):
        if not self.ipc_sock:
            return
        payload = (json.dumps({"command": command}) + "\n").encode("utf-8")
        if IS_WIN:
            for _ in range(4):
                try:
                    with open(self.ipc_sock, "r+b", buffering=0) as p:
                        p.write(payload)
                    return
                except Exception:
                    time.sleep(0.03)
            return
        if os.path.exists(self.ipc_sock):
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.settimeout(0.5); s.connect(self.ipc_sock); s.sendall(payload)
            except Exception:
                pass

    def _pin_video_below_windows(self):
        if IS_WIN or IS_MAC:
            return
        state_flags = "add,sticky,skip_taskbar,skip_pager" if os.environ.get("WAYLAND_DISPLAY") else "add,below,sticky,skip_taskbar,skip_pager"
        for _ in range(25):
            time.sleep(0.05)
            if shutil.which("wmctrl") and subprocess.run(["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", state_flags], capture_output=True).returncode == 0:
                if shutil.which("xprop") and not os.environ.get("WAYLAND_DISPLAY"):
                    subprocess.run(["xprop", "-name", "CARRAH_LIVE_BG", "-f", "_NET_WM_WINDOW_TYPE", "32a", "-set", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DESKTOP"], capture_output=True)
                if shutil.which("xdotool"):
                    for wid in subprocess.run(["xdotool", "search", "--name", "CARRAH_LIVE_BG"], capture_output=True, text=True).stdout.strip().splitlines():
                        subprocess.run(["xdotool", "windowlower", wid], capture_output=True)
                break

    def play_item(self, item: dict, muted: bool = False, volume: int = 65, eq_gains=None):
        media_path = os.path.abspath(item["path"])
        if not os.path.exists(media_path):
            raise FileNotFoundError(f"Media not found: {media_path}")
        self.current_item = item; self.paused = False
        if eq_gains is not None:
            self.eq_gains = list(eq_gains)
        if item.get("thumb"):
            self._set_static_wallpaper(item["thumb"])
        audio_only = is_audio_only(media_path)
        af_arg = self._build_af_string(self.eq_gains)
        vol = 0 if muted else max(0, min(100, int(volume)))
        if not audio_only and self.is_video_mode and not getattr(self, "_has_external_audio", False) and self.mpv_process and self.mpv_process.poll() is None and self.ipc_sock:
            for cmd in (["loadfile", media_path, "replace"], ["set_property", "pause", False], ["set_property", "mute", bool(muted)], ["set_property", "volume", vol], ["set_property", "af", af_arg]):
                self._send_ipc(cmd)
            self._pin_video_below_windows()
            return
        self.stop()
        ts = int(time.time() * 1000)
        self.ipc_sock = rf"\\.\pipe\carrah_mpv_{ts}" if IS_WIN else f"/tmp/carrah_mpv_{ts}.sock"
        mpv_bin = _find_bin("mpv")
        if not mpv_bin:
            if IS_MAC and shutil.which("afplay"):
                self.ipc_sock = ""
                vol_f = "0" if muted else str(round(vol / 100.0, 2))
                self.mpv_process = subprocess.Popen(
                    ["sh", "-c", 'while true; do afplay -v "$1" "$2" || break; done', "_", vol_f, media_path]
                )
                self.is_video_mode = False
                return
            raise RuntimeError("mpv is not installed or missing from bin/.")
        cmd = [mpv_bin, "--hwdec=no", "--hr-seek=yes", "--ao=pulse", "--loop-file=inf", "--no-terminal", f"--input-ipc-server={self.ipc_sock}", f"--volume={vol}"]
        if muted: cmd.append("--mute=yes")
        if af_arg: cmd.append(f"--af={af_arg}")
        kw = _win_subproc_kwargs()
        if audio_only:
            self.mpv_process = subprocess.Popen(cmd + ["--no-video", "--force-window=no", media_path], **kw)
            self.is_video_mode = False
        elif IS_WIN:
            w = self._get_windows_workerw()
            extra = ["--vo=gpu", "--no-border", "--force-window=yes", "--ontop=no", "--no-input-default-bindings", "--keepaspect-window=no"]
            extra.append(f"--wid={int(w)}" if w else "--geometry=100%x100%+0+0")
            self.mpv_process = subprocess.Popen(cmd + extra + [media_path], **kw)
            self.is_video_mode = True
        elif IS_MAC:
            self.mpv_process = subprocess.Popen(cmd + ["--vo=gpu", "--window-level=desktop", "--no-border", "--force-window=yes", "--geometry=100%x100%+0+0", "--autofit=100%x100%", "--ontop=no", "--no-input-default-bindings", "--keepaspect-window=no", media_path])
            self.is_video_mode = True
        else:
            env = os.environ.copy(); env.pop("WAYLAND_DISPLAY", None)
            vo_flags = ["--vo=gpu,x11", "--gpu-context=x11egl", "--hwdec=no", "--hr-seek=yes", "--ao=pulse", "--ao=pulse", "--osc=no", "--osd-level=0", "--no-config", "--no-window-dragging"] if os.environ.get("SNAP") else ["--vo=gpu,x11", "--gpu-context=x11egl", "--no-osc", "--script-opts=osc-visibility=never", "--osd-level=0"]
            self.mpv_process = subprocess.Popen(cmd + vo_flags + ["--x11-name=carrah-bg-layer", "--title=CARRAH_LIVE_BG", "--no-border", "--force-window=yes", "--geometry=100%x100%+0+0", "--autofit=100%x100%", "--ontop=no", "--no-input-default-bindings", "--keepaspect-window=no", media_path], env=env)
            self.is_video_mode = True
            self._pin_video_below_windows()

    def toggle_pause(self) -> bool:
        if not self.current_item: return False
        self.paused = not self.paused
        self._send_ipc(["set_property", "pause", self.paused])
        if self.paused:
            if not IS_WIN and not IS_MAC and not is_audio_only(self.current_item["path"]):
                subprocess.run(["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", "add,hidden"], capture_output=True)
            if self.current_item.get("thumb"): self._set_static_wallpaper(self.current_item["thumb"])
        else:
            if not IS_WIN and not IS_MAC and not is_audio_only(self.current_item["path"]):
                subprocess.run(["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", "remove,hidden"], capture_output=True)
                self.is_video_mode = True
            self._pin_video_below_windows()
        return self.paused

    def set_mute(self, muted: bool): self._send_ipc(["set_property", "mute", bool(muted)])
    def set_volume(self, volume: int): self._send_ipc(["set_property", "volume", max(0, min(100, int(volume)))])
    def set_equalizer(self, gains: list):
        self.eq_gains = list(gains)
        self._send_ipc(["set_property", "af", self._build_af_string(self.eq_gains)])

    def stop(self):
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/IM", "mpv.exe"], capture_output=True, **_win_subproc_kwargs())
        else:
            try:
                subprocess.run(["pkill", "-15", "-f", "carrah_mpv_"], capture_output=True)
            except Exception:
                pass
            for s in glob.glob("/tmp/carrah_mpv_*.sock"):
                try: os.remove(s)
                except OSError: pass
        if self.mpv_process and self.mpv_process.poll() is None:
            try:
                self.mpv_process.terminate()
                self.mpv_process.wait(timeout=2)
            except Exception:
                try: self.mpv_process.kill()
                except Exception: pass
        self.mpv_process = None; self.is_video_mode = False; self._has_external_audio = False; self._has_external_audio = False
