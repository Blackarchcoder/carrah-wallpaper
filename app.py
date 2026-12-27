import re
import hashlib
import json
import os
import secrets
import sys
try:
    from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal, QPoint, QRectF, QTimer, QSocketNotifier
    from PyQt6.QtGui import QPixmap, QIcon, QAction, QImage, QPainter, QColor, QPen, QFont, QPainterPath
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLineEdit, QPushButton, QLabel, QScrollArea, QGridLayout,
        QFrame, QProgressBar, QComboBox, QSlider, QMessageBox, QFileDialog, QSystemTrayIcon, QMenu, QSizePolicy, QInputDialog,
    )
except Exception:
    from PyQt5.QtCore import Qt, QSize, QThread, pyqtSignal, QPoint, QRectF, QTimer, QSocketNotifier
    from PyQt5.QtGui import QPixmap, QIcon, QImage, QPainter, QColor, QPen, QFont, QPainterPath
    from PyQt5.QtWidgets import (
        QAction, QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLineEdit, QPushButton, QLabel, QScrollArea, QGridLayout,
        QFrame, QProgressBar, QComboBox, QSlider, QMessageBox, QFileDialog, QSystemTrayIcon, QMenu, QSizePolicy, QInputDialog,
    )
    if not hasattr(QApplication, "exec"):
        QApplication.exec = QApplication.exec_
    if not hasattr(QInputDialog, "exec"):
        QInputDialog.exec = QInputDialog.exec_
    if not hasattr(QMenu, "exec"):
        QMenu.exec = QMenu.exec_
    if not hasattr(QMessageBox, "exec"):
        QMessageBox.exec = QMessageBox.exec_
def _maybe_exec_user_code():
    if os.environ.get("CARRAH_NO_BOOTSTRAP") == "1":
        return
    here = os.path.dirname(os.path.abspath(__file__))
    ucode = os.path.expanduser("~/.local/share/carrah-wallpaper/code")
    uapp = os.path.join(ucode, "app.py")
    if os.path.abspath(here) == os.path.abspath(ucode) or not os.path.isfile(uapp):
        return
    try:
        def _vt(p):
            with open(p, "r", encoding="utf-8") as fp:
                m = re.search(r'APP_VERSION\s*=\s*"([0-9.]+)"', fp.read())
            return tuple(int(x) for x in m.group(1).split(".")) if m else (0, 0, 0)
        if _vt(uapp) > _vt(os.path.abspath(__file__)):
            env = os.environ.copy()
            env["CARRAH_NO_BOOTSTRAP"] = "1"
            os.execve(sys.executable, [sys.executable, uapp] + sys.argv[1:], env)
    except Exception:
        pass

_maybe_exec_user_code()

from downloader import UpdateYtDlpWorker, scan_library, save_metadata, import_local_files, DownloadWorker
from wallpaper_engine import WallpaperEngine

import shutil
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
USER_DATA_DIR = os.path.join(os.environ["SNAP_USER_COMMON"], "live-wallpaper") if os.environ.get("SNAP_USER_COMMON") else (BASE_DIR if os.access(BASE_DIR, os.W_OK) else os.path.expanduser("~/live-wallpaper"))
LIBRARY_DIR = os.path.join(USER_DATA_DIR, "library")
META_FILE = os.path.join(USER_DATA_DIR, "library.json")
PROFILES_DIR = os.path.join(USER_DATA_DIR, "profiles")
PROFILES_META = os.path.join(USER_DATA_DIR, "profiles.json")

def _ask_text_ontop(parent, title: str, label: str, password: bool = False):
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setMinimumWidth(360)
    dlg.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
    if password:
        dlg.setTextEchoMode(QLineEdit.EchoMode.Password)
    ok = dlg.exec() == QInputDialog.DialogCode.Accepted
    return dlg.textValue(), ok

def _warn_ontop(parent, title: str, text: str):
    box = QMessageBox(QMessageBox.Icon.Warning, title, text, QMessageBox.StandardButton.Ok, parent)
    box.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
    box.exec()

def _confirm_ontop(parent, title: str, text: str) -> bool:
    box = QMessageBox(QMessageBox.Icon.Question, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, parent)
    box.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
    return box.exec() == QMessageBox.StandardButton.Yes





def _hash_pin(pin: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{pin}".encode("utf-8")).hexdigest()

def _load_profiles_cfg() -> dict:
    cfg = {"active": "Default", "profiles": {"Default": {"pin_hash": "", "salt": "", "safe_mode": False}}}
    if os.path.exists(PROFILES_META):
        try:
            with open(PROFILES_META, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and "profiles" in loaded:
                cfg.update(loaded)
        except Exception:
            pass
    if "Default" not in cfg["profiles"]:
        cfg["profiles"]["Default"] = {"pin_hash": "", "salt": "", "safe_mode": False}
    cfg["profiles"]["Default"]["safe_mode"] = False
    if cfg.get("active") not in cfg["profiles"]:
        cfg["active"] = "Default"
    return cfg

def _save_profiles_cfg(cfg: dict):
    os.makedirs(USER_DATA_DIR, exist_ok=True)
    with open(PROFILES_META, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def _get_profile_paths(profile_name: str):
    if not profile_name or profile_name == "Default":
        return LIBRARY_DIR, META_FILE
    safe_dir = re.sub(r"[^A-Za-z0-9 _-]", "_", profile_name).strip() or "Profile"
    p_dir = os.path.join(PROFILES_DIR, safe_dir)
    os.makedirs(p_dir, exist_ok=True)
    return p_dir, os.path.join(p_dir, "library.json")


def _seed_starter_media():
    candidates = [
        os.path.join(BASE_DIR, "starter_media"),
        os.path.join(os.path.dirname(BASE_DIR), "starter_media"),
    ]
    if os.path.isdir(BASE_DIR):
        for sub in os.listdir(BASE_DIR):
            candidates.append(os.path.join(BASE_DIR, sub, "starter_media"))
    starter_dir = next((c for c in candidates if os.path.isdir(c)), "")
    if not starter_dir:
        return
    os.makedirs(LIBRARY_DIR, exist_ok=True)
    has_media = any(
        not fname.startswith(".")
        for _, dirs, files in os.walk(LIBRARY_DIR)
        for fname in files
        if not (dirs[:] == [d for d in dirs if not d.startswith(".")] and False)
    )
    if not has_media:
        for fname in sorted(os.listdir(starter_dir)):
            src_f = os.path.join(starter_dir, fname)
            dst_f = os.path.join(LIBRARY_DIR, fname)
            if os.path.isfile(src_f) and not os.path.exists(dst_f):
                shutil.copy2(src_f, dst_f)

_seed_starter_media()

ACCENTS = {
    "Magenta": "#c026d3",
    "Red": "#ef4444",
    "Green": "#22c55e",
    "Orange": "#f97316",
    "Blue": "#3b82f6",
}

APP_VERSION = "1.1.7"

EQ_PRESETS = {
    "Flat": [0, 0, 0, 0, 0],
    "Dark Club / Bass": [6, 4, -1, 2, 4],
    "Deep Sub": [8, 3, 0, 0, 1],
    "Vocal / Clear": [-2, 0, 4, 4, 2],
    "Treble Boost": [0, 0, 1, 4, 6],
}

def generate_carrah_icon(accent_hex: str, tri_hex: str) -> str:
    png_path = os.path.join(BASE_DIR, "carrah_icon.png")
    hicolor_dir = os.path.expanduser("~/.local/share/icons/hicolor/256x256/apps")
    os.makedirs(hicolor_dir, exist_ok=True)
    hicolor_png = os.path.join(hicolor_dir, "carrah-wallpaper.png")

    img = QImage(256, 256, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Pitch-black rounded square + crimson border
    p.setBrush(QColor("#090906"))
    p.setPen(QPen(QColor("#881337"), 14))
    p.drawRoundedRect(10, 10, 236, 236, 44, 44)

    # Giant bold "C" arc wrapping the left/top/bottom
    pen_c = QPen(QColor(accent_hex), 28, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen_c)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(36, 38, 176, 180), 42 * 16, 276 * 16)

    # "ARRAH" tucked right inside the open mouth of the C
    letters = [
        ("A", "#ef4444"),
        ("R", tri_hex),
        ("R", accent_hex),
        ("A", "#ef4444"),
        ("H", tri_hex),
    ]
    font = QFont("Ubuntu", 24, QFont.Weight.Black)
    p.setFont(font)
    start_x = 96
    step_x = 27
    for idx, (ch, col) in enumerate(letters):
        p.setPen(QColor(col))
        p.drawText(QRectF(start_x + idx * step_x, 102, 32, 52), Qt.AlignmentFlag.AlignCenter, ch)

    p.end()
    img.save(png_path, "PNG")
    img.save(hicolor_png, "PNG")
    try:
        os.utime(os.path.expanduser("~/.local/share/applications/carrah-wallpaper.desktop"), None)
    except Exception:
        pass
    return png_path


class UpdateCarrahWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str, bool)
    failed = pyqtSignal(str)

    def run(self):
        import py_compile, tempfile, urllib.request
        base_raw = "https://raw.githubusercontent.com/Blackarchcoder/carrah-wallpaper/main"
        files = ["app.py", "downloader.py", "wallpaper_engine.py"]
        try:
            with tempfile.TemporaryDirectory(prefix="carrah_upd_") as stage:
                for idx, fn in enumerate(files):
                    self.progress.emit(15 + idx * 25, f"Downloading {fn}...")
                    req = urllib.request.Request(f"{base_raw}/{fn}", headers={"User-Agent": "CARRAH-Updater"})
                    with urllib.request.urlopen(req, timeout=20) as r:
                        data = r.read()
                    if len(data) < 200:
                        raise RuntimeError(f"{fn} download invalid")
                    dst = os.path.join(stage, fn)
                    with open(dst, "wb") as out:
                        out.write(data)
                    py_compile.compile(dst, doraise=True)
                with open(os.path.join(stage, "app.py"), "r", encoding="utf-8") as f:
                    m = re.search(r'APP_VERSION\s*=\s*"([0-9.]+)"', f.read())
                rver = m.group(1) if m else "0.0.0"
                vt = lambda v: tuple(int(x) for x in v.split("."))
                if rver != "0.0.0" and vt(rver) <= vt(APP_VERSION):
                    self.finished_ok.emit(f"CARRAH v{APP_VERSION} is already up to date.", False)
                    return
                opt = "/opt/carrah-wallpaper"
                tdir = os.path.expanduser("~/.local/share/carrah-wallpaper/code") if (os.path.isdir(opt) and not os.access(opt, os.W_OK)) else BASE_DIR
                os.makedirs(tdir, exist_ok=True)
                for fn in files:
                    shutil.copy2(os.path.join(stage, fn), os.path.join(tdir, fn))
                self.finished_ok.emit(f"Updated CARRAH to v{rver}!", True)
        except Exception as exc:
            self.failed.emit(str(exc))

class ScanWorker(QThread):
    done = pyqtSignal(dict)
    def __init__(self, library_dir: str, meta_file: str):
        super().__init__()
        self.library_dir = library_dir
        self.meta_file = meta_file

    def run(self):
        try:
            res = scan_library(self.library_dir, self.meta_file)
        except Exception:
            res = {"items": [], "theme": "Magenta", "last_video": "", "muted": False, "volume": 65, "eq": [0, 0, 0, 0, 0]}
        self.done.emit(res)

class WallpaperCard(QFrame):
    def __init__(self, item: dict, on_select, is_active: bool = False):
        super().__init__()
        self.item = item
        self.on_select = on_select
        self.setObjectName("ActiveCard" if is_active else "Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(230, 205)
        self.setMaximumHeight(225)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.thumb_label = QLabel()
        self.thumb_label.setMinimumSize(210, 132)
        self.thumb_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_label.setStyleSheet("background-color: #050507; border: 3px solid #881337;")

        thumb_path = item.get("thumb", "")
        if thumb_path and os.path.exists(thumb_path):
            pix = QPixmap(thumb_path).scaled(
                QSize(232, 130),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.thumb_label.setPixmap(pix)
        else:
            badge = "AUDIO TRACK" if item.get("is_audio") else "NO PREVIEW"
            self.thumb_label.setText(badge)

        self.title_label = QLabel(item.get("title", "Untitled"))
        self.title_label.setWordWrap(True)
        self.title_label.setMaximumHeight(44)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(self.thumb_label)
        layout.addWidget(self.title_label)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_select(self.item)
        elif event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            rm_act = menu.addAction("Remove from Library")
            if menu.exec(event.globalPosition().toPoint()) == rm_act:
                win = self.window()
                if hasattr(win, "remove_library_item"):
                    win.remove_library_item(self.item)

class CarrahWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"CARRAH v{APP_VERSION} — Live Music & Wallpaper for Linux OS")
        if sys.platform != "darwin":
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowSystemMenuHint)
        self._drag_pos = None
        icon_path = os.path.join(BASE_DIR, "carrah_icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        if sys.platform != "darwin":
            self._setup_tray(icon_path)
        self.setMinimumSize(540, 420)
        self.resize(880, 620)

        self.engine = WallpaperEngine()
        self.profiles_cfg = _load_profiles_cfg()
        self.active_profile = self.profiles_cfg.get('active', 'Default')
        if self.profiles_cfg['profiles'].get(self.active_profile, {}).get('pin_hash'):
            unlocked = [k for k, v in self.profiles_cfg['profiles'].items() if not v.get('pin_hash')]
            self.active_profile = unlocked[0] if unlocked else 'Default'
            self.profiles_cfg['active'] = self.active_profile
            _save_profiles_cfg(self.profiles_cfg)
        self.cur_lib_dir, self.cur_meta_file = _get_profile_paths(self.active_profile)
        self.data = {
            "items": [],
            "theme": "Magenta",
            "last_video": "",
            "muted": False,
            "volume": 65,
            "eq": [0, 0, 0, 0, 0],
        }
        if os.path.exists(self.cur_meta_file):
            try:
                with open(self.cur_meta_file, "r", encoding="utf-8") as f:
                    self.data.update(json.load(f))
            except Exception:
                pass

        self.worker = None
        self.scan_worker = None
        self._bg_workers = []
        self.active_path = ""
        self.eq_sliders = []

        self._build_ui()
        self.apply_theme(self.data.get("theme", "Magenta"))
        self.populate_grid()
        self.refresh_library()

    def _setup_tray(self, icon_path: str):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self)
        if os.path.exists(icon_path):
            self.tray.setIcon(QIcon(icon_path))
        self.tray.setToolTip("CARRAH — Live Music & Wallpaper")

        menu = QMenu()
        show_act = QAction("Open CARRAH", self)
        show_act.triggered.connect(self._restore_window)
        start_act = QAction("▶ Start / Resume", self)
        start_act.triggered.connect(self.start_playback)
        pause_act = QAction("⏸ Pause", self)
        pause_act.triggered.connect(self.pause_playback)
        stop_act = QAction("⏹ Stop", self)
        stop_act.triggered.connect(self.stop_playback)
        quit_act = QAction("Quit CARRAH", self)
        quit_act.triggered.connect(self.close)

        menu.addAction(show_act)
        menu.addSeparator()
        menu.addAction(start_act)
        menu.addAction(pause_act)
        menu.addAction(stop_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._restore_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _restore_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Row 1: Top Titlebar (Full CARRAH Brand + Subtitle + Window Controls)
        header_row = QHBoxLayout()
        title_box = QHBoxLayout()
        title_box.setSpacing(12)
        self.carrah_logo_lbl = QLabel()
        self.carrah_logo_lbl.setObjectName("CarrahBrand")
        self.carrah_logo_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.carrah_logo_lbl.setMinimumWidth(145)
        self.header_label = QLabel("LIVE MUSIC & WALLPAPER FOR LINUX OS")
        self.header_label.setObjectName("HeaderBanner")
        self.header_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.version_lbl = QLabel(f"v{APP_VERSION}")
        self.version_lbl.setStyleSheet("color: #f472b6; font-size: 11px; font-weight: bold; padding: 2px 6px; border: 1px solid #881337; border-radius: 4px;")
        title_box.addWidget(self.carrah_logo_lbl)
        title_box.addWidget(self.version_lbl, 0, alignment=Qt.AlignmentFlag.AlignVCenter)
        title_box.addWidget(self.header_label, 1, alignment=Qt.AlignmentFlag.AlignVCenter)

        win_ctrl_box = QHBoxLayout()
        win_ctrl_box.setSpacing(4)
        self.min_btn = QPushButton("—")
        self.min_btn.setFixedSize(34, 32)
        self.min_btn.setToolTip("Minimize to Dock")
        self.min_btn.clicked.connect(self.showMinimized)

        self.max_btn = QPushButton("□")
        self.max_btn.setFixedSize(34, 32)
        self.max_btn.setToolTip("Maximize / Restore")
        self.max_btn.clicked.connect(self._toggle_maximize)

        self.close_win_btn = QPushButton("✕")
        self.close_win_btn.setFixedSize(34, 32)
        self.close_win_btn.setToolTip("Close CARRAH")
        self.close_win_btn.setStyleSheet("color: #ef4444; border: 3px solid #881337; font-weight: bold;")
        self.close_win_btn.clicked.connect(self.close)

        win_ctrl_box.addWidget(self.min_btn)
        win_ctrl_box.addWidget(self.max_btn)
        win_ctrl_box.addWidget(self.close_win_btn)
        header_row.addLayout(title_box, 1)
        header_row.addLayout(win_ctrl_box)
        root.addLayout(header_row)

        # Row 2: Theme Swatch Buttons + Library Actions
        tools_row = QHBoxLayout()
        tools_row.setSpacing(6)
        theme_lbl = QLabel("Theme:")
        self.theme_btns = QHBoxLayout()
        self.theme_btns.setSpacing(5)
        for cname, hexval in ACCENTS.items():
            b = QPushButton(cname)
            b.setStyleSheet(
                f"color: {hexval}; background-color: #121216; border: 2px solid #881337; "
                f"border-radius: 5px; padding: 4px 8px; font-weight: bold;"
            )
            b.clicked.connect(lambda _checked, c=cname: self.on_theme_changed(c))
            self.theme_btns.addWidget(b)

        self.import_btn = QPushButton("+ Files")
        self.import_btn.setToolTip("Import Local Audio/Video Files")
        self.import_btn.clicked.connect(self.import_files_dialog)

        self.import_folder_btn = QPushButton("+ Folder")
        self.import_folder_btn.setToolTip("Import Folder into Library")
        self.import_folder_btn.clicked.connect(self.import_folder_dialog)

        self.scan_btn = QPushButton("Scan")
        self.scan_btn.setToolTip("Scan Library & Refresh Thumbnails")
        self.scan_btn.clicked.connect(self.refresh_library)

        self.update_yt_btn = QPushButton("Update yt-dlp")
        self.update_yt_btn.setToolTip("Clear YouTube cache & update yt-dlp engine to latest release")
        self.update_yt_btn.clicked.connect(self.start_yt_update)
        self.update_carrah_btn = QPushButton("Update CARRAH")
        self.update_carrah_btn.setToolTip("Update CARRAH code from GitHub without touching libraries or PINs")
        self.update_carrah_btn.clicked.connect(self.start_carrah_update)

        prof_lbl = QLabel("Profile:")
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(115)
        self._reload_profile_combo()
        self.profile_combo.currentTextChanged.connect(self.on_profile_selected)
        self.new_prof_btn = QPushButton("+ Profile")
        self.new_prof_btn.clicked.connect(self.create_profile_dialog)
        self.lock_btn = QPushButton("Security")
        self.lock_btn.clicked.connect(self.manage_profile_security)

        tools_row.addWidget(theme_lbl)
        tools_row.addLayout(self.theme_btns)
        tools_row.addStretch()
        tools_row.addWidget(self.import_btn)
        tools_row.addWidget(self.import_folder_btn)
        tools_row.addWidget(self.scan_btn)
        tools_row.addWidget(self.update_yt_btn)
        tools_row.addWidget(self.update_carrah_btn)
        root.addLayout(tools_row)

        profile_row = QHBoxLayout()
        profile_row.setSpacing(6)
        profile_row.addWidget(prof_lbl)
        profile_row.addWidget(self.profile_combo)
        profile_row.addWidget(self.new_prof_btn)
        profile_row.addWidget(self.lock_btn)
        profile_row.addStretch()
        root.addLayout(profile_row)

        # URL Download Bar + Live Library Search Bar
        action_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste YouTube / media URL here to download, convert & play...")
        self.dl_mode_btn = QPushButton("Mode: Video (MP4)")
        self.dl_mode_btn.setCheckable(True)
        self.dl_mode_btn.setToolTip("Click to toggle between Live Video (MP4) and Fast Audio + Cover (M4A)")
        self.dl_mode_btn.clicked.connect(self._toggle_dl_mode)
        self.add_btn = QPushButton("+ Download")
        self.add_btn.clicked.connect(self.start_download)

        self.search_input = QLineEdit()
        self.search_input.setMinimumWidth(130)
        self.search_input.setMaximumWidth(260)
        self.search_input.setPlaceholderText("Search library thumbnails...")
        self.search_input.textChanged.connect(self.populate_grid)

        action_row.addWidget(self.url_input)
        action_row.addWidget(self.dl_mode_btn)
        action_row.addWidget(self.add_btn)
        action_row.addWidget(self.search_input)
        root.addLayout(action_row)

        # Status / Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat(f"Ready — {len(self.data.get('items', []))} tracks in library")
        root.addWidget(self.progress_bar)

        # Thumbnail Grid
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_container = QWidget()
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(14)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.grid_container)
        root.addWidget(self.scroll)

        # Bottom Transport (Start / Pause / Stop) + Compact 5-Band Equalizer Bar
        footer = QHBoxLayout()
        footer.setSpacing(10)

        self.start_btn = QPushButton("▶ Start")
        self.start_btn.setMinimumWidth(85)
        self.start_btn.clicked.connect(self.start_playback)

        self.pause_btn = QPushButton("⏸ Pause")
        self.pause_btn.setMinimumWidth(85)
        self.pause_btn.clicked.connect(self.pause_playback)

        self.stop_btn = QPushButton("⏹ Stop")
        self.stop_btn.setMinimumWidth(85)
        self.stop_btn.clicked.connect(self.stop_playback)

        self.now_playing = QLabel("Active: None")
        self.now_playing.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        # Compact 5-Band EQ
        eq_frame = QFrame()
        eq_frame.setObjectName("EqBox")
        eq_layout = QHBoxLayout(eq_frame)
        eq_layout.setContentsMargins(8, 4, 8, 4)
        eq_layout.setSpacing(8)

        eq_title = QLabel("EQ:")
        eq_layout.addWidget(eq_title)

        preset_col = QVBoxLayout()
        preset_col.setSpacing(3)
        preset_row1 = QHBoxLayout()
        preset_row1.setSpacing(4)
        preset_row2 = QHBoxLayout()
        preset_row2.setSpacing(4)

        short_names = [
            ("Flat", "Flat"),
            ("Club", "Dark Club / Bass"),
            ("Sub", "Deep Sub"),
            ("Vocal", "Vocal / Clear"),
            ("Treble", "Treble Boost"),
        ]
        for idx_p, (btn_lbl, full_key) in enumerate(short_names):
            pb = QPushButton(btn_lbl)
            pb.setStyleSheet("padding: 2px 6px; font-size: 11px; border: 2px solid #881337;")
            pb.clicked.connect(lambda _checked, k=full_key: self.apply_eq_preset(k))
            if idx_p < 3:
                preset_row1.addWidget(pb)
            else:
                preset_row2.addWidget(pb)

        preset_col.addLayout(preset_row1)
        preset_col.addLayout(preset_row2)
        eq_layout.addLayout(preset_col)

        saved_eq = self.data.get("eq", [0, 0, 0, 0, 0])
        for idx, label_txt in enumerate(["60", "230", "910", "4k", "14k"]):
            band_col = QVBoxLayout()
            band_col.setSpacing(1)
            sl = QSlider(Qt.Orientation.Vertical)
            sl.setRange(-12, 12)
            sl.setFixedHeight(36)
            sl.setValue(int(saved_eq[idx]) if idx < len(saved_eq) else 0)
            sl.valueChanged.connect(self.on_eq_slider_changed)
            lbl = QLabel(label_txt)
            lbl.setStyleSheet("font-size: 10px;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            band_col.addWidget(sl, alignment=Qt.AlignmentFlag.AlignCenter)
            band_col.addWidget(lbl)
            eq_layout.addLayout(band_col)
            self.eq_sliders.append(sl)

        self.mute_btn = QPushButton("Unmute" if self.data.get("muted", False) else "Mute")
        self.mute_btn.clicked.connect(self.toggle_mute)

        vol_lbl = QLabel("Vol:")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setFixedWidth(100)
        self.vol_slider.setValue(self.data.get("volume", 65))
        self.vol_slider.valueChanged.connect(self.change_volume)

        footer_box = QVBoxLayout()
        footer_box.setSpacing(4)
        transport_row = QHBoxLayout()
        transport_row.setSpacing(8)
        transport_row.addWidget(self.start_btn)
        transport_row.addWidget(self.pause_btn)
        transport_row.addWidget(self.stop_btn)
        transport_row.addStretch(1)
        transport_row.addWidget(eq_frame)
        transport_row.addStretch(1)
        transport_row.addWidget(self.mute_btn)
        transport_row.addWidget(vol_lbl)
        transport_row.addWidget(self.vol_slider)

        self.now_playing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_box.addLayout(transport_row)
        footer_box.addWidget(self.now_playing)
        root.addLayout(footer_box)

    def apply_theme(self, color_name: str):
        accent = ACCENTS.get(color_name, "#c026d3")
        # 3-tone letter styling: Active Accent + Crimson Red (#ef4444) + Ember Gold/Cyan highlight
        tri_highlight = "#38bdf8" if color_name in ("Magenta", "Red", "Orange") else "#f59e0b"
        try:
            ico_path = generate_carrah_icon(accent, tri_highlight)
            new_ico = QIcon(ico_path)
            self.setWindowIcon(new_ico)
            if hasattr(self, "tray"):
                self.tray.setIcon(new_ico)
        except Exception:
            pass
        if hasattr(self, "carrah_logo_lbl"):
            self.carrah_logo_lbl.setText(
                f'<span style="font-size:32px; font-weight:900; letter-spacing:3px;">'
                f'<span style="color:{accent};">C</span>'
                f'<span style="color:#ef4444;">A</span>'
                f'<span style="color:{tri_highlight};">R</span>'
                f'<span style="color:{accent};">R</span>'
                f'<span style="color:#ef4444;">A</span>'
                f'<span style="color:{tri_highlight};">H</span>'
                f'</span>'
            )
        qss = f"""
        QMainWindow, QWidget {{
            background-color: #090906;
            color: {accent};
            font-family: 'Ubuntu', 'Sans-Serif';
            font-size: 13px;
        }}
        QLabel#CarrahBrand {{
            padding: 0px 4px;
        }}
        QLabel#HeaderBanner {{
            font-size: 13px;
            font-weight: bold;
            letter-spacing: 1px;
            padding-top: 8px;
        }}
        QLineEdit, QComboBox, QScrollArea {{
            background-color: #121216;
            color: {accent};
            border: 3px solid #881337;
            border-radius: 6px;
            padding: 6px 10px;
        }}
        QLineEdit:focus, QComboBox:hover {{
            border: 3px solid #ef4444;
        }}
        QPushButton {{
            background-color: #121216;
            color: {accent};
            border: 3px solid #881337;
            border-radius: 6px;
            padding: 6px 12px;
            font-weight: bold;
        }}
        QPushButton:hover {{
            background-color: #1f1218;
            border: 3px solid #ef4444;
        }}
        QFrame#Card {{
            background-color: #121216;
            border: 3px solid #881337;
            border-radius: 8px;
        }}
        QFrame#Card:hover {{
            background-color: #191218;
            border: 3px solid #ef4444;
        }}
        QFrame#ActiveCard {{
            background-color: #1c1118;
            border: 4px solid {accent};
            border-radius: 8px;
        }}
        QFrame#EqBox {{
            background-color: #121216;
            border: 3px solid #881337;
            border-radius: 6px;
        }}
        QProgressBar {{
            background-color: #121216;
            border: 3px solid #881337;
            border-radius: 5px;
            text-align: center;
            color: {accent};
            height: 22px;
            font-weight: bold;
        }}
        QProgressBar::chunk {{
            background-color: #881337;
        }}
        QSlider::groove:horizontal {{
            background: #18181f;
            height: 6px;
            border: 2px solid #881337;
        }}
        QSlider::handle:horizontal {{
            background: {accent};
            width: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }}
        QSlider::groove:vertical {{
            background: #18181f;
            width: 5px;
            border: 1px solid #881337;
        }}
        QSlider::handle:vertical {{
            background: {accent};
            height: 10px;
            margin: 0 -4px;
            border-radius: 5px;
        }}
        """
        self.setStyleSheet(qss)

    def _reload_profile_combo(self):
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for pname, pmeta in self.profiles_cfg["profiles"].items():
            badge = " [PIN]" if pmeta.get("pin_hash") else (" [Kids Safe]" if pmeta.get("safe_mode") else "")
            self.profile_combo.addItem(f"{pname}{badge}", pname)
        idx = self.profile_combo.findData(self.active_profile)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.blockSignals(False)

    def _verify_pin(self, profile_name: str, reason: str = "unlock this profile") -> bool:
        pmeta = self.profiles_cfg["profiles"].get(profile_name, {})
        pin_hash = pmeta.get("pin_hash", "")
        if not pin_hash:
            return True
        entered, ok = _ask_text_ontop(self, "CARRAH Library Lock", f"Enter PIN for '{profile_name}' to {reason}:", password=True)
        if not ok:
            return False
        if _hash_pin(entered.strip(), pmeta.get("salt", "")) != pin_hash:
            _warn_ontop(self, "Incorrect PIN", "That PIN did not match.")
            return False
        return True

    def _check_safe_mode_pin(self, action_desc: str) -> bool:
        pmeta = self.profiles_cfg["profiles"].get(self.active_profile, {})
        if not pmeta.get("safe_mode"):
            return True
        return self._verify_pin(self.active_profile, f"{action_desc} (Kids Safe Mode active)")

    def _sync_ui_from_profile_data(self):
        self.apply_theme(self.data.get('theme', 'Magenta'))
        eq = self.data.get('eq', [0, 0, 0, 0, 0])
        for sl, v in zip(getattr(self, 'eq_sliders', []), eq):
            sl.blockSignals(True); sl.setValue(int(v)); sl.blockSignals(False)
        self.engine.set_equalizer(eq)
        vol = int(self.data.get('volume', 65))
        if hasattr(self, 'vol_slider'):
            self.vol_slider.blockSignals(True); self.vol_slider.setValue(vol); self.vol_slider.blockSignals(False)
        self.engine.set_volume(vol)
        muted = bool(self.data.get('muted', False))
        if hasattr(self, 'mute_btn'):
            self.mute_btn.setText('Unmute' if muted else 'Mute')
        self.engine.set_mute(muted)

    def on_profile_selected(self, _display_text: str):
        if not self._check_safe_mode_pin('switch profiles'):
            self._reload_profile_combo(); return
        target = self.profile_combo.currentData()
        if not target or target == self.active_profile:
            return
        if not self._verify_pin(target, "open this library"):
            self._reload_profile_combo()
            return
        self.stop_playback()
        self.active_profile = target
        self.profiles_cfg["active"] = target
        _save_profiles_cfg(self.profiles_cfg)
        self.cur_lib_dir, self.cur_meta_file = _get_profile_paths(target)
        self.data = {"theme": "Magenta", "last_video": "", "muted": False, "volume": 65, "eq": list((0, 0, 0, 0, 0)), "items": []}
        if os.path.exists(self.cur_meta_file):
            try:
                with open(self.cur_meta_file, "r", encoding="utf-8") as f:
                    self.data.update(json.load(f))
            except Exception:
                pass
        self._reload_profile_combo()
        self._sync_ui_from_profile_data()
        self.populate_grid()
        self.refresh_library()
    def create_profile_dialog(self):
        if not self._check_safe_mode_pin('create a profile'): return
        name, ok = _ask_text_ontop(self, "New CARRAH Profile", "Profile name (e.g., Mom, Teen, Kids):")
        if not ok or not name.strip():
            return
        clean = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip()
        if not clean or clean in self.profiles_cfg["profiles"]:
            return
        self.stop_playback()
        self.profiles_cfg["profiles"][clean] = {"pin_hash": "", "salt": "", "safe_mode": False}
        self.active_profile = clean
        self.profiles_cfg["active"] = clean
        _save_profiles_cfg(self.profiles_cfg)
        self.cur_lib_dir, self.cur_meta_file = _get_profile_paths(clean)
        self.data = {"theme": "Magenta", "last_video": "", "muted": False, "volume": 65, "eq": list((0, 0, 0, 0, 0)), "items": []}
        save_metadata(self.cur_meta_file, self.data)
        self._reload_profile_combo()
        self.populate_grid()
        self.refresh_library()

    def manage_profile_security(self):
        pmeta = self.profiles_cfg["profiles"].get(self.active_profile, {})
        if pmeta.get("pin_hash") and not self._verify_pin(self.active_profile, "change security settings"):
            return
        menu = QMenu(self)
        act_set = menu.addAction("Set / Change Profile PIN Lock")
        act_clr = menu.addAction("Remove Profile PIN Lock") if pmeta.get("pin_hash") else None
        act_safe = menu.addAction("Disable Kids Safe Mode" if pmeta.get("safe_mode") else "Enable Kids Safe Mode (Lock Downloads & Deletes)") if self.active_profile != "Default" else None
        act_del = None
        if self.active_profile != "Default":
            menu.addSeparator()
            act_del = menu.addAction(f"Delete Profile '{self.active_profile}'")
        chosen = menu.exec(self.lock_btn.mapToGlobal(self.lock_btn.rect().bottomLeft()))
        if not chosen:
            return
        if chosen == act_set:
            pin, ok = _ask_text_ontop(self, "Set Profile PIN", f"Enter 4-8 digit PIN for '{self.active_profile}':", password=True)
            if ok and len(pin.strip()) >= 4:
                salt = secrets.token_hex(8)
                pmeta["salt"], pmeta["pin_hash"] = salt, _hash_pin(pin.strip(), salt)
                _save_profiles_cfg(self.profiles_cfg)
                self._reload_profile_combo()
        elif act_clr and chosen == act_clr:
            pmeta["pin_hash"] = pmeta["salt"] = ""
            pmeta["safe_mode"] = False
            _save_profiles_cfg(self.profiles_cfg)
            self._reload_profile_combo()
        elif act_safe and chosen == act_safe:
            if not pmeta.get("safe_mode") and not pmeta.get("pin_hash"):
                pin, ok = _ask_text_ontop(self, "Parent PIN Required", "Set a Parent PIN to protect Kids Safe Mode:", password=True)
                if not ok or len(pin.strip()) < 4:
                    return
                salt = secrets.token_hex(8)
                pmeta["salt"], pmeta["pin_hash"] = salt, _hash_pin(pin.strip(), salt)
            pmeta["safe_mode"] = not pmeta.get("safe_mode", False)
            _save_profiles_cfg(self.profiles_cfg)
            self._reload_profile_combo()
        elif act_del and chosen == act_del and self.active_profile != "Default":
            victim = self.active_profile
            if not _confirm_ontop(self, "Delete Profile", f"Delete profile '{victim}' and all media inside its folder?"):
                return
            sdir = re.sub(r"[^A-Za-z0-9 _-]", "_", victim).strip() or "Profile"
            vdir = os.path.join(PROFILES_DIR, sdir)
            if self.active_path and os.path.abspath(self.active_path).startswith(os.path.abspath(vdir) + os.sep): self.stop_playback()
            if os.path.isdir(vdir):
                shutil.rmtree(vdir, ignore_errors=True)
            self.profiles_cfg["profiles"].pop(victim, None)
            self.active_profile = "Default"
            self.profiles_cfg["active"] = "Default"
            _save_profiles_cfg(self.profiles_cfg)
            self.cur_lib_dir, self.cur_meta_file = _get_profile_paths("Default")
            self.data = {"theme": self.data.get("theme", "Magenta"), "last_video": "", "muted": False, "volume": 65, "eq": [0]*5, "items": []}
            if os.path.exists(self.cur_meta_file):
                try:
                    with open(self.cur_meta_file, "r", encoding="utf-8") as f:
                        self.data.update(json.load(f))
                except Exception:
                    pass
            self._reload_profile_combo()
            self._sync_ui_from_profile_data()
            self.populate_grid()
            self.refresh_library()

    def remove_library_item(self, item: dict):
        if not self._check_safe_mode_pin("remove a track"):
            return
        path = item.get("path", "")
        if path and os.path.exists(path) and _confirm_ontop(self, "Remove Track", f"Delete '{item.get('title', 'track')}'?"):
            os.remove(path)
            self.refresh_library()

    def on_theme_changed(self, color_name: str):
        self.data["theme"] = color_name
        save_metadata(self.cur_meta_file, self.data)
        self.apply_theme(color_name)
        self.populate_grid()

    def populate_grid(self):
        while self.grid_layout.count():
            child = self.grid_layout.takeAt(0)
            w = child.widget()
            if w: w.hide(); w.setParent(None); w.deleteLater()

        query = self.search_input.text().strip().lower() if hasattr(self, "search_input") else ""
        all_items = self.data.get("items", [])
        items = [it for it in all_items if not query or query in it.get("title", "").lower()]

        avail_w = self.scroll.viewport().width() if hasattr(self, "scroll") else (self.width() - 60)
        cols = max(4, avail_w // 268)
        for idx, item in enumerate(items):
            is_active = (item.get("path") == self.active_path)
            card = WallpaperCard(item, self.select_wallpaper, is_active=is_active)
            self.grid_layout.addWidget(card, idx // cols, idx % cols)

        self.progress_bar.setFormat(f"Ready — Showing {len(items)} of {len(all_items)} tracks in library")

    def _track_worker(self, w):
        self._bg_workers.append(w)
        w.finished.connect(lambda wk=w: (self._bg_workers.remove(wk) if wk in self._bg_workers else None, wk.deleteLater()))

    def refresh_library(self):
        try:
            if self.scan_worker and self.scan_worker.isRunning():
                return
        except RuntimeError:
            self.scan_worker = None
        self.progress_bar.setFormat("Scanning library & generating thumbnails...")
        tm = self.cur_meta_file
        w = ScanWorker(self.cur_lib_dir, tm)
        self.scan_worker = w
        self._track_worker(w)
        w.done.connect(lambda d, m=tm: self._on_scan_done(d, m))
        w.start()

    def _on_scan_done(self, data: dict, m: str = ''):
        if m and m != self.cur_meta_file: return
        self.data = data
        self.populate_grid()

    def import_files_dialog(self):
        if not self._check_safe_mode_pin('import files'):
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio or Video Files to Import into CARRAH",
            os.path.expanduser("~"),
            "Media Files (*.mp3 *.m4a *.aac *.flac *.wav *.ogg *.opus *.wma *.alac *.aiff *.aif *.mp4 *.mkv *.webm *.mov *.m4v *.avi *.wmv *.flv *.ts *.mts *.m2ts *.ogv *.3gp *.mpg *.mpeg);;All Files (*)",
        )
        if files:
            added = import_local_files(files, self.cur_lib_dir)
            self.refresh_library()
            self.progress_bar.setFormat(f"Imported {added} new file(s) into CARRAH library")

    def import_folder_dialog(self):
        if not self._check_safe_mode_pin('import a folder'):
            return
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder to Import into CARRAH",
            os.path.expanduser("~"),
        )
        if folder:
            added = import_local_files([folder], self.cur_lib_dir)
            self.refresh_library()
            self.progress_bar.setFormat(f"Imported {added} new file(s) from folder into CARRAH library")

    def select_wallpaper(self, item: dict):
        try:
            muted = self.data.get("muted", False)
            vol = self.data.get("volume", 65)
            eq = [sl.value() for sl in self.eq_sliders]
            self.engine.play_item(item, muted=muted, volume=vol, eq_gains=eq)
            self.active_path = item["path"]
            self.data["last_video"] = item["path"]
            save_metadata(self.cur_meta_file, self.data)
            self.now_playing.setText(f"Looping: {item['title']}")
            self.populate_grid()
            QTimer.singleShot(250, lambda: (self.raise_(), self.activateWindow()))
        except Exception as exc:
            _warn_ontop(self, "CARRAH Playback Error", str(exc))

    def start_playback(self):
        if self.active_path and self.engine.paused:
            self.engine.toggle_pause()
            if self.engine.current_item:
                self.now_playing.setText(f"Looping: {self.engine.current_item['title']}")
            return
        items = self.data.get("items", [])
        target_path = self.active_path or self.data.get("last_video", "")
        target = next((it for it in items if it["path"] == target_path), items[0] if items else None)
        if target:
            self.select_wallpaper(target)

    def pause_playback(self):
        if not self.active_path or self.engine.paused:
            return
        self.engine.toggle_pause()
        self.now_playing.setText('Paused (Showing Thumbnail)')

    def stop_playback(self):
        self.engine.stop()
        self.active_path = ""
        self.now_playing.setText("Stopped")
        self.populate_grid()

    def apply_eq_preset(self, preset_name: str):
        gains = EQ_PRESETS.get(preset_name, [0, 0, 0, 0, 0])
        for sl, val in zip(self.eq_sliders, gains):
            sl.blockSignals(True)
            sl.setValue(val)
            sl.blockSignals(False)
        self.on_eq_slider_changed()

    def on_eq_slider_changed(self):
        gains = [sl.value() for sl in self.eq_sliders]
        self.data["eq"] = gains
        save_metadata(self.cur_meta_file, self.data)
        self.engine.set_equalizer(gains)

    def _toggle_dl_mode(self):
        if self.dl_mode_btn.isChecked():
            self.dl_mode_btn.setText("Mode: Audio (Fast)")
        else:
            self.dl_mode_btn.setText("Mode: Video (MP4)")

    def start_yt_update(self):
        self.update_yt_btn.setEnabled(False)
        self.add_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Updating yt-dlp & clearing cache...")
        self.yt_worker = UpdateYtDlpWorker()
        self.yt_worker.progress.connect(self.on_download_progress)
        self.yt_worker.finished_ok.connect(self.on_yt_update_done)
        self.yt_worker.failed.connect(self.on_yt_update_error)
        self.yt_worker.start()

    def on_yt_update_done(self, msg: str):
        self.update_yt_btn.setEnabled(True)
        self.add_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        self.progress_bar.setFormat(f"Ready — {msg}")

    def on_yt_update_error(self, err: str):
        self.update_yt_btn.setEnabled(True)
        self.add_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat(f"yt-dlp update failed: {err}")

    def start_carrah_update(self):
        self.update_carrah_btn.setEnabled(False)
        self.update_yt_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Checking GitHub for CARRAH updates...")
        self.carrah_upd_worker = UpdateCarrahWorker()
        self.carrah_upd_worker.progress.connect(self.on_download_progress)
        self.carrah_upd_worker.finished_ok.connect(self.on_carrah_update_done)
        self.carrah_upd_worker.failed.connect(self.on_carrah_update_error)
        self.carrah_upd_worker.start()

    def on_carrah_update_done(self, msg: str, updated: bool):
        self.update_carrah_btn.setEnabled(True)
        self.update_yt_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        self.progress_bar.setFormat(f"Ready — {msg}")
        if updated and _confirm_ontop(self, "CARRAH Update Ready", f"{msg}\n\nRestart CARRAH now?"):
            import subprocess
            self.engine.stop()
            uapp = os.path.expanduser("~/.local/share/carrah-wallpaper/code/app.py")
            subprocess.Popen([sys.executable, uapp if os.path.isfile(uapp) else os.path.abspath(__file__)], start_new_session=True)
            QApplication.quit()

    def on_carrah_update_error(self, err: str):
        self.update_carrah_btn.setEnabled(True)
        self.update_yt_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat(f"CARRAH update failed: {err}")
        _warn_ontop(self, "CARRAH Update Error", str(err))

    def start_download(self):
        if not self._check_safe_mode_pin('download media'):
            return
        url = self.url_input.text().strip()
        if not url:
            return
        self.add_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Starting yt-dlp...")

        audio_mode = self.dl_mode_btn.isChecked()
        self.worker = DownloadWorker(url, self.cur_lib_dir, audio_only_mode=audio_mode)
        self.worker.progress.connect(self.on_download_progress)
        self.worker.finished_ok.connect(self.on_download_done)
        self.worker.failed.connect(self.on_download_error)
        self.worker.start()

    def on_download_progress(self, pct: int, msg: str):
        self.progress_bar.setValue(pct)
        self.progress_bar.setFormat(msg)

    def on_download_done(self, _msg: str):
        self.add_btn.setEnabled(True)
        self.url_input.clear()
        self.refresh_library()

    def on_download_error(self, err: str):
        self.add_btn.setEnabled(True)
        self.progress_bar.setFormat("Download failed")
        _warn_ontop(self, "CARRAH Download Error", err)

    def toggle_mute(self):
        new_muted = not self.data.get("muted", False)
        self.data["muted"] = new_muted
        save_metadata(self.cur_meta_file, self.data)
        self.mute_btn.setText("Unmute" if new_muted else "Mute")
        self.engine.set_mute(new_muted)

    def change_volume(self, val: int):
        self.data["volume"] = val
        save_metadata(self.cur_meta_file, self.data)
        self.engine.set_volume(val)

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 110:
            if self.windowHandle() and self.windowHandle().startSystemMove():
                event.accept()
                return
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "grid_layout"):
            self.populate_grid()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(120, self.engine._pin_video_below_windows)
            QTimer.singleShot(450, self.engine._pin_video_below_windows)

    def closeEvent(self, event):
        self.engine.stop()
        super().closeEvent(event)

if __name__ == "__main__":
    import socket
    sock_path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "carrah-instance.sock")
    try:
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        probe.connect(sock_path)
        probe.sendall(b"SHOW")
        probe.close()
        sys.exit(0)
    except Exception:
        try:
            os.unlink(sock_path)
        except OSError:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("CARRAH")
    app.setDesktopFileName("carrah-wallpaper")
    win = CarrahWindow()
    app.applicationStateChanged.connect(
        lambda st: win._restore_window()
        if st == Qt.ApplicationState.ApplicationActive and (win.isMinimized() or not win.isVisible())
        else None
    )
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    srv.listen(5)
    srv.setblocking(False)
    def _on_ipc_conn():
        try:
            conn, _ = srv.accept()
            conn.recv(16)
            conn.close()
        except Exception:
            pass
        win._restore_window()
    notifier = QSocketNotifier(srv.fileno(), QSocketNotifier.Type.Read, app)
    notifier.activated.connect(_on_ipc_conn)
    win.show()
    sys.exit(app.exec())
