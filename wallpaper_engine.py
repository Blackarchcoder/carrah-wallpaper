import glob
import json
import os
import shutil
import socket
import subprocess
import time
from downloader import is_audio_only

class WallpaperEngine:
    IPC_SOCK = "/tmp/carrah_mpv.sock"
    EQ_FREQS = [60, 230, 910, 4000, 14000]

    def __init__(self):
        self.mpv_process = None
        self.is_video_mode = False
        self.current_item = None
        self.paused = False
        self.is_video_mode = False
        self.eq_gains = [0, 0, 0, 0, 0]

    def _set_static_wallpaper(self, image_path: str):
        if not image_path or not os.path.exists(image_path):
            return
        # Write a unique timestamped copy in /tmp so GNOME NEVER serves a cached/stuck image
        for old_tmp in glob.glob("/tmp/carrah_wp_*.jpg"):
            try:
                os.remove(old_tmp)
            except OSError:
                pass
        unique_wp = f"/tmp/carrah_wp_{int(time.time() * 1000)}.jpg"
        try:
            shutil.copy2(image_path, unique_wp)
        except Exception:
            unique_wp = os.path.abspath(image_path)

        uri = f"file://{unique_wp}"
        for key in ("picture-uri", "picture-uri-dark"):
            subprocess.run(
                ["gsettings", "set", "org.gnome.desktop.background", key, uri],
                capture_output=True,
                check=False,
            )
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.background", "picture-options", "zoom"],
            capture_output=True,
            check=False,
        )

    def _build_af_string(self, gains: list) -> str:
        if not any(float(g) != 0.0 for g in gains):
            return ""
        parts = []
        for freq, gain in zip(self.EQ_FREQS, gains):
            parts.append(f"equalizer=f={freq}:width_type=q:width=1.2:g={float(gain):.1f}")
        return "lavfi=[" + ",".join(parts) + "]"

    def _send_ipc(self, command: list):
        if not os.path.exists(self.IPC_SOCK):
            return
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(self.IPC_SOCK)
                payload = json.dumps({"command": command}) + "\n"
                s.sendall(payload.encode("utf-8"))
        except Exception:
            pass

    def _is_video_mpv_alive(self) -> bool:
        if not (self.mpv_process and self.mpv_process.poll() is None and os.path.exists(self.IPC_SOCK)):
            return False
        return not is_audio_only(self.current_item["path"]) if self.current_item else False

    def _pin_video_below_windows(self):
        for _ in range(25):
            time.sleep(0.05)
            if shutil.which("wmctrl"):
                res = subprocess.run(
                    ["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", "add,below,sticky,skip_taskbar,skip_pager"],
                    capture_output=True,
                    check=False,
                )
                if res.returncode == 0:
                    if shutil.which("xprop"):
                        subprocess.run(
                            [
                                "xprop", "-name", "CARRAH_LIVE_BG",
                                "-f", "_NET_WM_WINDOW_TYPE", "32a",
                                "-set", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DESKTOP",
                            ],
                            capture_output=True,
                            check=False,
                        )
                    if shutil.which("xdotool"):
                        wids = subprocess.run(
                            ["xdotool", "search", "--name", "CARRAH_LIVE_BG"],
                            capture_output=True, text=True, check=False
                        ).stdout.strip().splitlines()
                        for wid in wids:
                            subprocess.run(["xdotool", "windowlower", wid], capture_output=True, check=False)
                    break

    def play_item(self, item: dict, muted: bool = False, volume: int = 65, eq_gains=None):
        media_path = os.path.abspath(item["path"])
        if not os.path.exists(media_path):
            raise FileNotFoundError(f"Media not found: {media_path}")

        self.current_item = item
        self.paused = False
        self.is_video_mode = False
        if eq_gains is not None:
            self.eq_gains = list(eq_gains)

        thumb_path = item.get("thumb", "")
        if thumb_path:
            self._set_static_wallpaper(thumb_path)

        audio_only = is_audio_only(media_path)
        af_arg = self._build_af_string(self.eq_gains)
        vol = 0 if muted else max(0, min(100, int(volume)))

        # Reuse existing video mpv window via IPC so switching videos NEVER pops up a new window
        if not audio_only and getattr(self, "is_video_mode", False) and self.mpv_process and self.mpv_process.poll() is None and os.path.exists(self.IPC_SOCK):
            self._send_ipc(["loadfile", media_path, "replace"])
            self._send_ipc(["set_property", "pause", False])
            self._send_ipc(["set_property", "mute", bool(muted)])
            self._send_ipc(["set_property", "volume", vol])
            self._send_ipc(["set_property", "af", af_arg])
            self.is_video_mode = True
            self._pin_video_below_windows()
            return

        self.stop()

        if os.path.exists(self.IPC_SOCK):
            try:
                os.remove(self.IPC_SOCK)
            except OSError:
                pass

        if not shutil.which("mpv"):
            raise RuntimeError("mpv is not installed. Run: sudo apt install mpv")

        mpv_cmd = [
            "mpv",
            "--hwdec=auto",
            "--loop-file=inf",
            "--no-terminal",
            f"--input-ipc-server={self.IPC_SOCK}",
            f"--volume={vol}",
        ]
        if af_arg:
            mpv_cmd.append(f"--af={af_arg}")

        if audio_only:
            mpv_cmd.extend(["--no-video", media_path])
            self.mpv_process = subprocess.Popen(mpv_cmd)
        else:
            # Force XWayland (WAYLAND_DISPLAY="") and start minimized so it pins behind windows silently
            x11_env = os.environ.copy()
            x11_env.pop("WAYLAND_DISPLAY", None)
            mpv_cmd.extend([
                "--vo=gpu",
                "--gpu-context=x11egl",
                "--x11-name=carrah-bg-layer",
                "--title=CARRAH_LIVE_BG",
                "--no-border",
                "--force-window=yes",
                "--geometry=100%x100%+0+0",
                "--autofit=100%x100%",
                "--ontop=no",
                "--no-input-default-bindings",
                "--keepaspect-window=no",
                media_path,
            ])
            self.mpv_process = subprocess.Popen(mpv_cmd, env=x11_env)
            self.is_video_mode = True
            self._pin_video_below_windows()

    def toggle_pause(self) -> bool:
        if not self.current_item:
            return False
        self.paused = not self.paused
        self._send_ipc(["set_property", "pause", self.paused])

        if self.paused:
            if not is_audio_only(self.current_item["path"]):
                subprocess.run(["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", "add,hidden"], capture_output=True, check=False)
            thumb = self.current_item.get("thumb", "")
            if thumb:
                self._set_static_wallpaper(thumb)
        else:
            if not is_audio_only(self.current_item["path"]):
                subprocess.run(["wmctrl", "-r", "CARRAH_LIVE_BG", "-b", "remove,hidden"], capture_output=True, check=False)
                self.is_video_mode = True
            self._pin_video_below_windows()
        return self.paused

    def set_mute(self, muted: bool):
        self._send_ipc(["set_property", "mute", bool(muted)])

    def set_volume(self, volume: int):
        vol = max(0, min(100, int(volume)))
        self._send_ipc(["set_property", "volume", vol])

    def set_equalizer(self, gains: list):
        self.eq_gains = list(gains)
        af_str = self._build_af_string(self.eq_gains)
        self._send_ipc(["set_property", "af", af_str])

    def stop(self):
        subprocess.run(["pkill", "-15", "-f", "carrah_mpv.sock"], capture_output=True, check=False)
        if self.mpv_process and self.mpv_process.poll() is None:
            self.mpv_process.terminate()
            try:
                self.mpv_process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.mpv_process.kill()
        self.mpv_process = None
        self.is_video_mode = False
