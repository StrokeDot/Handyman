"""MotionCraft: 3D book page-turn overlays with transparent backgrounds.

Pick a book template and your page images, adjust the timing, press Render.
Blender does the 3D work in the background; you never need to open it.
"""
import copy
import json
import shutil
import subprocess
import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

# HENRY II 2026-12-22: opening screen like Scriptoria's. When the app is started (not when
# tests import this file), the window comes first and the program loads behind it.
_INTRO = None


def _open_intro():
    global _INTRO
    try:
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication as _QApp
        # The same start as main(): these must be set before the QApplication exists.
        _QApp.setAttribute(_Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')
        _QApp(sys.argv)
        import intro
        import paths as _paths
        _INTRO = intro.Intro('MOTIONCRAFT', _paths.resource_dir() / 'assets' / 'icon.png', '#d9a54a')
        _INTRO.start()

        def load():
            import importlib
            for name in ('numpy', 'blender_bridge', 'book_model', 'camera_fit', 'encode', 'picture_finder',
                         'picture_store', 'nav_ball', 'project_files', 'templates', 'updater', 'book_dialog',
                         'journal_dialog', 'image_fit', 'framing_view', 'live_view', 'page_curl',
                         'timeline_panel', 'clips', 'marked_slider'):
                try:
                    importlib.import_module(name)
                except Exception:
                    pass
        _INTRO.wait(load)
    except Exception:
        try:
            if _INTRO is not None:
                _INTRO.close()
        except Exception:
            pass
        _INTRO = None


if __name__ == '__main__':
    _open_intro()


from PySide6.QtCore import QEventLoop, QSettings, QSize, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QToolButton,
    QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QGridLayout, QMessageBox, QProgressBar, QProgressDialog, QPushButton, QScrollArea, QSlider, QSpinBox,
    QSizePolicy, QSplitter, QStackedWidget, QTabWidget, QVBoxLayout, QWidget, QFrame,
)

import blender_bridge as bb
import book_model
import camera_fit as cf
import encode
import paths
import picture_finder
import picture_store
import nav_ball
import project_files
import templates
import updater

# Work by others that the app uses, with credit (shown in Settings > Sources)
SOURCES_HTML = (
    'Hand and sleeve 3D model: <b>"Hand With Gloves"</b> by '
    '<a href="https://sketchfab.com/teenjust500">JUST (@teenjust500)</a> on Sketchfab '
    '(<a href="https://sketchfab.com/3d-models/hand-with-gloves-5a6a434b8ec943ffacc581358781eecb">the model</a>), '
    'licensed <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. '
    'Rigged for MotionCraft and the gloves recoloured to brown leather.')
from book_dialog import BookDialog
from journal_dialog import JournalDialog, required_size
import image_fit
from image_fit import ImageFitDialog

# Check for Qt WebEngine WITHOUT importing it: importing it early reconfigures Qt's OpenGL
# setup and can leave the Live 3D view (a QOpenGLWidget) black.
try:
    import importlib.util as _ilu
    HAVE_WEBENGINE = _ilu.find_spec('PySide6.QtWebEngineWidgets') is not None
except Exception:
    HAVE_WEBENGINE = False
from framing_view import FramingView
try:
    from live_view import LiveView, GL_IMPORT_ERROR
except Exception as _exc:  # PySide6 without OpenGL widgets, or PyOpenGL missing
    LiveView, GL_IMPORT_ERROR = None, str(_exc)
from page_curl import Timeline, layout_pages
from timeline_panel import TimelinePanel
from clips import (Clip, ClipTimeline, clip_from_dict, clip_to_dict, export_range, open_before_turns,
                   riffle_frames, timeline_marks, turn_starts)
from marked_slider import MarkedSlider
from version import APP_NAME, APP_VERSION, OLD_NAME

# HENRY II 2026-12-22: StrokeScribe's calm graphite look (rounded panels on a darker window,
# flat buttons, soft pill tabs), with MotionCraft's own gold kept as the one accent colour:
# the main action, what is chosen, focus and sliders.
C = dict(window='#101113', panel='#1A1B1E', raised='#26282C', raised_hover='#30333A', pressed='#22242A',
         input='#222428', border='#33363C', border_strong='#4A4E57', text='#E6E7EA', muted='#A4A7AF',
         dim='#6E727B', accent='#D08A2C', accent_hover='#E39A38', accent_text='#1B1206',
         selection='#3A2E1E', gold='#E8C58A')
C.update({k: (paths.resource_dir() / 'assets' / f'{k}.svg').as_posix() for k in ('check', 'eye', 'eye_off')})
C.update({k: (paths.resource_dir() / 'assets' / f'{k}.png').as_posix()
          for k in ('spin_up', 'spin_down', 'spin_up_disabled', 'spin_down_disabled')})   # arrows from StrokeScribe
APP_STYLE = """
QMainWindow, QWidget#central {{ background: {window}; }}
QFrame#topBar, QWidget#panel {{ background: {panel}; border: 0px; border-radius: 12px; }}
QLabel {{ background: transparent; }}
QGroupBox {{ font-weight: 700; font-size: 13px; color: {text}; border: 0px; border-top: 1px solid {border};
            border-radius: 0px; margin-top: 18px; padding: 12px 2px 4px 2px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 2px; padding: 0 4px 0 0; color: {text}; }}
QGroupBox#step {{ border-top: 0px; margin-top: 14px; }}
QGroupBox::indicator {{ width: 15px; height: 15px; }}
QPushButton {{ padding: 7px 13px; border-radius: 8px; background: {raised}; border: 1px solid transparent;
              color: {text}; font-weight: 500; }}
QPushButton:hover {{ background: {raised_hover}; }}
QPushButton:pressed {{ background: {pressed}; }}
QPushButton:disabled {{ color: {dim}; background: {raised}; border-color: transparent; }}
QPushButton:focus {{ border: 1px solid {accent}; }}
QPushButton#primary {{ background: {accent}; color: {accent_text}; font-weight: 700; font-size: 14px;
                      padding: 8px 22px; border: none; }}
QPushButton#primary:hover {{ background: {accent_hover}; }}
QPushButton#primary:disabled {{ background: {raised}; color: {dim}; }}
QPushButton#accent {{ background: {raised}; border: 1px solid {border_strong}; color: {gold}; font-weight: 600;
                     padding: 8px 12px; }}
QPushButton#accent:hover {{ background: {raised_hover}; border-color: {accent}; }}
QPushButton#accent:disabled {{ color: {dim}; border-color: {border}; }}
QPushButton#small {{ padding: 4px 9px; }}
QPushButton#tab {{ padding: 6px 14px; background: transparent; color: {muted}; font-weight: 600; }}
QPushButton#tab:hover {{ background: {raised}; color: {text}; }}
QPushButton#tab:checked {{ background: {selection}; border: 1px solid {accent}; color: {text}; }}
QPushButton:checked {{ background: {selection}; border-color: {accent}; }}
QToolButton {{ background: {raised}; color: {text}; border: 1px solid transparent; border-radius: 8px; padding: 5px 9px; }}
QToolButton:hover {{ background: {raised_hover}; }}
QToolButton:checked {{ background: {selection}; border-color: {accent}; }}
QLabel#hint {{ color: {muted}; }}
QLabel#heading {{ font-weight: 700; }}
QPushButton#project {{ background: transparent; font-weight: 600; font-size: 15px; padding: 7px 10px; }}
QPushButton#project:hover {{ background: {raised}; }}
QPushButton::menu-indicator {{ image: url("{spin_down}"); subcontrol-origin: padding; subcontrol-position: center right;
                              right: 9px; width: 10px; height: 6px; }}
QPushButton#menu, QPushButton#project {{ padding-right: 26px; }}
QPushButton#object {{ text-align: left; background: transparent; padding: 0px 12px; min-height: 40px; }}
QPushButton#object:hover {{ background: {raised}; }}
QPushButton#object:checked {{ background: {selection}; border-color: {accent}; }}
QCheckBox#eye::indicator {{ width: 20px; height: 20px; border: 0px; background: transparent; image: url("{eye_off}"); }}
QCheckBox#eye::indicator:checked {{ border: 0px; background: transparent; image: url("{eye}"); }}
QCheckBox#eye::indicator:disabled {{ border: 0px; background: transparent; image: url("{eye_off}"); }}
QCheckBox#eye:focus {{ border: 1px solid {accent}; border-radius: 6px; }}
QGroupBox#plain {{ border: 0px; margin: 0px; padding: 0px; }}
QToolButton#fold {{ border: 0px; border-top: 1px solid {border}; border-radius: 0px; background: transparent;
                   font-weight: 600; padding: 10px 2px; }}
QToolButton#fold:hover {{ color: {gold}; }}
QLabel#busy {{ background: rgba(16, 17, 19, 235); color: #f2e8da; border: 1px solid {accent};
               border-radius: 12px; padding: 18px 30px; font-size: 15px; }}
QLabel#summary {{ color: {muted}; font-weight: 600; }}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QTextEdit, QListWidget, QTreeWidget, QTableWidget {{
    background: {input}; color: {text}; border: 1px solid transparent; border-radius: 8px; padding: 4px 8px;
    selection-background-color: {selection}; selection-color: {text}; }}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{ border-color: {border_strong}; }}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
QListWidget:focus {{ border: 1px solid {accent}; }}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QLineEdit:disabled {{ color: {dim}; background: transparent; }}
QComboBox::drop-down {{ border: 0px; width: 22px; }}
QComboBox::down-arrow {{ image: url("{spin_down}"); width: 10px; height: 6px; }}
QComboBox::down-arrow:disabled {{ image: url("{spin_down_disabled}"); }}
QAbstractSpinBox {{ padding-right: 22px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; border-top-right-radius: 8px; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; border-bottom-right-radius: 8px; }}
QAbstractSpinBox::up-arrow {{ image: url("{spin_up}"); width: 10px; height: 6px; }}
QAbstractSpinBox::down-arrow {{ image: url("{spin_down}"); width: 10px; height: 6px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url("{spin_up_disabled}"); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: url("{spin_down_disabled}"); }}
QComboBox QAbstractItemView {{ background: {panel}; color: {text}; border: 1px solid {border_strong}; padding: 4px;
    selection-background-color: {selection}; selection-color: {text}; outline: 0px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ background: transparent; border: 0px; width: 18px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {raised_hover}; }}
QListWidget {{ outline: 0px; }}
QListWidget::item {{ padding: 4px; border-radius: 8px; border: 1px solid transparent; }}
QListWidget::item:hover {{ background: {raised}; }}
QListWidget::item:selected {{ background: {selection}; border: 1px solid {accent}; color: {text}; }}
QTabWidget::pane {{ border: 0px; background: {panel}; }}
QTabWidget#sideTabs {{ background: {panel}; border-radius: 12px; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {muted}; padding: 7px 13px; margin: 6px 2px 4px 2px;
               border: 0px; border-radius: 8px; font-weight: 600; }}
QTabBar::tab:hover {{ color: {text}; background: {raised}; }}
QTabBar::tab:selected {{ color: {text}; background: {raised}; }}
QScrollArea {{ background: transparent; border: 0px; }}
QScrollArea > QWidget > QWidget {{ background: {panel}; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 3px; }}
QScrollBar::handle:vertical {{ background: {border_strong}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {muted}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; margin: 3px; }}
QScrollBar::handle:horizontal {{ background: {border_strong}; border-radius: 4px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: {muted}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}
QSlider::groove:horizontal {{ background: {border}; height: 4px; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {accent}; width: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: {accent_hover}; }}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{ background: {border_strong}; }}
QProgressBar {{ border: 0px; border-radius: 6px; background: {input}; color: {text}; text-align: center;
               min-height: 14px; max-height: 14px; font-size: 10px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 6px; }}
QSplitter::handle {{ background: {window}; }}
QSplitter::handle:horizontal {{ width: 8px; }}
QSplitter::handle:vertical {{ height: 8px; }}
QSplitter::handle:hover {{ background: {accent}; }}
QMenu {{ background: {panel}; color: {text}; border: 1px solid {border_strong}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 30px; border-radius: 7px; }}
QMenu::item:selected {{ background: {selection}; }}
QMenu::item:disabled {{ color: {dim}; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 7px; border: 1px solid {muted}; border-radius: 4px; }}
QMenu::indicator:checked {{ background: {accent}; border-color: {accent}; image: url("{check}"); }}
QMenu::separator {{ height: 1px; background: {border}; margin: 4px 8px; }}
QToolTip {{ background: #2C2C2C; color: {text}; border: 1px solid {border_strong}; border-radius: 8px; padding: 7px; }}
QDialog, QMessageBox {{ background: {panel}; }}
""".format(**C)


RESOLUTIONS = {'1920 × 1080 (Full HD)': (1920, 1080), '2560 × 1440 (2K)': (2560, 1440),
               '3840 × 2160 (4K)': (3840, 2160)}
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class GltfWorker(QThread):
    """Exports the current book to .glb for the interactive viewport."""
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, blender, job):
        super().__init__()
        self.blender, self.job = blender, job
        self.proc = None

    def run(self):
        out = Path(self.job['out_dir'])
        out.mkdir(parents=True, exist_ok=True)
        job_path = out / 'job.json'
        job_path.write_text(json.dumps(self.job, indent=2), encoding='utf-8')
        tail = []
        try:
            self.proc = subprocess.Popen(bb.command_gltf(self.blender, job_path),
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, encoding='utf-8', errors='replace',
                                         creationflags=NO_WINDOW)
            for line in self.proc.stdout:
                if line.strip():
                    tail = (tail + [line.rstrip()])[-30:]
            self.proc.wait()
        except OSError as exc:
            self.failed.emit(f'Could not start Blender: {exc}')
            return
        if self.proc.returncode:
            self.failed.emit('glTF export failed.\n\n' + '\n'.join(tail))
            return
        self.finished_ok.emit(self.job['glb_path'])


class HandBakeWorker(QThread):
    """Blender works out the hands' movement for the live view (hand_bake.py; no rendering)."""
    finished_ok = Signal(str)
    failed = Signal(str)
    progress = Signal(float)

    def __init__(self, blender, job_path, out_path):
        super().__init__()
        self.blender, self.job_path, self.out_path = blender, job_path, out_path

    def run(self):
        tail = []
        try:
            proc = subprocess.Popen(bb.command_hand_bake(self.blender, self.job_path),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding='utf-8', errors='replace', creationflags=NO_WINDOW)
            for line in proc.stdout:
                if line.startswith('PROGRESS '):
                    try:
                        self.progress.emit(float(line.split()[1]))
                    except ValueError:
                        pass
                    continue
                if line.strip():
                    tail = (tail + [line.rstrip()])[-20:]
            proc.wait()
        except OSError as exc:
            self.failed.emit(f'Could not start Blender for the hands: {exc}')
            return
        if proc.returncode or not Path(self.out_path).exists():
            err = next((t[6:] for t in reversed(tail) if t.startswith('ERROR ')), tail[-1] if tail else '')
            self.failed.emit(f'The hands could not be shown in the live view: {err}')
            return
        self.finished_ok.emit(self.out_path)


class RenderWorker(QThread):
    """Runs Blender, then (optionally) FFmpeg. Emits plain progress for the UI."""
    progress = Signal(int, int, float)   # done, total, seconds per frame
    message = Signal(str)
    finished_ok = Signal(str)            # folder
    failed = Signal(str)

    def __init__(self, blender, job, encode_opts=None, workers=1):
        super().__init__()
        self.blender, self.job, self.encode_opts = blender, job, encode_opts
        self.workers = max(1, int(workers))
        self.proc = None
        self.procs = []
        self.cancelled = False
        self.blender_failed = False      # True when Blender itself failed (a fallback Blender may work)

    def cancel(self):
        self.cancelled = True
        for p in self.procs or [self.proc]:
            if p and p.poll() is None:
                p.kill()

    def run(self):
        """Any error ends the render with a message; before, an error here (e.g. Windows refusing the
        save folder) killed the thread silently and the window stayed on "Starting Blender..." forever."""
        try:
            self._run()
        except PermissionError as exc:
            self.cancel()
            self.failed.emit(f'Windows did not let MotionCraft save in this folder:\n{exc.filename or self.job["out_dir"]}\n\n'
                             'This is usually Windows Security\'s ransomware protection ("Controlled folder '
                             'access"), which guards Videos, Documents and Pictures. Choose another folder '
                             'with "Change..." next to "Save to", or allow MotionCraft in Windows Security.')
        except Exception as exc:
            self.cancel()
            self.failed.emit(f'The render stopped: {exc}')

    def _run(self):
        out = Path(self.job['out_dir'])
        out.mkdir(parents=True, exist_ok=True)
        # Journal books can be rendered by several Blenders side by side, each doing one part of
        # the video: one draws on the graphics card while another prepares or saves its frame.
        part = self.job.get('frames')
        n = self.workers if (self.job['book'].get('engine') == 'journal' and (not part or len(part) > 20)
                             and not self.job.get('blend_path')) else 1
        jobs = []
        for k in range(n):
            job = dict(self.job, chunk=[k, n]) if n > 1 else self.job
            path = out / (f'job_{k}.json' if n > 1 else 'job.json')
            path.write_text(json.dumps(job, indent=2), encoding='utf-8')
            jobs.append(path)
        error, tail, started = None, [], time.time()
        done = [0] * n
        totals = [0] * n
        lock = threading.Lock()

        def pump(k, proc):
            nonlocal error, tail
            for line in proc.stdout:
                kind, *rest = bb.parse_line(line)
                with lock:
                    if kind == 'progress':
                        done[k], totals[k] = rest
                        d = sum(done)
                        if all(totals):
                            self.progress.emit(d, sum(totals), (time.time() - started) / max(1, d))
                    elif kind == 'error':
                        error = rest[0]
                    elif kind == 'log' and line.strip():
                        tail = (tail + [f'[{k + 1}] ' + line.rstrip() if n > 1 else line.rstrip()])[-40:]
                        if line.startswith(('INFO', 'WARNING')) and k == 0:
                            self.message.emit(line.strip() + (f'  ({n} Blenders side by side)' if n > 1 else ''))
        try:
            for path in jobs:
                p = subprocess.Popen(bb.command(self.blender, path), stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                     errors='replace', creationflags=NO_WINDOW)
                self.procs.append(p)
            self.proc = self.procs[0]
            readers = [threading.Thread(target=pump, args=(k, p), daemon=True) for k, p in enumerate(self.procs)]
            for t in readers:
                t.start()
            for p in self.procs:
                p.wait()
            for t in readers:
                t.join(timeout=5)
        except OSError as exc:
            self.cancel()
            self.blender_failed = True
            self.failed.emit(f'Could not start Blender: {exc}')
            return
        if self.cancelled:
            self.failed.emit('Cancelled. Frames already rendered are in:\n' + str(out))
            return
        if any(p.returncode for p in self.procs) or error:
            self.cancel()
            self.blender_failed = True
            self.failed.emit((error or 'Blender stopped unexpectedly.') + '\n\nLast Blender output:\n' + '\n'.join(tail))
            return
        if self.encode_opts:
            try:
                self._encode(out)
            except Exception as exc:  # frames stay on disk
                self.failed.emit(str(exc))
                return
        self.finished_ok.emit(str(out))

    def _encode(self, out):
        opts, fps = self.encode_opts, self.job['fps']
        made = []
        if opts['mov']:
            self.message.emit('Encoding ProRes 4444 MOV…')
            made.append(encode.encode_mov(out, fps, size=opts.get('mov_size', 'small')))
        if opts['webm']:
            self.message.emit('Encoding transparent WebM…')
            made.append(encode.encode_webm(out, fps))
        if made and not opts['keep_png']:
            encode.delete_frames(out)


class UpdateCheck(QThread):
    found = Signal(dict)
    none = Signal(str)

    def __init__(self, manual=False):
        super().__init__()
        self.manual = manual

    def run(self):
        try:
            result = updater.check(manual=self.manual)
        except Exception as exc:
            self.none.emit(f'Could not check for updates ({exc}).')
            return
        info = result.get('info')
        if info:
            self.found.emit(info)
        else:
            self.none.emit(result.get('message') or f'You have the latest version ({APP_VERSION}).')


class UpdateDownload(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, info):
        super().__init__()
        self.info = info

    def run(self):
        try:
            path = updater.download(self.info, lambda d, t: self.progress.emit(d, t))
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.done.emit(str(path))


def checker_pixmap(pix):
    """Draw a frame over a checkerboard so transparency is visible (never exported)."""
    bg = QPixmap(pix.size())
    p = QPainter(bg)
    s = 16
    for y in range(0, pix.height(), s):
        for x in range(0, pix.width(), s):
            p.fillRect(x, y, s, s, QColor(70, 70, 76) if (x // s + y // s) % 2 else QColor(52, 52, 58))
    p.drawPixmap(0, 0, pix)
    p.end()
    return bg


class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'{APP_NAME} {APP_VERSION}')
        icon = paths.resource_dir() / 'assets' / 'icon.png'
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.settings = QSettings('StrokeDot', APP_NAME)
        if not self.settings.allKeys():                # first start after the rename: keep the old settings
            old = QSettings('StrokeDot', OLD_NAME)
            for key in old.allKeys():
                self.settings.setValue(key, old.value(key))
        self.project_path = None             # the project file "Save project" writes to
        self.worker = None
        self.update_thread = None
        self.preview_frames, self.preview_index = [], 0
        self.play_timer = QTimer(self)
        self.play_timer.timeout.connect(self._next_preview_frame)
        self.blender = bb.find_blender(self.settings.value('blender'))
        self.books = []
        self.recorded_clips = []
        self.edited_clips = None
        self._timeline_hand_edited = False   # True once clips are edited by hand in the timeline
        self._build()
        self._reload_books(self.settings.value('book', ''))
        self._load_settings()
        if not self._timeline_hand_edited:      # steps saved last time stay as they were
            self._init_timeline()
        self._update_summary()
        self._update_blender_label()
        self._update_engine_ui()
        self._camera_changed()
        self._setup_undo()
        self._show_view(0)
        self._check_recovery()
        if self.settings.value('auto_update', 'true') == 'true':
            QTimer.singleShot(2500, lambda: self._check_updates(quiet=True))

    # ---------------------------------------------------------------- layout
    def _build(self):
        """Main window, laid out in the order you work:
        top bar (project menu ... settings, render) · left: the book and its pages · centre: preview ·
        right: Scene (what is in the shot), Camera, Animation, Export.
        New things in the shot (a pen...) get a row in the Scene tab, see _build_scene."""
        central = QWidget()
        central.setObjectName('central')
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)
        self.setStyleSheet(APP_STYLE)

        # ---- top bar ------------------------------------------------------------------
        top_bar = QFrame()
        top_bar.setObjectName('topBar')
        top = QHBoxLayout(top_bar)
        top.setContentsMargins(10, 8, 10, 8)
        top.setSpacing(6)
        self.project_btn = QPushButton('New project')
        self.project_btn.setObjectName('project')
        m = QMenu(self.project_btn)
        m.setToolTipsVisible(True)
        m.addAction('New book', self._new_leather_book).setToolTip(
            'Start fresh with the Leather Journal (your pages list is cleared)')
        m.addAction('Open project…', self._open_project)
        m.addSeparator()
        self.save_btn = m.addAction('Save project\tCtrl+S', lambda: self._save_project())
        m.addAction('Save as…', lambda: self._save_project_as()).setToolTip(
            'Save this work under another name or in another folder; from then on "Save project" saves there')
        self.project_btn.setMenu(m)
        top.addWidget(self.project_btn)
        QShortcut(QKeySequence.StandardKey.Save, self).activated.connect(lambda: self._save_project())
        top.addStretch(1)
        self.summary = QLabel()
        self.summary.setObjectName('summary')
        top.addWidget(self.summary)
        top.addSpacing(12)
        self.settings_btn = QPushButton('Settings')
        self.settings_btn.setObjectName('tab')
        self.settings_btn.setCheckable(True)
        self.settings_btn.setToolTip('Blender, updates and sources')
        self.settings_btn.toggled.connect(lambda on: self.side.setCurrentIndex(1 if on else 0))
        top.addWidget(self.settings_btn)
        self.render_btn = QPushButton('Render video')
        self.render_btn.setObjectName('primary')
        self.render_btn.setToolTip('Make the final video with everything you set')
        self.render_btn.clicked.connect(self._render)
        top.addWidget(self.render_btn)
        self.cancel_btn = QPushButton('Cancel')
        self.cancel_btn.setVisible(False)           # only while Blender works
        self.cancel_btn.clicked.connect(self._cancel)
        top.addWidget(self.cancel_btn)
        outer.addWidget(top_bar)

        root = QSplitter()
        outer.addWidget(root, 1)

        # ---- left: 1 Book, 2 Pages ----------------------------------------------------
        left = self._panel()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 2, 12, 12)

        card = QHBoxLayout()
        card.setContentsMargins(0, 12, 0, 4)
        card.setSpacing(12)
        self.cover_thumb = QLabel()
        self.cover_thumb.setFixedSize(54, 76)
        card.addWidget(self.cover_thumb)
        name_col = QVBoxLayout()
        card.addLayout(name_col, 1)
        lv.addLayout(card)
        book_w = QWidget()
        bl = QVBoxLayout(book_w)
        bl.setContentsMargins(0, 0, 0, 8)
        self.book_combo = QComboBox()
        self.book_combo.setToolTip('Which book design to use')
        self.book_combo.currentIndexChanged.connect(self._update_summary)
        self.book_combo.currentIndexChanged.connect(self._book_or_size_changed)
        self.book_combo.currentIndexChanged.connect(self._update_engine_ui)
        self.book_combo.activated.connect(self._template_chosen)
        name_col.addWidget(self.book_combo)
        design = QPushButton('Change book design…')
        design.setToolTip('Change the covers (outside and inside), the spine and the paper')
        design.clicked.connect(self._edit_book)
        name_col.addWidget(design)
        row = QHBoxLayout()
        row.addWidget(QLabel('Sheets of paper'))
        self.page_count = QSpinBox()
        self.page_count.setRange(2, 2000)
        self.page_count.setValue(20)   # sheets; template overrides on load
        self.page_count.setSuffix(' sheets')
        self.page_count.setToolTip('Each sheet is 2 pages (front and back). More sheets = a thicker book '
                                   'with more pages.')
        self.page_count.valueChanged.connect(lambda *_: self._pages_changed())
        row.addWidget(self.page_count)
        bl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel('Page shape'))
        self.page_shape = QComboBox()
        for label, key in (('Flat', 'flat'), ('Curved', 'curved'), ('Very curved', 'very curved')):
            self.page_shape.addItem(label, key)
        self.page_shape.setToolTip('Curved: the pages rise out of the spine in a soft arch, like a real open book')
        self.page_shape.currentIndexChanged.connect(self._schedule_live)
        row.addWidget(self.page_shape, 1)
        bl.addLayout(row)
        row = QHBoxLayout()
        for text, fn, tip in (('Make a copy…', self._copy_book, 'Save this design under a new name'),
                              ('Open books folder', self._open_books_folder, 'Where your book designs are kept')):
            b = QPushButton(text)
            b.setObjectName('small')
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        bl.addLayout(row)
        self.blend_row = QWidget()
        r = QHBoxLayout(self.blend_row)
        r.setContentsMargins(0, 0, 0, 0)
        r.addWidget(QLabel('Page images'))
        self.blend = self._combo(bb.BLEND)
        self.blend.currentTextChanged.connect(self._schedule_live)
        r.addWidget(self.blend, 1)
        bl.addWidget(self.blend_row)
        lv.addWidget(self._fold('Book options', book_w, False))

        pagebox = QWidget()
        pl = QVBoxLayout(pagebox)
        pl.setContentsMargins(0, 0, 0, 0)
        head = QLabel('Pages')
        head.setObjectName('heading')
        pl.addWidget(head)
        self.pages = QListWidget()          # the pages themselves (the data); shown below as open spreads
        self.pages.setVisible(False)
        self.pages.model().rowsMoved.connect(self._pages_changed)
        self.page_summary = QLabel()
        self.page_summary.setObjectName('hint')
        self.page_summary.setWordWrap(True)
        pl.addWidget(self.page_summary)
        self.spreads = QListWidget()
        self.spreads.setViewMode(QListWidget.ViewMode.IconMode)     # a large picture with its text below
        self.spreads.setFlow(QListWidget.Flow.TopToBottom)
        self.spreads.setWrapping(False)
        self.spreads.setMovement(QListWidget.Movement.Static)
        self.spreads.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.spreads.setIconSize(QSize(*self.THUMB))
        self.spreads.setWordWrap(True)
        self.spreads.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.spreads.setToolTip('The book as you see it when it is open, two pages at a time. '
                                'Double-click to put pictures or text on them.')
        self.spreads.currentRowChanged.connect(self._spread_selected)
        self.spreads.itemDoubleClicked.connect(lambda *_: self._edit_layers())
        self.spreads.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.spreads.customContextMenuRequested.connect(lambda pos: self._page_menu().exec(
            self.spreads.viewport().mapToGlobal(pos)))
        self._page_keys()
        pl.addWidget(self.spreads, 1)
        self.layers_btn = QPushButton('Pictures and text on these pages…')
        self.layers_btn.setToolTip('Put pictures and text on the selected open pages (or double-click them). '
                                   '"Ink on the page" makes a picture look printed on the paper.')
        self.layers_btn.clicked.connect(self._edit_layers)
        pl.addWidget(self.layers_btn)
        row = QHBoxLayout()
        add_btn = QPushButton('Add pages')
        add_btn.setObjectName('menu')
        add_btn.setToolTip('Make the book longer')
        add_menu = QMenu(add_btn)
        add_menu.addAction('2 blank pages (one more sheet of paper)', self._add_blank)
        add_menu.addAction('Pages from pictures (each picture fills a whole page)…', self._add_images)
        add_menu.addAction('A page of text…', self._add_text)
        add_btn.setMenu(add_menu)
        row.addWidget(add_btn)
        self.page_btn = QPushButton('This page…')
        self.page_btn.setToolTip('Move, empty or remove one of the selected pages')
        self.page_btn.clicked.connect(lambda: self._page_menu().exec(
            self.page_btn.mapToGlobal(self.page_btn.rect().bottomLeft())))
        row.addWidget(self.page_btn)
        pl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel('Page turns in the video'))
        self.turn_limit = QSpinBox()
        self.turn_limit.setRange(0, 2000)
        self.turn_limit.setToolTip('How many times a page turns in the video. Each turn shows the next two pages. '
                                   'Fewer turns = a shorter video; the book keeps all its pages.')
        self.turn_limit.valueChanged.connect(self._turns_changed)
        row.addWidget(self.turn_limit)
        self.turn_of = QLabel()
        row.addWidget(self.turn_of)
        row.addStretch(1)
        pl.addLayout(row)
        self.layout_hint = QLabel()
        self.layout_hint.setObjectName('hint')
        self.layout_hint.setWordWrap(True)
        pl.addWidget(self.layout_hint)
        fit_w = QWidget()
        pf = QFormLayout(fit_w)
        self.page_framing = self._fold('Fit the selected image on its page', fit_w, False)
        row = QHBoxLayout()
        self.p_fit = QComboBox()
        self.p_fit.addItems(['Fit', 'Fill', 'Stretch'])
        row.addWidget(self.p_fit)
        self.p_scale = QDoubleSpinBox()
        self.p_scale.setRange(0.25, 4.0)
        self.p_scale.setSingleStep(0.1)
        self.p_scale.setValue(1.0)
        row.addWidget(self.p_scale)
        pf.addRow('Fit / scale', row)
        row = QHBoxLayout()
        self.p_x = QDoubleSpinBox()
        self.p_x.setRange(-1.0, 1.0)
        self.p_x.setSingleStep(0.05)
        self.p_y = QDoubleSpinBox()
        self.p_y.setRange(-1.0, 1.0)
        self.p_y.setSingleStep(0.05)
        row.addWidget(QLabel('X'))
        row.addWidget(self.p_x)
        row.addWidget(QLabel('Y'))
        row.addWidget(self.p_y)
        pf.addRow('Position', row)
        pl.addWidget(self.page_framing)
        self._fit_loading = False
        self.pages.currentRowChanged.connect(self._load_page_fit)
        self.p_fit.currentTextChanged.connect(self._apply_page_fit)
        self.p_scale.valueChanged.connect(self._apply_page_fit)
        self.p_x.valueChanged.connect(self._apply_page_fit)
        self.p_y.valueChanged.connect(self._apply_page_fit)
        lv.addWidget(pagebox, 1)
        left.setMinimumWidth(280)
        root.addWidget(left)

        # ---- centre: preview ----------------------------------------------------------
        mid = self._panel()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(12, 12, 12, 10)
        self.preview = QLabel('Open "Test" and choose "Render a still" to see your book as the final video will look.\n'
                              'The checkerboard means transparent.')
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(560, 320)
        self.preview.setStyleSheet('background:#26262b;color:#A4A7AF;border-radius:10px')
        self.views = QStackedWidget()
        self.live = LiveView() if (LiveView is not None and GL_IMPORT_ERROR is None) else None
        self.framing = self.live or FramingView()
        self.views.addWidget(self.framing)
        self._add_nav_ball()
        self.views.addWidget(self.preview)
        self.gltf = None
        row = QHBoxLayout()
        row.addStretch(1)
        self.view_shot = QPushButton('Live view')
        self.view_shot.setToolTip('Instant preview. Drag: left = look around, right = move, wheel = zoom, '
                                  'double-click = reset')
        self.view_render = QPushButton('Rendered picture')
        self.view_render.setToolTip('What Blender made when you pressed "Render a still" or "Quick test video"')
        for b, i in ((self.view_shot, 0), (self.view_render, 1)):
            b.setCheckable(True)
            b.setObjectName('tab')
            b.clicked.connect(lambda _=False, i=i: self._show_view(i))
            row.addWidget(b)
        self.true_btn = QPushButton('True shape')
        self.true_btn.setCheckable(True)
        self.true_btn.setObjectName('tab')
        self.true_btn.setToolTip('Look at the book flat from straight above, with no perspective: its real '
                                 'proportions. Only for checking the shape - the video still uses your camera.')
        self.true_btn.toggled.connect(self._true_shape)
        self.true_btn.setEnabled(self.live is not None)
        row.addWidget(self.true_btn)
        row.addStretch(1)
        self.test_btn = QPushButton('Test')
        self.test_btn.setObjectName('menu')
        self.test_btn.setToolTip('Try your book in Blender, or save one picture, before you render the whole video')
        m = QMenu(self.test_btn)
        m.setToolTipsVisible(True)
        self.still_btn = m.addAction('Render a still', self._preview_still)
        self.still_btn.setToolTip('Blender renders one picture of the open book - the real look, in about a minute')
        self.anim_btn = m.addAction('Quick test video', self._preview_anim)
        self.anim_btn.setToolTip('Blender renders a rough, low-quality video of the first two page turns')
        m.addSeparator()
        self.picture_btn = m.addAction('Export this picture', lambda: self._export_picture())
        self.picture_btn.setToolTip('Save the moment the slider is on as one PNG picture (same look and size as\n'
                                    'the video, see-through background), e.g. a blank page to draw on in StrokeScribe')
        self.test_btn.setMenu(m)
        self.view_gltf = QPushButton('glTF Viewport (Beta)')
        self.view_gltf.setCheckable(True)
        self.view_gltf.setVisible(False)
        self.view_gltf.clicked.connect(self._show_gltf)
        mv.addLayout(row)
        mv.addWidget(self.views, 1)
        self.playbar = QWidget()
        pb = QHBoxLayout(self.playbar)
        pb.setContentsMargins(0, 0, 0, 0)
        self.play_btn = QPushButton('▶ Play')
        self.play_btn.setFixedWidth(90)
        self.play_btn.clicked.connect(self._toggle_play)
        self.scrub = MarkedSlider()
        self.scrub.setRange(0, 1)
        self.scrub.valueChanged.connect(self._scrubbed)
        self.time_label = QLabel('0.0 s')
        self.time_label.setFixedWidth(90)
        self.speed = QComboBox()
        self.speed.addItems(['0.25×', '0.5×', '1×', '1.5×', '2×'])
        self.speed.setCurrentText('1×')
        self.speed.setToolTip('Playback speed of the live view (the video is not affected)')
        self.speed.currentTextChanged.connect(self._speed_changed)
        self.view_btn = QPushButton('View options')
        self.view_btn.setObjectName('menu')
        m = QMenu(self.view_btn)
        m.setToolTipsVisible(True)

        def option(text, tip, fn=None, on=False):
            a = m.addAction(text)
            a.setCheckable(True)
            a.setChecked(on)
            a.setToolTip(tip)
            if fn:
                a.toggled.connect(fn)
            return a
        self.loop = option('Repeat', 'Start again from the beginning when playback reaches the end',
                           lambda on: setattr(self.live, 'loop', on) if self.live else None, True)
        self.show_where = option('Page numbers', 'Show which pages are open, in the corner of the live view '
                                 '(never in the video)', lambda on: self._update_where(), True)
        m.addSeparator()
        self.drag_pages = option('Drag pages with the mouse', 'Left-drag a page in the live view to turn it',
                                 lambda on: setattr(self.live, 'drag_pages', on) if self.live else None)
        self.record = option('Record turns', 'While on, each page you drag with the mouse is added to the animation')
        self.view_btn.setMenu(m)
        # play and the timeline bar (drag it to move through the animation)
        self.scrub.setMinimumWidth(120)
        for wdg in (self.play_btn, self.time_label, self.scrub, self.speed, self.view_btn):
            pb.addWidget(wdg, 1 if wdg is self.scrub else 0)
        row = QHBoxLayout()
        row.addWidget(self.playbar, 1)
        row.addWidget(self.test_btn, 0, Qt.AlignmentFlag.AlignRight)     # stays when there is no live view
        mv.addLayout(row)
        self.playbar.setVisible(self.live is not None)
        if self.live is not None:
            self.live.frameChanged.connect(self._live_frame)
            self.live.pageTurned.connect(self._on_page_turned)
            self.live.failed.connect(self._live_failed)
            self.live.problem.connect(lambda m: self.status.setText(
                f'Live view skipped a frame ({m}). Details: {paths.user_dir() / "logs" / "live_view.log"}'))
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.timeout.connect(self._refresh_live)
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)             # only while Blender works
        mv.addWidget(self.progress)
        self.status = QLabel('Ready.')
        self.status.setObjectName('hint')
        self.status.setWordWrap(True)
        mv.addWidget(self.status)
        root.addWidget(mid)

        # ---- right: tabs ------------------------------------------------------------------
        tabs = QTabWidget()
        tabs.setObjectName('sideTabs')
        tabs.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.side_tabs = tabs

        tabs.addTab(self._scrolled(self._build_scene()), 'Scene')

        # Camera tab
        cam = QWidget()
        cv = QVBoxLayout(cam)
        self.framing.orbit.connect(self._orbit)
        self.framing.pan.connect(self._pan)
        self.framing.zoomed.connect(lambda n: self.zoom.setValue(round(self.zoom.value() * 1.08 ** n)))
        self.framing.reset.connect(lambda: self._apply_preset(self.shot.currentText()))
        straight = QPushButton('Straighten the book')
        straight.setToolTip('Level the picture: no sideways lean, book facing you squarely, no rotation')
        straight.clicked.connect(self._straighten)
        g, more_w, mine_w = QWidget(), QWidget(), QWidget()
        f, fm = QFormLayout(g), QFormLayout(more_w)
        self.shot = self._combo(cf.PRESETS)
        self._add_my_cameras()
        self.shot.currentTextChanged.connect(self._apply_preset)
        f.addRow('Start from', self.shot)
        self.move = self._combo(cf.MOVES)
        self.move.currentTextChanged.connect(self._camera_changed)
        f.addRow('Camera motion', self.move)
        mine = QHBoxLayout(mine_w)
        b = QPushButton('Save my camera…')
        b.setToolTip('Keep this camera under a name of your own. It appears in "Start from" for every book, '
                     'so all your books can use the same shot.')
        b.clicked.connect(self._save_my_camera)
        mine.addWidget(b)
        self.del_cam = QPushButton('Delete')
        self.del_cam.setToolTip('Delete the selected camera of your own')
        self.del_cam.clicked.connect(self._delete_my_camera)
        mine.addWidget(self.del_cam)
        self.tilt = self._slider(-89, 89, 50)
        self.turn = self._slider(-180, 180, 0)
        self.roll = self._slider(-180, 180, 0)
        self.lens = self._slider(18, 100, 35)
        self.zoom = self._slider(50, cf.MAX_ZOOM_PERCENT, 100)
        self.shift_x = self._slider(-60, 60, 0)
        self.shift_y = self._slider(-60, 60, 0)
        self._cam_numbers = []
        for form, label, sl, unit in ((f, 'Look from above ↕', self.tilt, '°'), (f, 'Walk around ↔', self.turn, '°'),
                                      (f, 'Zoom', self.zoom, ' %'), (fm, 'Lean sideways', self.roll, '°'),
                                      (fm, 'Move left / right', self.shift_x, ''),
                                      (fm, 'Move down / up', self.shift_y, ''),
                                      (fm, 'Perspective', self.lens, ' mm')):
            sl.valueChanged.connect(self._camera_changed)
            form.addRow(label, self._with_value(sl, unit))
        self.zoom_mode = QComboBox()
        self.zoom_mode.addItem('Lens (the book keeps its look)', 'lens')
        self.zoom_mode.addItem('Move the camera closer (stronger 3D)', 'closer')
        self.zoom_mode.setToolTip('How Zoom brings the book closer.\nLens: like a zoom lens, only the size changes.\n'
                                  'Move closer: the camera walks up to the book; the near end looks bigger '
                                  '(the look before version 0.10.2).')
        self.zoom_mode.currentIndexChanged.connect(self._camera_changed)
        fm.addRow('Zoom by', self.zoom_mode)
        row = QHBoxLayout()
        b = QPushButton('Reset camera')
        b.clicked.connect(lambda: self._apply_preset(self.shot.currentText()))
        row.addWidget(b)
        row.addWidget(straight)
        f.addRow(row)
        cv.addWidget(g)
        hint = QLabel('Tip: drag the live view - left button looks around, right button moves, '
                      'mouse wheel zooms, double-click resets.')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        cv.addWidget(hint)

        cv.addWidget(self._fold('More camera settings', more_w, False))
        cv.addWidget(self._fold('My cameras', mine_w, False))
        cv.addStretch(1)
        tabs.addTab(self._scrolled(cam), 'Camera')

        # Animation tab
        anim = QWidget()
        av = QVBoxLayout(anim)
        # SPEC-001 item 5: the steps of the video first; settings fold away below
        self.timeline_panel = TimelinePanel()
        self.timeline_panel.changed.connect(self._timeline_changed)
        self.timeline_panel.closeRequested.connect(self._add_close)
        self.timeline_panel.openRequested.connect(self._add_open)
        self.timeline_panel.turnRequested.connect(self._add_turn)
        self.timeline_panel.gotoRequested.connect(self._add_goto)
        av.addWidget(self.timeline_panel, 1)
        move_w, time_w = QWidget(), QWidget()
        fm, ft = QFormLayout(move_w), QFormLayout(time_w)
        f = fm
        self.opening_style = QComboBox()
        self.opening_style.addItem('Standard cover lift', 'standard')
        self.opening_style.addItem('Cinematic opening and page turns', 'cinematic')
        self.opening_style.setToolTip('Cinematic uses the prototype’s book tilt, cover peel and page curl.')
        f.addRow('Book opening style', self.opening_style)
        self.turn_style = QComboBox()
        for label, key in (('Natural (smooth arc)', 'natural'),
                           ('Corner peel (like After Effects)', 'corner peel'),
                           ('Quick and light', 'quick'),
                           ('Pushed by hand (like Arthur Morgan)', 'pushed')):
            self.turn_style.addItem(label, key)
        self.turn_style.setToolTip('How each page moves as it turns')
        self.turn_style.currentIndexChanged.connect(self._schedule_live)
        f.addRow('Page turn style', self.turn_style)
        self.opening_style.currentIndexChanged.connect(self._update_opening_controls)
        self.opening_style.currentIndexChanged.connect(self._schedule_live)
        f = ft
        self.start_closed = QCheckBox('Start closed, then open the cover')
        self.start_closed.setChecked(True)
        self.start_closed.toggled.connect(self._update_summary)
        f.addRow(self.start_closed)
        self.open_at = self._combo(book_model.OPEN_AT)
        self.open_at.currentTextChanged.connect(self._update_summary)
        f.addRow('Book opens at', self.open_at)
        self.open_s = self._spin(0.5, 6, 1.6)
        self.turn_s = self._spin(0.3, 6, 1.4)
        self.pause_s = self._spin(0, 10, 0.8)
        self.start_s = self._spin(0, 10, 0.8)
        self.end_s = self._spin(0, 10, 1.5)
        f.addRow('Cover opening', self.open_s)
        f.addRow('Each page turn', self.turn_s)
        f.addRow('Pause between turns', self.pause_s)
        f.addRow('Wait before starting', self.start_s)
        f.addRow('Wait at the end', self.end_s)
        f = fm
        self.smooth = self._slider(0, 100, 100)
        self.smooth.valueChanged.connect(self._schedule_live)
        f.addRow('Smoothness', self.smooth)
        self.curl_label = QLabel('Page curl')
        self.curl = self._slider(0, 150, 90)
        self.curl.valueChanged.connect(self._schedule_live)
        f.addRow(self.curl_label, self.curl)
        av.addWidget(self._fold('Timing (for new steps)', time_w, False))
        av.addWidget(self._fold('How the pages move', move_w, False))
        tabs.addTab(anim, 'Animation')

        # Export tab
        exp = QWidget()
        ev = QVBoxLayout(exp)
        ev.addWidget(self._build_part_box())
        out = QGroupBox('Video')
        files_w = QWidget()
        f, ff = QFormLayout(out), QFormLayout(files_w)
        self.resolution = self._combo(RESOLUTIONS)
        self.resolution.currentTextChanged.connect(self._book_or_size_changed)
        self.fps = QComboBox()
        self.fps.addItems(['24', '30', '60'])
        self.fps.setCurrentText('30')
        self.fps.currentTextChanged.connect(self._update_summary)
        self.quality = self._combo(bb.QUALITY)
        self.quality.setCurrentIndex(1)
        f.addRow('Size', self.resolution)
        f.addRow('Frames per second', self.fps)
        f.addRow('Quality', self.quality)
        self.mov = QCheckBox('MOV with transparency (best for Filmora)')
        self.mov.setChecked(True)
        self.mov_size = QComboBox()
        self.mov_size.addItem('Smaller file - looks the same (recommended)', 'small')
        self.mov_size.addItem('Maximum quality - very large file', 'max')
        self.mov_size.setToolTip('Smaller is about a quarter of the size with no visible difference')
        self.mov.toggled.connect(self.mov_size.setEnabled)
        self.webm = QCheckBox('WebM (small file)')
        self.keep_png = QCheckBox('Also keep the PNG frames')
        ff.addRow(self.mov)
        ff.addRow('MOV file size', self.mov_size)
        for w in (self.webm, self.keep_png):
            ff.addRow(w)
        tip = QLabel('Tip: 30 frames per second is plenty for page turns and makes files half the size of 60.')
        tip.setObjectName('hint')
        tip.setWordWrap(True)
        f.addRow(tip)
        row = QHBoxLayout()
        self.out_label = QLabel()
        self.out_label.setWordWrap(True)
        b = QPushButton('Change…')
        b.clicked.connect(self._choose_output)
        row.addWidget(self.out_label, 1)
        row.addWidget(b)
        f.addRow('Save to', row)
        ev.addWidget(out)
        self.render_btn2 = QPushButton('Render video')
        self.render_btn2.setObjectName('primary')
        self.render_btn2.clicked.connect(self._render)
        ev.addWidget(self.render_btn2)
        self.open_btn = QPushButton('Open video folder')
        self.open_btn.clicked.connect(lambda: self._open_output())
        ev.addWidget(self.open_btn)
        ev.addWidget(self._fold('File types (MOV, WebM, PNG)', files_w, False))
        for title, box in (('A picture instead of a video', self._build_picture_box()),
                           ('Blender file (to use the book somewhere else)', self._build_blend_box())):
            box.setTitle('')
            box.setObjectName('plain')
            ev.addWidget(self._fold(title, box, False))
        ev.addStretch(1)
        tabs.addTab(self._scrolled(exp), 'Export')

        # Settings (the button in the top bar shows them in place of the tabs)
        st = QWidget()
        sv = QVBoxLayout(st)
        row = QHBoxLayout()
        head = QLabel('Settings')
        head.setObjectName('heading')
        row.addWidget(head, 1)
        b = QPushButton('Done')
        b.clicked.connect(lambda: self.settings_btn.setChecked(False))
        row.addWidget(b)
        sv.addLayout(row)
        eng = QGroupBox('Blender (the 3D engine)')
        el = QVBoxLayout(eng)
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel('Version:'))
        self.blender_pick = QComboBox()
        self.blender_pick.setToolTip('Which installed Blender the app uses. If a render fails, the app '
                                     'tries again by itself with the next installed version.')
        vrow.addWidget(self.blender_pick, 1)
        el.addLayout(vrow)
        self.blender_label = QLabel()
        self.blender_label.setWordWrap(True)
        el.addWidget(self.blender_label)
        row = QHBoxLayout()
        b = QPushButton('Find blender.exe…')
        b.clicked.connect(self._browse_blender)
        t = QPushButton('Test')
        t.clicked.connect(self._test_blender)
        row.addWidget(b)
        row.addWidget(t)
        el.addLayout(row)
        self.parallel = QCheckBox('Render with 2 Blenders at once (faster)')
        self.parallel.setToolTip('Each Blender renders half of the video at the same time, so the graphics card '
                                 'is kept busy. Turn off if your computer runs out of memory.')
        self.parallel.setChecked(self.settings.value('parallel', 'true') == 'true')
        self.parallel.toggled.connect(lambda on: self.settings.setValue('parallel', 'true' if on else 'false'))
        el.addWidget(self.parallel)
        sv.addWidget(eng)
        upd = QGroupBox('Updates')
        ul = QVBoxLayout(upd)
        row = QHBoxLayout()
        u = QPushButton('Check for updates')
        u.clicked.connect(lambda: self._check_updates(quiet=False))
        row.addWidget(u)
        self.auto_update = QCheckBox('Check at startup')
        self.auto_update.setChecked(self.settings.value('auto_update', 'true') == 'true')
        self.auto_update.toggled.connect(lambda on: self.settings.setValue('auto_update', 'true' if on else 'false'))
        row.addWidget(self.auto_update)
        ul.addLayout(row)
        ul.addWidget(QLabel(f'Version {APP_VERSION}'))
        sv.addWidget(upd)
        src = QGroupBox('Sources')
        srl = QVBoxLayout(src)
        credits = QLabel(SOURCES_HTML)
        credits.setWordWrap(True)
        credits.setOpenExternalLinks(True)
        credits.setTextInteractionFlags(Qt.TextBrowserInteraction)
        srl.addWidget(credits)
        sv.addWidget(src)
        sv.addStretch(1)
        self.side = QStackedWidget()
        self.side.addWidget(tabs)
        settings_panel = self._panel()
        v = QVBoxLayout(settings_panel)
        v.setContentsMargins(4, 4, 4, 4)
        v.addWidget(self._scrolled(st))
        self.side.addWidget(settings_panel)
        self.side.setMinimumWidth(360)
        root.addWidget(self.side)
        root.setSizes([290, 900, 370])
        root.setStretchFactor(1, 1)

        for w in (self.turn_s, self.pause_s, self.start_s, self.end_s, self.open_s):
            w.valueChanged.connect(self._update_summary)

    # ---------------------------------------------------------------- the Scene tab
    def _scene_row(self, key, name, body, eye=False):
        """One thing in the shot: a row to select it (its settings show below) and, when it can be
        hidden, an eye. Returns the eye (a tick box), or None."""
        b = QPushButton(name)
        b.setObjectName('object')
        b.setCheckable(True)
        self.scene_group.addButton(b)
        b.toggled.connect(body.setVisible)
        body.setVisible(False)
        self.scene_rows[key] = b
        self.scene_list.addWidget(b)
        if not eye:
            return None
        box = QCheckBox()
        box.setObjectName('eye')
        box.setAccessibleName(f'Show the {name.lower()}')
        row = QHBoxLayout(b)
        row.setContentsMargins(0, 0, 8, 0)
        row.addStretch(1)
        row.addWidget(box)
        return box

    def _build_scene(self):
        """What is in the shot. Something new (a pen...) is one more _scene_row with its settings."""
        page = QWidget()
        sv = QVBoxLayout(page)
        self.scene_list = QVBoxLayout()
        self.scene_list.setSpacing(2)
        sv.addLayout(self.scene_list)
        self.scene_rows = {}
        self.scene_group = QButtonGroup(self)          # one selected at a time
        self.hand_note = QLabel('The cinematic opening has no hands. Choose "Standard cover lift" under '
                                'Animation, "How the pages move", to use them.')
        self.hand_note.setObjectName('hint')
        self.hand_note.setWordWrap(True)
        self.hand_note.setVisible(False)
        sv.addWidget(self.hand_note)

        # the book
        book_w = QGroupBox('Book position')
        xf = QFormLayout(book_w)
        self._scene_row('book', 'Book', book_w)
        sv.addWidget(book_w)

        def num(lo, hi, val, step):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setSingleStep(step)
            s.setDecimals(2)
            s.setValue(val)
            s.setMinimumWidth(56)
            s.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)   # type or scroll the wheel
            s.valueChanged.connect(self._schedule_live)
            return s

        row = QHBoxLayout()
        self.pos_x, self.pos_y, self.pos_z = num(-3, 3, 0, 0.1), num(-3, 3, 0, 0.1), num(-3, 3, 0, 0.1)
        for w in (self.pos_x, self.pos_y, self.pos_z):
            row.addWidget(w)
        xf.addRow('Move X / Y / Z', row)
        row = QHBoxLayout()
        self.rot_x, self.rot_y, self.rot_z = num(-180, 180, 0, 5), num(-180, 180, 0, 5), num(-180, 180, 0, 5)
        for w in (self.rot_x, self.rot_y, self.rot_z):
            row.addWidget(w)
        xf.addRow('Rotate X / Y / Z (°)', row)
        row = QHBoxLayout()
        self.scl_x, self.scl_y, self.scl_z = num(0.1, 5, 1, 0.1), num(0.1, 5, 1, 0.1), num(0.1, 5, 1, 0.1)
        for w in (self.scl_x, self.scl_y, self.scl_z):
            row.addWidget(w)
        xf.addRow('Scale X / Y / Z', row)
        b = QPushButton('Reset book position')
        b.clicked.connect(self._reset_transform)
        xf.addRow(b)

        # the hands
        right_w, left_w, look_w = QGroupBox('Right hand'), QGroupBox('Left hand'), QGroupBox('Look of both hands')
        note = QLabel('Turns the pages. Click the eye to show or hide it.')
        note.setObjectName('hint')
        note.setWordWrap(True)
        QVBoxLayout(right_w).addWidget(note)
        fl, fh = QFormLayout(left_w), QFormLayout(look_w)
        note = QLabel('Holds the book while the right hand turns the pages, so it needs the right hand.')
        note.setObjectName('hint')
        note.setWordWrap(True)
        fl.addRow(note)
        self.hand_turns = self._scene_row('right', 'Right hand', right_w, eye=True)
        self.hand_turns.setToolTip('A right hand reaches in, pinches each page by its edge and turns it.\n'
                                   'It shows in the live view a few seconds after you tick it (Blender works\n'
                                   'out its movement in the background), in "Render a still" and in the video.')
        self.hand_left = self._scene_row('left', 'Left hand', left_w, eye=True)
        self.hand_left.setChecked(True)
        self.hand_left.setToolTip('Like Arthur Morgan: the left hand steadies the closed book, moves out of the\n'
                                  'cover\'s way while it opens, then holds the open book by its bottom-left corner.')
        self.hand_left.setEnabled(False)
        self.hand_turns.toggled.connect(self.hand_left.setEnabled)
        self.hand_left_style = QComboBox()
        self.hand_left_style.addItem('On the book (holds its corner)', 'on')
        self.hand_left_style.addItem('Under the book (holds it up, like Arthur)', 'under')
        self.hand_left_style.setToolTip('On the book: the book lies on a table and the left hand holds it by the corner.\n'
                                        'Under the book: the left hand holds the book up from beneath, palm up, like\n'
                                        'Arthur Morgan reading his journal (no table under it).')
        self.hand_left_style.setEnabled(False)
        fl.addRow('Holds the book', self.hand_left_style)
        self.hand_size = QSpinBox()
        self.hand_size.setRange(60, 140)
        self.hand_size.setSingleStep(5)
        self.hand_size.setValue(100)
        self.hand_size.setSuffix(' %')
        self.hand_size.setToolTip('The hands\' size: 100 % is a real man\'s hand next to the book at its real size')
        self.hand_size.setEnabled(False)
        fh.addRow('Size', self.hand_size)

        def _left_style_on(_=None):
            self.hand_left_style.setEnabled(self.hand_turns.isChecked() and self.hand_left.isChecked())
        self.hand_turns.toggled.connect(_left_style_on)
        self.hand_left.toggled.connect(_left_style_on)
        self.hand_turns.toggled.connect(self.hand_size.setEnabled)
        for sig in (self.hand_turns.toggled, self.hand_left.toggled, self.hand_left_style.currentIndexChanged,
                    self.hand_size.valueChanged):
            sig.connect(self._schedule_live)
        # the hand's look, swappable like the book's pictures
        self.hand_skin = QComboBox()
        self.hand_skin.addItem('Bare hand (from the photos)', '')
        self.hand_skin.addItem('Leather glove (the cover\'s leather)', 'book-leather')
        self.hand_skin.addItem('From a picture…', 'pick')
        self.hand_skin.setToolTip('What the hand looks like: bare skin, a leather glove like the book\'s cover,\n'
                                  'or any picture of leather, fabric or skin wrapped over the hand')
        self.hand_skin.activated.connect(lambda _i: self._hand_pick(self.hand_skin, 'Hand skin'))
        self.hand_skin.currentIndexChanged.connect(self._schedule_live)
        fh.addRow('Skin', self.hand_skin)
        self.hand_sleeve = QComboBox()
        self.hand_sleeve.addItem('Brown suede', '')
        self.hand_sleeve.addItem('From a picture…', 'pick')
        self.hand_sleeve.setToolTip('The sleeve: brown suede, or any picture of a fabric (repeated over the sleeve)')
        self.hand_sleeve.activated.connect(lambda _i: self._hand_pick(self.hand_sleeve, 'Sleeve'))
        self.hand_sleeve.currentIndexChanged.connect(self._schedule_live)
        fh.addRow('Sleeve', self.hand_sleeve)
        for w in (self.hand_skin, self.hand_sleeve):
            w.setEnabled(False)
            self.hand_turns.toggled.connect(w.setEnabled)
        self.hand_turns.toggled.connect(self._update_opening_controls)
        self.hand_left.toggled.connect(self._update_opening_controls)
        look_w.setVisible(False)
        for key in ('right', 'left'):
            self.scene_rows[key].toggled.connect(lambda _=False: look_w.setVisible(
                self.scene_rows['right'].isChecked() or self.scene_rows['left'].isChecked()))
        for w in (right_w, left_w, look_w):
            sv.addWidget(w)
        sv.addStretch(1)
        self.scene_rows['book'].setChecked(True)
        return page

    @staticmethod
    def _panel():
        """A rounded panel on the darker window, like StrokeScribe's side panels."""
        w = QWidget()
        w.setObjectName('panel')
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        return w

    def _scrolled(self, widget):
        for c in widget.findChildren(QComboBox):         # a long choice must not push the panel off the window
            c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            c.setMinimumContentsLength(8)
        s = QScrollArea()
        s.setWidgetResizable(True)
        s.setFrameShape(QScrollArea.Shape.NoFrame)
        s.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        s.setWidget(widget)
        return s

    def _cinematic_opening(self):
        return self.opening_style.currentData() == 'cinematic'

    def _update_opening_controls(self, *_):
        standard = not self._cinematic_opening()
        hands = standard and self.hand_turns.isChecked()
        self.turn_style.setEnabled(standard)
        self.hand_turns.setEnabled(standard)
        for widget in (self.hand_left, self.hand_size, self.hand_skin, self.hand_sleeve):
            widget.setEnabled(hands)
        self.hand_left_style.setEnabled(hands and self.hand_left.isChecked())
        self.hand_note.setVisible(not standard)

    def _update_engine_ui(self, *_):
        """Hide controls the chosen book does not use, so only what matters is on screen."""
        if not hasattr(self, 'page_framing') or not self.books:
            return
        journal = self._book().get('engine') == 'journal'
        self.page_framing.setVisible(not journal)     # journal pages are always full-page images
        self.blend_row.setVisible(not journal)
        self.curl.setVisible(not journal)              # the journal has its own natural page bend
        self.curl_label.setVisible(not journal)

    def _straighten(self):
        """A level, square-on picture: no sideways lean or walk-around, no book rotation."""
        self.roll.setValue(0)
        self.turn.setValue(0)
        self.shift_x.setValue(0)
        for w in (self.rot_x, self.rot_y, self.rot_z):
            w.setValue(0)
        self.status.setText('Straightened: the book faces you squarely with no lean. '
                            'Use "Look from above" to change the angle.')

    def _fill_blank(self):
        """Add blank pages until the list has every page of the book (2 per sheet)."""
        target = self.page_count.value() * 2
        added = 0
        while self.pages.count() < target:
            self._add_page_item(None)
            added += 1
        self._pages_changed()
        self.status.setText(f'Added {added} blank page(s): all {target} pages now turn.' if added
                            else 'Every page of the book already has a page in the list.')

    def _hand_pick(self, combo, what):
        """'From a picture…' in a hand-look list: choose the picture and show it in the list."""
        if combo.currentData() != 'pick':
            return
        path, _ = QFileDialog.getOpenFileName(self, f'{what}: choose a picture', self.settings.value('img_dir', ''),
                                              'Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        if not path:
            combo.setCurrentIndex(0)
            return
        self._hand_set(combo, path)

    @staticmethod
    def _hand_set(combo, value):
        """Select a hand-look value; a picture path gets its own entry (named after the file)."""
        i = combo.findData(value or '')
        if i < 0:
            combo.insertItem(combo.count() - 1, Path(value).name, value)
            i = combo.findData(value)
        combo.setCurrentIndex(i)

    def _clear_pages(self):
        if self.pages.count() and QMessageBox.question(
                self, APP_NAME, 'Remove all pages from the list?') == QMessageBox.StandardButton.Yes:
            self.pages.clear()
            self._pages_changed()

    def _combo(self, mapping):
        c = QComboBox()
        c.addItems(list(mapping))
        return c

    def _with_value(self, sl, unit):
        """A camera slider with its number beside it (kept right by _camera_changed)."""
        row = QHBoxLayout()
        num = QLabel(f'{sl.value()}{unit}')
        self._cam_numbers.append((num, sl, unit))
        num.setFixedWidth(46)
        num.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(sl, 1)
        row.addWidget(num)
        return row

    def _slider(self, lo, hi, val):
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        return s

    def _spin(self, lo, hi, val):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(0.1)
        s.setDecimals(1)
        s.setValue(val)
        return s

    # ---------------------------------------------------------------- books
    def _reload_books(self, select_folder=''):
        self.books = templates.list_books()
        self.book_combo.blockSignals(True)
        self.book_combo.clear()
        index = 0
        for i, b in enumerate(self.books):
            self.book_combo.addItem(b['name'])
            if select_folder and b.get('folder') == select_folder:
                index = i
        self.book_combo.setCurrentIndex(index)
        self.book_combo.blockSignals(False)
        self._pages_fit = self.books[index].get('folder')       # the book the pages were last fitted to
        # new projects follow the selected template's own sheet count
        try:
            self.page_count.setValue(int(self.books[index].get('page_count') or 20))
        except Exception:
            pass

    def _template_chosen(self, index):
        """Picking a template by hand also takes its own sheet count (a journal is 10 sheets)."""
        if 0 <= index < len(self.books) and self.books[index].get('page_count'):
            self.page_count.setValue(int(self.books[index]['page_count']))
        if 0 <= index < len(self.books) and self.books[index].get('folder') != self._pages_fit:
            self._refit_pages()
            self._pages_changed()

    def _book(self):
        i = self.book_combo.currentIndex()
        return self.books[i] if 0 <= i < len(self.books) else self.books[0]

    def _edit_book(self):
        if self._book().get('engine') == 'journal':
            try:
                preview = (self._content_images(), self._values())
            except Exception:  # no pages yet or a broken setting: compare is just not offered
                preview = None
            old_aspect = float(self._book().get('page_aspect', 1.4318))
            dlg = JournalDialog(self._book(), self, preview=preview)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)    # a few seconds of work: show it
                try:
                    reshaped = dlg.shape_changed()
                    self._busy_show('Changing the book size...' if reshaped else 'Saving the book design...')
                    saved = templates.save(dlg.result_book(), None, dlg.new_images)
                    self._busy_tick()
                    self._reload_books(saved['folder'])
                    self._busy_tick()
                    if reshaped:
                        self._refit_pages()
                        self._rescale_pictures(old_aspect, float(self._book().get('page_aspect', old_aspect)))
                    self._pages_changed()
                    self._busy_tick()
                    self._refresh_live()          # show the new images right away
                finally:
                    self._busy_hide()
                    QApplication.restoreOverrideCursor()
                self.status.setText(f'Saved book "{saved["name"]}". The live view shows the new design.')
            return
        dlg = BookDialog(self._book(), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            saved = templates.save(dlg.result_book(), dlg.new_image, dlg.art_images)
            self._reload_books(saved['folder'])
            self.status.setText(f'Saved book "{saved["name"]}". Open "Test" and choose "Render a still" to see it.')

    def _busy_show(self, text):
        """A small note in the middle of the window while the app works for a few seconds. The work
        runs right here, so the note is repainted (with the time so far) at each step."""
        if getattr(self, '_busy_note', None) is None:
            self._busy_note = QLabel(self)
            self._busy_note.setObjectName('busy')
            self._busy_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._busy_text, self._busy_t0 = text, time.monotonic()
        self._busy_note.show()
        self._busy_note.raise_()
        self._busy_tick()

    def _busy_tick(self):
        b = getattr(self, '_busy_note', None)
        if b is None or b.isHidden():
            return
        b.setText(f'{self._busy_text}\n{time.monotonic() - self._busy_t0:.1f} s')
        b.adjustSize()
        b.resize(max(b.width(), 280), b.height())
        b.move((self.width() - b.width()) // 2, (self.height() - b.height()) // 2)
        b.raise_()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def _busy_hide(self):
        if getattr(self, '_busy_note', None) is not None:
            self._busy_note.hide()

    def _rescale_pictures(self, old_aspect, new_aspect):
        """Pictures and text on the pages follow a new page shape. Their place is kept as a share of
        the page; their size follows the page's height (shorter page = smaller pictures, taller =
        bigger), never wider than the page, so they keep their proportions and still fit."""
        r = new_aspect / max(1e-6, old_aspect)
        if abs(r - 1.0) < 1e-3:
            return
        for i in range(self.pages.count()):
            layers = self.pages.item(i).data(self.LAYERS_ROLE) or []
            if not layers:
                continue
            out = []
            for l in layers:
                l = dict(l)
                if l.get('fill'):            # placed again for the new shape by _page_layers
                    out.append(l)
                    continue
                w = float(l.get('w', 0.6))
                limit = 0.98 if l.get('spread') else 0.95
                l['w'] = round(w * r if r < 1 else min(w * r, max(w, limit)), 4)
                out.append(l)
            self.pages.item(i).setData(self.LAYERS_ROLE, out)

    def _copy_book(self):
        name, ok = QInputDialog.getText(self, 'Make a copy', 'Name for the new book:',
                                        text=self._book()['name'] + ' copy')
        if ok and name.strip():
            copy = templates.duplicate(self._book(), name.strip())
            self._reload_books(copy['folder'])
            self._edit_book()

    def _open_books_folder(self):
        self._open_output(paths.books_dir())

    # ---------------------------------------------------------------- pages
    TEXT_ROLE = Qt.ItemDataRole.UserRole + 1
    FIT_ROLE = Qt.ItemDataRole.UserRole + 2
    LAYERS_ROLE = Qt.ItemDataRole.UserRole + 3
    CROP_ROLE = Qt.ItemDataRole.UserRole + 4       # which part of a full-page picture shows (image_fit.CROP)

    def _page_layers(self, i):
        """The page's pictures, those that fill the page or spread placed for the book's shape now."""
        import page_layers
        layers = list(self.pages.item(i).data(self.LAYERS_ROLE) or [])
        if not any(l.get('fill') for l in layers):
            return layers
        w, h = self._page_size()
        return [page_layers.refill(l, page_layers.picture_size(l['image']), (2 * w if l.get('spread') else w, h))
                if l.get('fill') else l for l in layers]

    def _cropped_sides(self, sides):
        """The sides with every full-page picture cropped, from its original, to this book's page."""
        size = self._page_size()
        return [dict(s, image=image_fit.cropped(s['image'], size, s['crop']))
                if isinstance(s, dict) and s.get('image') and s.get('crop') else s for s in sides]

    def _page_size(self):
        """Pixel size of one page of the current book (what page pictures are made at)."""
        book = self._book() if self.books else {}
        need = required_size(book, 'page') if book else None
        if need:
            return need
        return (982, round(982 * float(book.get('page_aspect', 1.4318))))

    def _page_content(self):
        """Content sides in reading order: None (blank), or a {'kind': 'image'|'text', ...} dict."""
        out = []
        for i in range(self.pages.count()):
            item = self.pages.item(i)
            path = picture_store.keep(item.data(Qt.ItemDataRole.UserRole) or None)
            text = item.data(self.TEXT_ROLE) or None
            layers = picture_store.keep_layers(self._page_layers(i))
            if text:
                side = {'kind': 'text', 'text': text}
            elif path:
                side = {'kind': 'image', 'image': path}
                if item.data(self.CROP_ROLE):
                    side['crop'] = dict(item.data(self.CROP_ROLE))
            else:
                side = {'kind': 'blank'} if layers else None
            if layers:
                side['layers'] = layers
            out.append(side)
        return out

    def _content_images(self):
        """Rasterise text sides to PNGs and return plain image paths for the renderers."""
        from page_text import sides_to_images
        sides = self._page_content()
        images = sides_to_images(self._cropped_sides(sides), paths.cache_dir('pages'),
                                 float(self._book().get('page_aspect', 1.4)))
        return self._with_layers(sides, images)

    def _with_layers(self, sides, images):
        """Flatten each side's pictures (with Ink on the page) onto its page image."""
        import page_layers
        size = self._page_size()
        out = list(images)
        spreads = []
        for i, side in enumerate(sides):
            own, spread = page_layers.split(side.get('layers') if isinstance(side, dict) else None)
            if own:
                try:
                    out[i] = page_layers.compose_to_file(images[i], own, size, paths.cache_dir('pages'))
                except Exception as exc:  # a missing or broken picture must not stop the preview
                    self.status.setText(f'Page {i + 1}: a picture could not be used ({exc}).')
            if spread and i % 2 == 1 and i + 1 < len(out):      # left page i + right page i + 1
                spreads.append((i, spread))
        for i, spread in spreads:      # pictures across a spread go on top of each page's own pictures
            try:
                out[i], out[i + 1] = page_layers.compose_spread_to_files(out[i], out[i + 1], spread, size,
                                                                         paths.cache_dir('pages'))
            except Exception as exc:
                self.status.setText(f'Pages {i + 1}-{i + 2}: a picture could not be used ({exc}).')
        return out

    def _edit_layers(self):
        """Open the picture window on the open spread of the selected page."""
        from layer_dialog import PicturesDialog
        from page_text import sides_to_images
        import page_layers
        if self.pages.count() == 0:
            self._add_blank()
        row = max(0, self.pages.currentRow())
        book = self._book()
        sides = self._cropped_sides(self._page_content())
        bases = sides_to_images([dict(sd, layers=None) if isinstance(sd, dict) else sd for sd in sides],
                                paths.cache_dir('pages'), float(book.get('page_aspect', 1.4)))
        app = self

        class BookPages:
            page_size = self._page_size()
            page_cm = float((book.get('page_size_cm') or [15.0])[0])

            @staticmethod
            def count():
                return app.pages.count()

            @staticmethod
            def paper(r):
                field = 'paper_odd_image' if r % 2 == 0 else 'paper_even_image'
                return templates._texture_path(book, book.get(field) or book.get('paper_image'))

            @staticmethod
            def base(r):
                return bases[r] if r < len(bases) else None

            @staticmethod
            def layers(r):
                return app._page_layers(r)

        dlg = PicturesDialog(BookPages, row, self, self.settings.value('img_dir', ''),
                             float(self.settings.value('picture_margin', 0.08)))
        if dlg.exec() == QDialog.DialogCode.Accepted:
            for r, layers in dlg.result().items():
                if r < self.pages.count():
                    self.pages.item(r).setData(self.LAYERS_ROLE, [dict(l) for l in layers])
            self.settings.setValue('img_dir', dlg.start_dir)
            self.settings.setValue('picture_margin', dlg.margin_value())
            self._pages_changed()
            self._refresh_live()

    def _page_fits(self):
        """Per-side artwork framing: a dict per page side, or None for the default fit."""
        return [self.pages.item(i).data(self.FIT_ROLE) or None for i in range(self.pages.count())]

    def _load_page_fit(self, row):
        if row is None or row < 0 or row >= self.pages.count():
            return
        f = self.pages.item(row).data(self.FIT_ROLE) or {}
        self._fit_loading = True
        self.p_fit.setCurrentText({'fit': 'Fit', 'fill': 'Fill', 'stretch': 'Stretch'}.get(f.get('mode', 'fit'), 'Fit'))
        self.p_scale.setValue(float(f.get('scale', 1.0)))
        self.p_x.setValue(float(f.get('x', 0.0)))
        self.p_y.setValue(float(f.get('y', 0.0)))
        self._fit_loading = False

    def _apply_page_fit(self, *_):
        if getattr(self, '_fit_loading', False):
            return
        row = self.pages.currentRow()
        if row < 0:
            return
        self.pages.item(row).setData(self.FIT_ROLE, {
            'mode': {'Fit': 'fit', 'Fill': 'fill', 'Stretch': 'stretch'}[self.p_fit.currentText()],
            'scale': round(self.p_scale.value(), 3),
            'x': round(self.p_x.value(), 3),
            'y': round(self.p_y.value(), 3)})
        self._refresh_live()

    def _page_paths(self):
        return [self.pages.item(i).data(Qt.ItemDataRole.UserRole) or None for i in range(self.pages.count())]

    def _add_page_item(self, path, text='', layers=None, at=None, crop=None):
        if path:
            item = QListWidgetItem(QIcon(QPixmap(path).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                                              Qt.TransformationMode.SmoothTransformation)), '')
        else:
            item = QListWidgetItem('')
        item.setData(Qt.ItemDataRole.UserRole, path or '')
        item.setData(self.TEXT_ROLE, text or '')
        item.setData(self.FIT_ROLE, {'mode': 'fit', 'scale': 1.0, 'x': 0.0, 'y': 0.0})
        item.setData(self.LAYERS_ROLE, list(layers or []))
        item.setData(self.CROP_ROLE, dict(crop) if crop else None)
        if at is None or at >= self.pages.count():
            self.pages.addItem(item)
        else:
            self.pages.insertItem(max(0, at), item)

    def _refit_pages(self):
        """Another page shape: a full-page picture from before crops were kept gets one now, if it no
        longer has the page's size. (Those with a crop follow the book by themselves.)"""
        need = required_size(self._book(), 'page')
        self._pages_fit = self._book().get('folder')
        for i in range(self.pages.count() if need else 0):
            item = self.pages.item(i)
            path = item.data(Qt.ItemDataRole.UserRole)
            if path and not item.data(self.CROP_ROLE) and image_fit.size_of(path) not in (None, need):
                item.setData(self.CROP_ROLE, dict(image_fit.CROP))

    def _adjust_page(self, r):
        """Choose which part of a full-page picture shows."""
        item = self.pages.item(r)
        dlg = ImageFitDialog(item.data(Qt.ItemDataRole.UserRole), self._page_size(), f'page {r + 1}', self,
                             crop=item.data(self.CROP_ROLE))
        if dlg.exec() == QDialog.DialogCode.Accepted:
            item.setData(self.CROP_ROLE, dlg.crop)
            self._pages_changed()
            self._refresh_live()

    def _add_images(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Choose page images', self.settings.value('img_dir', ''),
                                                'Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        book = self._book() if self.books else {}
        need = required_size(book, 'page') if book else None
        bad = [p for p in files if image_fit.size_of(p) is None]
        for path in files:
            if path not in bad:                                  # each on the next empty page, cropped to it
                self._add_page_item(path, at=self._next_slot(), crop=image_fit.CROP if need else None)
        if files:
            self.settings.setValue('img_dir', str(Path(files[0]).parent))
        self._pages_changed()
        if bad:
            self.status.setText('Could not be opened as a picture: ' + ', '.join(Path(p).name for p in bad))
        elif files and need:
            self.status.setText('The pictures are cropped to the page. Right-click the pages to move or zoom one.')

    def _add_blank(self):
        """One more sheet of paper: two blank pages at the end of the book."""
        self.page_count.setValue(self.page_count.value() + 1)
        self.status.setText(f'Added 2 blank pages: the book now has {self.pages.count()} pages.')

    def _add_text(self):
        """A page of text, on the next empty page (StrokeScribe's fonts)."""
        import fonts
        import page_layers
        from text_dialog import TextDialog
        book = self._book()
        at = self._next_slot()
        field = 'paper_odd_image' if at % 2 == 0 else 'paper_even_image'
        paper = templates._texture_path(book, book.get(field) or book.get('paper_image'))
        pw, ph = self._page_size()
        dlg = TextDialog(None, paper, pw, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        t = dlg.result_text()
        img = fonts.text_image_file(t, pw, paths.cache_dir('text'), float((book.get('page_size_cm') or [15.0])[0]))
        iw, ih = page_layers.picture_size(img)
        margin = float(self.settings.value('picture_margin', 0.08))
        placed_h = float(t['width']) * pw * ih / max(1, iw)
        layer = page_layers.new_layer(img, ink_on=False, ink_edges='No fading', text=t, w=float(t['width']), x=0.5,
                                      y=min(0.5, (margin * pw + placed_h / 2) / ph))
        if at < self.pages.count() and self._page_is_blank(at):
            self.pages.item(at).setData(self.LAYERS_ROLE, [layer])
        else:
            self._add_page_item(None, layers=[layer], at=at)
        self._pages_changed()
        self.status.setText(f'Text put on page {at + 1}. Double-click the pages to move it or change it.')

    # ------------------------------------------------------------------ pages as open spreads
    def _page_is_blank(self, i):
        item = self.pages.item(i)
        return not (item.data(Qt.ItemDataRole.UserRole) or item.data(self.TEXT_ROLE)
                    or item.data(self.LAYERS_ROLE))

    def _next_slot(self):
        """Where new pages go: right after the last page that has something on it."""
        last = -1
        for i in range(self.pages.count()):
            if not self._page_is_blank(i):
                last = i
        return last + 1

    def _sync_page_count(self):
        """The book always has every page of its sheets (2 per sheet): blank pages fill the end,
        and the book grows when more pages are added than it has."""
        if getattr(self, '_syncing', False) or not hasattr(self, 'page_count'):
            return
        self._syncing = True
        try:
            target = self.page_count.value() * 2
            n = self.pages.count()
            while n > target and self._page_is_blank(n - 1):
                self.pages.takeItem(n - 1)
                n -= 1
            if n > target:
                self.page_count.blockSignals(True)
                self.page_count.setValue((n + 1) // 2)
                self.page_count.blockSignals(False)
                target = self.page_count.value() * 2
            while n < target:
                self._add_page_item(None)
                n += 1
        finally:
            self._syncing = False

    def _spread_rows(self, s):
        n = self.pages.count()
        if s == 0:
            return (None, 0 if n else None)
        return (2 * s - 1 if 2 * s - 1 < n else None, 2 * s if 2 * s < n else None)

    def _spread_selected(self, s):
        left, right = self._spread_rows(max(0, s))
        row = right if right is not None else left
        if row is not None:
            self.pages.setCurrentRow(row)

    def _describe_page(self, i):
        item = self.pages.item(i)
        layers = item.data(self.LAYERS_ROLE) or []
        bits = []
        if item.data(self.TEXT_ROLE):
            bits.append('text')
        if item.data(Qt.ItemDataRole.UserRole):
            bits.append('full-page picture')
        texts = sum(1 for l in layers if l.get('text') and not l.get('spread'))
        pics = sum(1 for l in layers if not l.get('text') and not l.get('spread'))
        if texts:
            bits.append('text' if texts == 1 else f'{texts} texts')
        if pics:
            bits.append('1 picture' if pics == 1 else f'{pics} pictures')
        return ', '.join(bits) or 'blank'

    THUMB = (216, 146)              # size of an open spread's picture in the pages list

    def _spread_thumb(self, s, images, book):
        """Small picture of an open spread: both pages with what is on them."""
        # twice as sharp for scaled screens; very long books keep smaller pictures, to save memory
        n = self.pages.count() // 2
        k = 2 if n <= 60 else 1
        W, H = (self.THUMB[0] * k, self.THUMB[1] * k) if n <= 300 else (136, 92)
        pix = QPixmap(W, H)
        pix.fill(QColor('#24242a'))
        aspect = float(book.get('page_aspect', 1.43))
        ph = H - 8
        pw = min(int(ph / aspect), (W - 10) // 2)
        ph = int(pw * aspect)
        x0, y0 = (W - 2 * pw - 2) // 2, (H - ph) // 2
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        left, right = self._spread_rows(s)
        cache = self.__dict__.setdefault('_thumb_cache', {})

        def img(path):
            if not path or not Path(path).exists():
                return None
            key = (str(path), Path(path).stat().st_mtime_ns, pw, ph)
            if key not in cache:
                if len(cache) > 400:
                    cache.clear()
                q = QPixmap(str(path))
                cache[key] = None if q.isNull() else q.scaled(pw, ph, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                              Qt.TransformationMode.SmoothTransformation)
            return cache[key]
        for k, row in enumerate((left, right)):
            x = x0 + k * (pw + 2)
            if row is None:
                field = 'front_interior_image' if s == 0 else 'back_interior_image'
                cover = img(templates._texture_path(book, book.get(field)))
                if cover is not None:
                    p.drawPixmap(x, y0, cover)
                else:
                    p.fillRect(x, y0, pw, ph, QColor('#5a3018'))
                continue
            field = 'paper_odd_image' if row % 2 == 0 else 'paper_even_image'
            paper = img(templates._texture_path(book, book.get(field) or book.get('paper_image')))
            if paper is not None:
                p.drawPixmap(x, y0, paper)
            else:
                p.fillRect(x, y0, pw, ph, QColor('#e8dcc4'))
            content = img(images[row]) if row < len(images) else None
            if content is not None:
                p.drawPixmap(x, y0, content)
        p.end()
        if n <= 300:
            pix.setDevicePixelRatio(k)
        icon = QIcon(pix)
        icon.addPixmap(pix, QIcon.Mode.Selected)      # the selected pages keep their own colours
        return icon

    def _show_cover(self, book):
        """The chosen book's front cover, beside its name."""
        size = self.cover_thumb.size()
        k = self.devicePixelRatioF()
        path = templates._texture_path(book, book.get('front_exterior_image'))
        pix = QPixmap(path) if path else QPixmap()
        if pix.isNull():
            pix = QPixmap(size)
            pix.fill(QColor('#5a3018'))
        else:
            pix = pix.scaled(size * k, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            pix.setDevicePixelRatio(k)
        self.cover_thumb.setPixmap(pix)

    def _rebuild_spreads(self):
        if not hasattr(self, 'spreads') or not self.books:
            return
        book = self._book()
        self._show_cover(book)
        try:
            images = self._content_images()
        except Exception:  # a broken picture must not empty the list
            images = [None] * self.pages.count()
        cur = max(0, self.spreads.currentRow())
        n = self.pages.count()
        count = 1 + n // 2 if n else 0
        self.spreads.blockSignals(True)
        self.spreads.clear()
        for s in range(count):
            left, right = self._spread_rows(s)
            if s == 0:
                title = 'Inside cover  ·  page 1'
                what = self._describe_page(0)
            elif right is None:
                title = f'Page {left + 1}  ·  back cover'
                what = self._describe_page(left)
            else:
                title = f'Pages {left + 1} – {right + 1}'
                across = any(l.get('spread') for l in (self.pages.item(left).data(self.LAYERS_ROLE) or []))
                a, b = self._describe_page(left), self._describe_page(right)
                what = ('picture across both pages' + ('' if (a, b) == ('blank', 'blank') else
                                                       f'  ·  {a}  |  {b}')) if across else f'{a}  |  {b}'
                if not across and a == b == 'blank':
                    what = 'blank'
            item = QListWidgetItem(self._spread_thumb(s, images, book), f'{title}\n{what}')
            item.setSizeHint(QSize(self.THUMB[0] + 18, self.THUMB[1] + 52))
            item.setToolTip(what)
            self.spreads.addItem(item)
        self.spreads.setCurrentRow(min(cur, count - 1))
        self.spreads.blockSignals(False)

    def _page_menu(self):
        menu = QMenu(self)
        left, right = self._spread_rows(max(0, self.spreads.currentRow()))
        rows = [r for r in (left, right) if r is not None]
        for r in rows:
            sub = menu.addMenu(f'Page {r + 1}  ({self._describe_page(r)})')
            a = sub.addAction('Move it one page earlier', lambda r=r: self._swap_pages(r, r - 1))
            a.setEnabled(r > 0)
            a = sub.addAction('Move it one page later', lambda r=r: self._swap_pages(r, r + 1))
            a.setEnabled(r + 1 < self.pages.count())
            if self.pages.item(r).data(Qt.ItemDataRole.UserRole) and required_size(self._book(), 'page'):
                sub.addAction('Move or zoom the picture…', lambda r=r: self._adjust_page(r))
            sub.addAction('Make it blank (keep the page)', lambda r=r: self._blank_page(r))
            sub.addAction('Remove it (the pages after it move up)', lambda r=r: self._remove_page_at(r))
        menu.addSeparator()
        menu.addAction('Make every page blank…', self._clear_pages)
        return menu

    def _swap_pages(self, a, b):
        if not (0 <= a < self.pages.count() and 0 <= b < self.pages.count()):
            return
        lo, hi = min(a, b), max(a, b)
        item = self.pages.takeItem(hi)
        self.pages.insertItem(lo, item)
        self._pages_changed()
        self.spreads.setCurrentRow(0 if b == 0 else (b + 1) // 2)

    def _blank_page(self, r):
        item = self.pages.item(r)
        for role in (Qt.ItemDataRole.UserRole, self.TEXT_ROLE):
            item.setData(role, '')
        item.setData(self.LAYERS_ROLE, [])
        item.setData(self.CROP_ROLE, None)
        item.setIcon(QIcon())
        self._pages_changed()

    def _remove_page_at(self, r):
        self.pages.takeItem(r)
        self._pages_changed()

    # ------------------------------------------------------------ copy, paste, undo for pages
    def _page_keys(self):
        """Ctrl+C / Ctrl+V / Delete work on the selected row of open pages (when the list has the
        focus); Ctrl+Z / Ctrl+Y undo and redo any change (camera, zoom, settings, pages) anywhere in the window. Text boxes keep
        their own copy, paste and undo while you type in them."""
        for seq, slot in ((QKeySequence.StandardKey.Copy, self._copy_spread),
                          (QKeySequence.StandardKey.Paste, self._paste_spread),
                          (QKeySequence.StandardKey.Delete, self._erase_spread),
                          (QKeySequence('Backspace'), self._erase_spread)):
            sc = QShortcut(seq, self.spreads)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)
        for seq, slot in ((QKeySequence.StandardKey.Undo, self._undo_pages),
                          (QKeySequence.StandardKey.Redo, self._redo_pages),
                          (QKeySequence('Ctrl+Shift+Z'), self._redo_pages)):
            sc = QShortcut(seq, self)
            sc.activated.connect(slot)
        # Space plays and pauses, anywhere in the window (text boxes still get their spaces)
        sc = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        sc.activated.connect(self._toggle_play)

    def _page_state(self, r):
        item = self.pages.item(r)
        return {'path': item.data(Qt.ItemDataRole.UserRole) or '', 'text': item.data(self.TEXT_ROLE) or '',
                'fit': copy.deepcopy(item.data(self.FIT_ROLE)), 'crop': copy.deepcopy(item.data(self.CROP_ROLE)),
                'layers': copy.deepcopy(item.data(self.LAYERS_ROLE) or [])}

    def _put_page_state(self, r, st):
        item = self.pages.item(r)
        item.setData(Qt.ItemDataRole.UserRole, st['path'])
        item.setData(self.TEXT_ROLE, st['text'])
        if st.get('fit') is not None:
            item.setData(self.FIT_ROLE, copy.deepcopy(st['fit']))
        item.setData(self.LAYERS_ROLE, copy.deepcopy(st['layers']))
        item.setData(self.CROP_ROLE, copy.deepcopy(st.get('crop')))
        item.setIcon(QIcon(QPixmap(st['path']).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
                     if st['path'] else QIcon())

    def _pages_snapshot(self):
        return (self.page_count.value(), [self._page_state(r) for r in range(self.pages.count())])

    # One undo history for the whole project: every slider, number, choice and tick box (camera,
    # zoom, timing, book...) and the pages. A slider drag or a burst of wheel steps is one step.
    def _setup_undo(self):
        from PySide6.QtWidgets import QAbstractSpinBox
        skip = {self.scrub, self.speed, self.loop, self.drag_pages, self.record, self.show_where,
                self.page_count}
        panel = getattr(self, 'timeline_panel', None)      # the timeline has its own undo
        widgets = []
        for w in self.findChildren(QWidget):
            if w in skip or (panel is not None and (w is panel or panel.isAncestorOf(w))):
                continue
            if isinstance(w, (QSlider, QCheckBox, QComboBox)) or (
                    isinstance(w, QAbstractSpinBox) and hasattr(w, 'value')):
                widgets.append(w)
        self._undo_widgets = widgets
        self._undo_timer = QTimer(self)
        self._undo_timer.setSingleShot(True)
        self._undo_timer.timeout.connect(self._commit_change)
        for w in widgets:
            sig = (w.toggled if isinstance(w, QCheckBox) else
                   w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged)
            sig.connect(self._note_change)
        self._reset_undo()

    @staticmethod
    def _widget_value(w):
        if isinstance(w, QCheckBox):
            return w.isChecked()
        if isinstance(w, QComboBox):
            return w.currentText()
        return w.value()

    @staticmethod
    def _set_widget_value(w, v):
        if isinstance(w, QCheckBox):
            w.setChecked(v)
        elif isinstance(w, QComboBox):
            i = w.findText(v)
            if i >= 0:
                w.setCurrentIndex(i)
        else:
            w.setValue(v)

    def _snapshot(self):
        # the timeline too (open/close blocks, turns...), so Ctrl+Z undoes those as well
        clips = json.dumps(self.edited_clips, sort_keys=True) if self.edited_clips else None
        return ([self._widget_value(w) for w in self._undo_widgets], self._pages_snapshot(),
                (bool(self._timeline_hand_edited), clips))

    def _reset_undo(self):
        """A fresh history (start, or a project was opened)."""
        if not hasattr(self, '_undo_widgets'):
            return
        self._undo_timer.stop()
        self._undo, self._redo = [], []
        self._undo_last = self._snapshot()

    def _note_change(self, *_):
        if hasattr(self, '_undo_timer') and not getattr(self, '_restoring', False):
            self._undo_timer.start(400)

    def _record_pages(self):
        self._note_change()

    def _commit_change(self):
        """The state before the change just made becomes one undo step."""
        if not hasattr(self, '_undo_widgets') or getattr(self, '_restoring', False):
            return
        self._undo_timer.stop()
        snap = self._snapshot()
        if snap != self._undo_last:
            self._undo.append(self._undo_last)
            del self._undo[:-100]
            self._redo = []
            self._undo_last = snap
            self._save_settings()              # kept for the next start right away

    def _restore_state(self, snap):
        values, pages, timeline = snap
        self._restoring = True
        try:
            for _ in range(2):                 # a second pass undoes a choice that moved other sliders
                for w, v in zip(self._undo_widgets, values):
                    if self._widget_value(w) != v:
                        self._set_widget_value(w, v)
            if self._pages_snapshot() != pages:
                count, states = pages
                self.page_count.blockSignals(True)
                self.page_count.setValue(count)
                self.page_count.blockSignals(False)
                self.pages.clear()
                for st in states:
                    self._add_page_item(None)
                    self._put_page_state(self.pages.count() - 1, st)
                self._pages_changed()
                self._refresh_live()
            hand, clips = timeline
            if (bool(self._timeline_hand_edited), json.dumps(self.edited_clips, sort_keys=True)
                    if self.edited_clips else None) != timeline:
                self._timeline_hand_edited = hand
                self.edited_clips = json.loads(clips) if clips else None
                if hand and self.edited_clips:
                    self.timeline_panel.set_clips([clip_from_dict(d) for d in self.edited_clips])
                else:
                    self._init_timeline()
                self._update_summary()
                self._refresh_live()
        finally:
            self._restoring = False
        self._undo_timer.stop()
        self._undo_last = self._snapshot()
        self._save_settings()                  # an undo is kept for the next start too

    def _undo_pages(self):
        if not hasattr(self, '_undo_widgets'):
            return
        self._commit_change()                  # a change still settling counts as done
        if not self._undo:
            self.status.setText('Nothing to undo.')
            return
        self._redo.append(self._undo_last)
        self._restore_state(self._undo.pop())
        self.status.setText(f'Undone ({len(self._undo)} more step(s) back). Ctrl+Y puts it back.')

    def _redo_pages(self):
        if not hasattr(self, '_undo_widgets'):
            return
        self._commit_change()
        if not self._redo:
            self.status.setText('Nothing to redo.')
            return
        self._undo.append(self._undo_last)
        self._restore_state(self._redo.pop())
        self.status.setText('Redone.')

    def _selected_rows(self):
        left, right = self._spread_rows(max(0, self.spreads.currentRow()))
        return left, right

    def _copy_spread(self):
        left, right = self._selected_rows()
        self._page_clip = {'left': self._page_state(left) if left is not None else None,
                           'right': self._page_state(right) if right is not None else None}
        self.status.setText('Copied these pages. Select another row and press Ctrl+V to paste them there.')

    def _paste_spread(self):
        clip = getattr(self, '_page_clip', None)
        if not clip:
            self.status.setText('Nothing copied yet: select a row of pages and press Ctrl+C first.')
            return
        left, right = self._selected_rows()
        done = 0
        for row, side, other in ((left, 'left', 'right'), (right, 'right', 'left')):
            st = clip[side] or (clip[other] if (left is None or right is None) else None)
            if row is not None and st is not None:
                self._put_page_state(row, st)
                done += 1
        if done:
            self._pages_changed()
            self._refresh_live()
            self.status.setText('Pasted. Ctrl+Z undoes it.')

    def _erase_spread(self):
        left, right = self._selected_rows()
        empty = {'path': '', 'text': '', 'fit': None, 'layers': []}
        for row in (left, right):
            if row is not None:
                self._put_page_state(row, empty)
        self._pages_changed()
        self._refresh_live()
        self.status.setText('Emptied these pages (they stay in the book). Ctrl+Z undoes it.')

    def _video_turns(self):
        """How many pages turn in the video: every page, or fewer if asked."""
        turns = layout_pages(self.pages.count())[0]
        if hasattr(self, 'turn_limit') and not getattr(self, '_turn_limit_all', True):
            return min(turns, self.turn_limit.value())
        return turns

    def _turns_changed(self, v):
        self._turn_limit_all = v >= self.turn_limit.maximum()
        if not getattr(self, '_syncing', False):
            self._update_summary()

    def _remove_page(self):
        row = self.pages.currentRow()
        if row >= 0:
            self._remove_page_at(row)

    def _move_page(self, step):
        row = self.pages.currentRow()
        new = row + step
        if row < 0 or not 0 <= new < self.pages.count():
            return
        item = self.pages.takeItem(row)
        self.pages.insertItem(new, item)
        self.pages.setCurrentRow(new)
        self._pages_changed()

    def _pages_changed(self, *_):
        self._sync_page_count()
        n = self.pages.count()
        turns = layout_pages(n)[0]
        self._syncing = True
        all_turns = getattr(self, '_turn_limit_all', True)
        self.turn_limit.setMaximum(max(turns, 0))
        if all_turns or self.turn_limit.value() > turns:
            self.turn_limit.setValue(turns)
        self._syncing = False
        self.turn_of.setText(f'of {turns}')
        filled = sum(1 for i in range(n) if not self._page_is_blank(i))
        self.page_summary.setText(f'{n} pages  ·  {self.page_count.value()} sheets  ·  '
                                  f'{filled} with something on them')
        need = required_size(self._book(), 'page') if self.books else None
        size = f' Full-page pictures are made {need[0]} × {need[1]} px.' if need else ''
        self.layout_hint.setText('Double-click two pages to put pictures or text on them.' + size)
        self.layout_hint.setToolTip('Right-click two pages to move or remove one of them.\n'
                                    'Ctrl+C / Ctrl+V copy and paste them, Delete empties them,\n'
                                    'Ctrl+Z / Ctrl+Y undo and redo any change.')
        self._rebuild_spreads()
        self._update_summary()
        self._record_pages()

    def _set_pages(self, pages):
        self.pages.clear()
        lost = []      # every picture that could not be found: {'row', 'old', 'layer' (or None), 'at'}
        for n, p in enumerate(pages):
            if p is None:
                self._add_page_item(None)
            elif isinstance(p, dict):
                layers = []
                for at, l in enumerate(p.get('layers') or []):
                    if Path(l.get('image', '')).exists():
                        layers.append(l)
                    else:
                        lost.append({'row': n, 'old': l.get('image', ''), 'layer': dict(l), 'at': at})
                image = p.get('image')
                if image and not Path(image).exists():
                    lost.append({'row': n, 'old': image, 'layer': None, 'at': 0})
                    image = None
                self._add_page_item(image, p.get('text', ''), layers, crop=p.get('crop'))
            elif not p or Path(p).exists():
                self._add_page_item(p)
            else:
                lost.append({'row': n, 'old': p, 'layer': None, 'at': 0})
                self._add_page_item(None)        # keep the page, so later pages stay where they were
        self._pages_changed()
        self._reset_undo()            # a newly opened project starts a fresh history
        self._lost_pictures = lost
        return len(lost)

    @staticmethod
    def _lost_lines(lost):
        lines = [f'page {x["row"] + 1}: {Path(x["old"]).name}' for x in lost]
        return '\n'.join(lines[:12]) + ('\n...' if len(lines) > 12 else '')

    def _tell_lost_pictures(self):
        """Say which pictures were not found, instead of dropping them quietly, and offer to look
        for them on this PC (owner request 2026-12-11)."""
        lost = getattr(self, '_lost_pictures', [])
        if not lost:
            return
        self._lost_pictures = []
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME,
                          'These pictures could not be found, so their pages are blank now:\n\n'
                          + self._lost_lines(lost) +
                          '\n\nThey were probably moved or renamed. MotionCraft can look for them by '
                          'their file name and put them back.', parent=self)
        search = box.addButton('Search this PC', QMessageBox.ButtonRole.AcceptRole)
        folder = box.addButton('Look in a folder...', QMessageBox.ButtonRole.ActionRole)
        box.addButton('Leave them blank', QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(search)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def clicked(button):
            if button is search:
                self._find_lost_pictures(lost, picture_finder.search_roots())
            elif button is folder:
                d = QFileDialog.getExistingDirectory(self, 'Where are the pictures now?',
                                                     self.settings.value('img_dir', ''))
                if d:
                    self._find_lost_pictures(lost, [d])
                else:
                    self._lost_pictures = lost
                    QTimer.singleShot(0, self._tell_lost_pictures)    # ask again
        box.buttonClicked.connect(clicked)
        box.open()                         # does not hold up the app (or a test) waiting for a click

    def _find_lost_pictures(self, lost, roots):
        """Look for the lost pictures in the background; the app stays usable meanwhile."""
        olds = list(dict.fromkeys(x['old'] for x in lost))
        stop = threading.Event()
        result = {}
        note = {'folder': ''}

        def work():
            result.update(picture_finder.find(olds, roots, stop.is_set,
                                              lambda f: note.__setitem__('folder', f)))

        wait = QProgressDialog(f'Looking for {len(olds)} picture(s) on this PC...', 'Stop', 0, 0, self)
        wait.setWindowTitle(APP_NAME)
        wait.setMinimumDuration(0)
        wait.setAutoClose(False)
        wait.canceled.connect(stop.set)
        wait.show()
        job = threading.Thread(target=work, daemon=True)
        job.start()
        timer = QTimer(self)

        def tick():
            if job.is_alive():
                if note['folder']:
                    wait.setLabelText(f'Looking for {len(olds)} picture(s) on this PC...\n'
                                      f'{note["folder"][:90]}')
                return
            timer.stop()
            wait.close()
            self._put_back_pictures(lost, result, stopped=stop.is_set())
        timer.timeout.connect(tick)
        timer.start(150)

    def _put_back_pictures(self, lost, found, stopped=False):
        back, still = 0, []
        for x in sorted(lost, key=lambda x: x['at']):
            new = found.get(x['old'])
            item = self.pages.item(x['row']) if x['row'] < self.pages.count() else None
            if not new or item is None:
                still.append(x)
                continue
            if x['layer'] is None:
                item.setData(Qt.ItemDataRole.UserRole, picture_store.keep(new))
            else:
                layers = list(item.data(self.LAYERS_ROLE) or [])
                layers.insert(min(x['at'], len(layers)), dict(x['layer'], image=picture_store.keep(new)))
                item.setData(self.LAYERS_ROLE, layers)
            back += 1
        if back:
            self._pages_changed()
            self._refresh_live()
            self._note_change()
        text = f'Found {back} of {len(lost)} picture(s) and put them back on their pages.'
        if still:
            text += (' Stopped before the end. ' if stopped else ' ') + \
                'Not found:\n\n' + self._lost_lines(still)
        self.status.setText(text.split('\n')[0])
        box = QMessageBox(QMessageBox.Icon.Information, APP_NAME, text, parent=self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    # ------------------------------------------------------------- settings
    def _values(self):
        w, h = RESOLUTIONS[self.resolution.currentText()]
        return dict(width=w, height=h, fps=int(self.fps.currentText()),
                    start_hold=self.start_s.value(), turn_seconds=self.turn_s.value(),
                    pause=self.pause_s.value(), end_hold=self.end_s.value(),
                    start_closed=self.start_closed.isChecked(), open_seconds=self.open_s.value(),
                    opening_style=self.opening_style.currentData(),
                    open_at=book_model.OPEN_AT[self.open_at.currentText()], open_at_label=self.open_at.currentText(),
                    curl=self.curl.value() / 100, cam=self._cam(), quality=self.quality.currentText(),
                    blend=self.blend.currentText(), page_count=self.page_count.value(),
                    turn_limit=None if getattr(self, '_turn_limit_all', True) else self.turn_limit.value(),
                    smoothness=self.smooth.value() / 100, recorded_clips=self.recorded_clips,
                    clip_list=self.edited_clips, transform=self._transform(),
                    page_shape=self.page_shape.currentData() or 'flat',
                    turn_style=self._turn_style(),
                    hand=self.hand_turns.isChecked() and not self._cinematic_opening(),
                    hand_left=self.hand_left.isChecked(),
                    hand_left_style=self.hand_left_style.currentData() or 'on', hand_size=self.hand_size.value(),
                    hand_skin=self.hand_skin.currentData() or '', hand_sleeve=self.hand_sleeve.currentData() or '',
                    page_fits=self._page_fits())

    def _turn_style(self):
        """The page turn style; with the hand turning the pages the default smooth arc becomes the
        hand's push (the page stands up straight and is pushed over by the palm)."""
        if self._cinematic_opening():
            return 'cinematic'
        style = self.turn_style.currentData() or 'natural'
        return 'pushed' if style == 'natural' and self.hand_turns.isChecked() else style

    def _state(self):
        v = self._values()
        v['hand'] = self.hand_turns.isChecked()
        v['turn_style'] = self.turn_style.currentData() or 'natural'     # the choice itself, not the hand's
        v.update(resolution=self.resolution.currentText(), mov=self.mov.isChecked(), webm=self.webm.isChecked(),
                 keep_png=self.keep_png.isChecked(), mov_size=self.mov_size.currentData() or 'small',
                 book=self._book().get('folder') or '',
                 pages=self._page_content())
        v['timeline_by_hand'] = bool(self._timeline_hand_edited)    # with clip_list: the steps as made
        return v

    def _apply_state(self, v):
        combos = dict(quality=self.quality, blend=self.blend, resolution=self.resolution, open_at_label=self.open_at)
        for key, combo in combos.items():
            if v.get(key) and combo.findText(v[key]) >= 0:
                combo.setCurrentText(v[key])
        if v.get('fps'):
            self.fps.setCurrentText(str(v['fps']))
        for key, spin in (('start_hold', self.start_s), ('turn_seconds', self.turn_s), ('pause', self.pause_s),
                          ('end_hold', self.end_s), ('open_seconds', self.open_s)):
            if key in v:
                spin.setValue(float(v[key]))
        if 'curl' in v:
            self.curl.setValue(round(float(v['curl']) * 100))
        if 'page_count' in v:
            self.page_count.setValue(int(v['page_count']))
        if v.get('turn_limit') is not None and hasattr(self, 'turn_limit'):
            self._turn_limit_all = False
            self.turn_limit.setMaximum(max(self.turn_limit.maximum(), int(v['turn_limit'])))
            self.turn_limit.setValue(int(v['turn_limit']))
        elif hasattr(self, 'turn_limit'):
            self._turn_limit_all = True
        if isinstance(v.get('cam'), dict):
            self._set_cam(v['cam'])
        self._set_transform(v.get('transform'))
        for key, box in (('mov', self.mov), ('webm', self.webm), ('keep_png', self.keep_png),
                         ('start_closed', self.start_closed), ('hand', self.hand_turns),
                         ('hand_left', self.hand_left)):
            if key in v:
                box.setChecked(bool(v[key]))
        for combo, key in ((self.hand_skin, 'hand_skin'), (self.hand_sleeve, 'hand_sleeve')):
            val = v.get(key) or ''
            if val and val != 'book-leather' and not Path(val).exists():
                val = ''
            self._hand_set(combo, val)
        if 'hand_size' in v:
            self.hand_size.setValue(int(v['hand_size']))
        for combo, key, default in ((self.page_shape, 'page_shape', 'flat'), (self.turn_style, 'turn_style', 'natural'),
                                    (self.opening_style, 'opening_style', 'standard'),
                                    (self.hand_left_style, 'hand_left_style', 'on')):
            j = combo.findData(v.get(key, default))
            if j >= 0:
                combo.setCurrentIndex(j)
        i = self.mov_size.findData(v.get('mov_size', 'small'))
        if i >= 0:
            self.mov_size.setCurrentIndex(i)
        if v.get('book'):
            self._reload_books(v['book'])
        missing = self._set_pages(v.get('pages', []))
        self._restore_steps(v)
        return missing

    def _restore_steps(self, v):
        """The timeline steps as they were saved (close, open at a page, moved steps...).
        Steps that were never edited by hand are rebuilt from the settings instead."""
        clips = v.get('clip_list')
        if not hasattr(self, 'timeline_panel'):
            return
        if not (v.get('timeline_by_hand') and clips):
            if self._timeline_hand_edited:      # an older project: its steps come from its settings
                self._timeline_hand_edited = False
                self._init_timeline()
                self._update_summary()
            return
        try:
            steps = [clip_from_dict(d) for d in clips]
        except (TypeError, ValueError, AttributeError):
            self.status.setText('The saved steps of the video could not be read; they were made again.')
            return
        fps = self._values()['fps']
        self.timeline_panel.fps = fps
        self.timeline_panel.base_frames = max(2, round(self._values()['turn_seconds'] * fps))
        self._timeline_hand_edited = True
        self.edited_clips = [clip_to_dict(c) for c in steps]
        self.timeline_panel.set_clips(steps)
        self._update_summary()
        self._reset_undo()

    # --------------------------------------------------------------- camera
    def _cam(self):
        return dict(tilt=float(self.tilt.value()), turn=float(self.turn.value()), roll=float(self.roll.value()),
                    lens=float(self.lens.value()), zoom=self.zoom.value() / 100,
                    shift_x=self.shift_x.value() / 100, shift_y=self.shift_y.value() / 100,
                    move=cf.MOVES[self.move.currentText()],
                    zoom_mode=self.zoom_mode.currentData() if hasattr(self, 'zoom_mode') else 'lens')

    def _set_cam(self, c):
        sliders = dict(tilt=self.tilt, turn=self.turn, roll=self.roll, lens=self.lens)
        for key, sl in sliders.items():
            if key in c:
                sl.blockSignals(True)
                sl.setValue(round(float(c[key])))
                sl.blockSignals(False)
        for key, sl in (('zoom', self.zoom), ('shift_x', self.shift_x), ('shift_y', self.shift_y)):
            if key in c:
                sl.blockSignals(True)
                sl.setValue(round(float(c[key]) * 100))
                sl.blockSignals(False)
        for label, value in cf.MOVES.items():
            if value == c.get('move'):
                self.move.setCurrentText(label)
        if hasattr(self, 'zoom_mode'):
            i = self.zoom_mode.findData(c.get('zoom_mode', 'lens'))
            self.zoom_mode.blockSignals(True)
            self.zoom_mode.setCurrentIndex(max(0, i))
            self.zoom_mode.blockSignals(False)
        self._camera_changed()

    def _transform(self):
        return {'pos': [self.pos_x.value(), self.pos_y.value(), self.pos_z.value()],
                'rot': [self.rot_x.value(), self.rot_y.value(), self.rot_z.value()],
                'scale': [self.scl_x.value(), self.scl_y.value(), self.scl_z.value()]}

    def _reset_transform(self):
        for w in (self.pos_x, self.pos_y, self.pos_z):
            w.setValue(0)
        for w in (self.rot_x, self.rot_y, self.rot_z):
            w.setValue(0)
        for w in (self.scl_x, self.scl_y, self.scl_z):
            w.setValue(1)

    def _set_transform(self, t):
        if not isinstance(t, dict):
            return
        for key, boxes in (('pos', (self.pos_x, self.pos_y, self.pos_z)),
                           ('rot', (self.rot_x, self.rot_y, self.rot_z)),
                           ('scale', (self.scl_x, self.scl_y, self.scl_z))):
            for w, v in zip(boxes, t.get(key) or []):
                w.setValue(float(v))

    def _orbit(self, dx, dy):
        self.turn.setValue(round(self.turn.value() - dx * 0.35))
        self.tilt.setValue(round(self.tilt.value() + dy * 0.35))

    def _pan(self, dx, dy):
        k = 100 / max(1, self.framing.width()) / (self.zoom.value() / 100)
        self.shift_x.setValue(round(self.shift_x.value() - dx * k))
        self.shift_y.setValue(round(self.shift_y.value() + dy * k))

    MY_CAM = '★ '

    def _my_cameras(self):
        try:
            data = json.loads(self.settings.value('my_cameras', '{}') or '{}')
            return data if isinstance(data, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _add_my_cameras(self, select=None):
        self.shot.blockSignals(True)
        current = select or self.shot.currentText()
        for i in range(self.shot.count() - 1, -1, -1):
            if self.shot.itemText(i).startswith(self.MY_CAM):
                self.shot.removeItem(i)
        for name in sorted(self._my_cameras()):
            self.shot.addItem(self.MY_CAM + name)
        if self.shot.findText(current) >= 0:
            self.shot.setCurrentText(current)
        self.shot.blockSignals(False)
        if hasattr(self, 'del_cam'):
            self.del_cam.setEnabled(self.shot.currentText().startswith(self.MY_CAM))

    def _save_my_camera(self):
        name, ok = QInputDialog.getText(self, 'Save my camera', 'Name for this camera:',
                                        text=self.shot.currentText().removeprefix(self.MY_CAM))
        name = (name or '').strip()
        if not ok or not name:
            return
        cams = self._my_cameras()
        cams[name] = self._cam()
        self.settings.setValue('my_cameras', json.dumps(cams))
        self._add_my_cameras(select=self.MY_CAM + name)
        self.status.setText(f'Saved camera "{name}". Pick it in "Start from" for any book.')

    def _delete_my_camera(self):
        name = self.shot.currentText()
        if not name.startswith(self.MY_CAM):
            return
        cams = self._my_cameras()
        cams.pop(name[len(self.MY_CAM):], None)
        self.settings.setValue('my_cameras', json.dumps(cams))
        self._add_my_cameras(select=next(iter(cf.PRESETS)))

    def _true_shape(self, on):
        if self.live is not None:
            self.live.true_shape = bool(on)
            self.nav_ball.setVisible(not on)          # (that view has no camera to turn)
            self.live.update()
        if on:
            cm = self._book().get('page_size_cm') if self.books else None
            size = f' (page {float(cm[0]):g} × {float(cm[1]):g} cm)' if cm else ''
            self.status.setText(f'True shape: the book seen flat from straight above{size}. '
                                'The video still uses your camera - press again to go back.')
            self._show_view(0)

    def _apply_preset(self, name):
        if hasattr(self, 'del_cam'):
            self.del_cam.setEnabled(name.startswith(self.MY_CAM))
        if name.startswith(self.MY_CAM):
            cam = self._my_cameras().get(name[len(self.MY_CAM):])
            if cam:
                self._set_cam(cam)
        elif name in cf.PRESETS:
            self._set_cam(dict(cf.PRESETS[name], zoom=1.0, shift_x=0.0, shift_y=0.0))

    def _camera_changed(self, *_):
        """Only the camera moved (orbiting, zooming, a preset): the live view just looks from the
        new place - nothing about the book is rebuilt, so dragging around it stays smooth."""
        for num, sl, unit in self._cam_numbers:
            num.setText(f'{sl.value()}{unit}')
        if not hasattr(self, 'framing') or not hasattr(self, 'resolution'):
            return
        w, h = RESOLUTIONS[self.resolution.currentText()]
        aspect = float(self._book().get('page_aspect', 1.4)) if self.books else 1.4
        cam = self._cam()
        self.framing.set_view(cam, aspect, w / h)
        self.nav_ball.set_cam(cam)
        live = getattr(self, 'live', None)
        if live is not None and hasattr(live, 'set_view') and getattr(live, 'scene', None) is not None:
            live.set_view(cam, aspect=w / h)
        else:
            self._schedule_live()
        if self.views.currentIndex() != 0:
            self.play_timer.stop()
            self._show_view(0)

    def _book_or_size_changed(self, *_):
        """A different book or picture size: the camera and the live view's content both change."""
        self._camera_changed()
        self._schedule_live()

    def _save_settings(self):
        """Save the work (pages, steps, settings) for the next start. Runs a moment after every
        change, not only on closing (owner report 2026-12-11: found pictures were asked for
        again at the next start). Kept twice: in the app's settings and as a normal file in
        Documents\\MotionCraft Projects. A failure is written to logs\\app.log and shown."""
        try:
            state = self._state()
        except Exception as exc:
            self._save_failed('reading the work', exc)
            return
        try:
            self.settings.setValue('state', json.dumps(state))
            self.settings.setValue('book', self._book().get('folder') or '')
            self.settings.sync()
        except Exception as exc:
            self._save_failed("saving to the app's settings", exc)
        try:
            project_files.write_autosave(state)
        except Exception as exc:
            self._save_failed('saving to the projects folder', exc)

    def _save_failed(self, what, exc):
        import traceback
        try:
            log = paths.user_dir() / 'logs' / 'app.log'
            log.parent.mkdir(parents=True, exist_ok=True)
            if log.exists() and log.stat().st_size > 1_000_000:          # keep the log small
                log.unlink()
            with log.open('a', encoding='utf-8') as f:
                f.write(f'--- {datetime.now():%Y-%m-%d %H:%M:%S} {what} failed\n'
                        + traceback.format_exc() + '\n')
        except OSError:
            pass
        if hasattr(self, 'status'):
            self.status.setText(f'Could not keep your work ({what}): {exc}')

    def _projects_folder(self):
        """Documents\\MotionCraft Projects; the home folder if Windows won't let us make it."""
        try:
            return str(project_files.projects_dir())
        except OSError:
            return str(Path.home())

    def _load_settings(self):
        self.output_dir = Path(self.settings.value('out_dir', str(Path.home() / 'Videos' / APP_NAME)))
        self.out_label.setText(str(self.output_dir).replace('\\', '\\\u200b'))     # may wrap at each folder
        v = project_files.read_autosave()             # the work saved automatically last time
        if v is None:
            try:
                v = json.loads(self.settings.value('state', '{}'))
            except ValueError:
                v = {}
        self._apply_state(v)
        known = self.settings.value('project_file')
        if known is None:                             # first start with one-click saving
            self._set_project(project_files.same_work(v))
        else:
            self._set_project(known if known and Path(known).exists() else None)
        QTimer.singleShot(0, self._tell_lost_pictures)       # once the window is up

    def _new_leather_book(self):
        """Configure this session for the calibrated leather book.

        Selects the Leather Journal template, sets its own sheet count and aspect,
        and clears page artwork so the new project starts clean. Saved projects and the
        user's own templates are untouched - nothing is written to disk here.
        """
        def find():
            for i, b in enumerate(self.books):
                if Path(b.get('folder') or '').name == 'leather-journal':
                    return i
            for i, b in enumerate(self.books):
                if b.get('engine') == 'journal':
                    return i
            return None

        index = find()
        if index is None:
            templates.ensure_starter_books()
            self._reload_books()
            index = find()
        if index is None:
            QMessageBox.warning(
                self, APP_NAME,
                'The "Leather Journal" template is not installed.\n'
                'Reinstall MotionCraft, or check your books folder.')
            return

        # Never discard unsaved work silently.
        if self.pages.count():
            answer = QMessageBox.question(
                self, APP_NAME,
                'Start a new leather book?\n\n'
                'This clears the current page list and any recorded or edited timeline '
                'clips in this session.\n'
                'Saved projects and your own templates are not touched.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes or not self._keep_changes():
                return
        self._set_project(None)                # first Save asks for a name, never writes over the old one

        self.book_combo.setCurrentIndex(index)
        book = self.books[index]
        self.page_count.setValue(int(book.get('page_count') or 20))
        self.pages.clear()
        # a fresh project starts with an empty timeline, not the previous one's clips
        self.recorded_clips = []
        self.edited_clips = None
        self._timeline_hand_edited = False
        # TimelinePanel.set_clips is the supported API; the editor is private to it.
        self.timeline_panel.set_clips([])
        # Refresh everything that depends on the page list and the book choice.
        self._update_summary()
        self._refresh_live()
        self.status.setText(
            f'New leather book ready - {self.page_count.value()} sheets, '
            '0 pages. Page art and timeline cleared. Open "Test" and choose "Render a still" to see it.')

    def _set_project(self, path):
        """Which file is this work's project (None: not saved yet). Shown in the window's title."""
        self.project_path = Path(path) if path else None
        self.settings.setValue('project_file', str(path) if path else '')
        name = f'{self.project_path.stem} - ' if path else ''
        self.setWindowTitle(f'{name}{APP_NAME} {APP_VERSION}')
        shown = self.project_path.stem if path else 'New project'
        shown = self.project_btn.fontMetrics().elidedText(shown, Qt.TextElideMode.ElideMiddle, 320)
        self.project_btn.setText(shown.replace('&', '&&'))
        self.save_btn.setToolTip(f'Save to {self.project_path} (Ctrl+S)' if path else
                                 'Choose a name to save this project (Ctrl+S)')

    def _save_project(self):
        """Save named projects in place; make the user choose the first name."""
        if self.project_path is None:
            return self._save_project_as(first_save=True)
        try:
            self._write_project(self.project_path)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f'The project could not be saved:\n{exc}\n\n'
                                                'Use "Save as…" to save it in another folder.')
            return False
        return True

    def _save_project_as(self, first_save=False):
        name = self._book().get('name') or APP_NAME
        start = self.project_path or project_files.new_path(name, self._projects_folder())
        title = 'Name and save your project' if first_save else 'Save project as'
        chosen, _ = QFileDialog.getSaveFileName(self, title, str(start), 'MotionCraft project (*.hmproj)')
        if not chosen:
            return False
        path = Path(chosen)
        added_extension = path.suffix.lower() != '.hmproj'
        if added_extension:
            path = path.with_name(path.name + '.hmproj')
        if not project_files.is_project(path):
            QMessageBox.warning(self, APP_NAME, 'MotionCraft uses that file for its automatic copies. '
                                                'Please pick another name or folder.')
            return False
        if added_extension and path.exists():
            # The native dialog may have received a different filename and not checked for overwrite.
            b = QMessageBox.StandardButton
            if QMessageBox.question(self, APP_NAME, f'Replace the existing project "{path.name}"?',
                                    b.Yes | b.No, b.No) != b.Yes:
                return False
        try:
            self._write_project(path)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f'The project could not be saved:\n{exc}')
            return False
        return True

    def _write_project(self, path):
        project_files.save(self._state(), path)
        self._set_project(path)
        self.status.setText(f'Project saved: {path}')

    def _keep_changes(self):
        """Before other work takes this one's place: offer to save what changed. False = stay here."""
        if self.project_path is None:
            return True
        try:
            saved = json.loads(self.project_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = None
        if saved == json.loads(json.dumps(self._state())):
            return True
        b = QMessageBox.StandardButton
        answer = QMessageBox.question(self, APP_NAME, f'Save the changes to "{self.project_path.stem}" first?',
                                      b.Save | b.Discard | b.Cancel, b.Save)
        if answer == b.Save:
            return self._save_project()
        return answer == b.Discard

    def _open_project(self):
        if not self._keep_changes():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Open project', self._projects_folder(),
                                              'MotionCraft project (*.hmproj)')
        if not path:
            return
        try:
            missing = self._apply_state(json.loads(Path(path).read_text(encoding='utf-8')))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, APP_NAME, f'Could not open that project: {exc}')
            return
        # (an automatic copy is only a start: saving it makes a project of its own)
        self._set_project(path if project_files.is_project(path) else None)
        self.status.setText(f'Opened {Path(path).name}' + (f' — {missing} picture(s) not found.' if missing else ''))
        self._tell_lost_pictures()

    def closeEvent(self, event):
        self._save_settings()
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        super().closeEvent(event)

    def _timeline(self, v, turns=None):
        turns = turns or layout_pages(self.pages.count())[0]
        return Timeline(turns, v['fps'], v['start_hold'], v['turn_seconds'], v['pause'], v['end_hold'],
                        v['open_seconds'] if v['start_closed'] else 0.0)

    def _update_summary(self, *_):
        if not hasattr(self, 'summary'):
            return
        self._sync_timeline()
        v = self._values()
        self.timeline_panel.page_max = self.pages.count()
        if self.timeline_panel.fps != v['fps']:          # the list shows seconds
            self.timeline_panel.fps = v['fps']
            self.timeline_panel.refresh()
        clips = [clip_from_dict(d) for d in (self.edited_clips or [])]
        if clips:
            # what actually plays: the timeline clips (the same list the preview and render use)
            frames = max(c.start + c.duration for c in clips) + round(v['end_hold'] * v['fps'])
            turns = sum(1 for c in clips if c.kind == 'turn')
        else:
            tl = self._timeline(v)
            frames, turns = tl.frames, tl.turns
        self.summary.setText(f'Video length: {frames / v["fps"]:.1f} s  ·  {frames} frames  ·  {turns} turn(s)')
        self._schedule_live()

    def _sync_timeline(self):
        """Keep the timeline in step with the pages: one turn clip per two pages.

        Untouched timelines are rebuilt from the timing settings. A timeline edited by hand keeps
        its clips; turn clips are only added at the end (or removed from the end) to match."""
        if not self.books or not hasattr(self, 'timeline_panel'):
            return
        turns = self._video_turns()
        if not self._timeline_hand_edited:
            self._init_timeline()
            return
        clips = [clip_from_dict(d) for d in (self.edited_clips or [])]
        if any(c.kind in ('close', 'turn_back', 'goto') or c.params.get('page') is not None for c in clips):
            return       # a sequence built by hand (closing, turning back, reopening): keep it as it is
        turn_clips = [c for c in clips if c.kind == 'turn']
        if len(turn_clips) == turns:
            return
        v = self._values()
        if len(turn_clips) > turns:
            extra = turn_clips[turns:]
            clips = [c for c in clips if not any(c is e for e in extra)]
        else:
            length = max(2, round(v['turn_seconds'] * v['fps']))
            gap = round(v['pause'] * v['fps'])
            end = max((c.start + c.duration for c in clips), default=round(v['start_hold'] * v['fps']))
            for _ in range(turns - len(turn_clips)):
                clips.append(Clip('turn', end + gap, length, smoothness=v['smoothness']))
                end = end + gap + length
        self.edited_clips = [clip_to_dict(c) for c in clips]
        self.timeline_panel.set_clips(clips)

    # ------------------------------------------------------------ live view
    def _schedule_live(self, *_):
        if getattr(self, 'live', None) is not None and hasattr(self, '_live_timer'):
            self._live_timer.start(80)

    def _refresh_live(self):
        if self.live is None or not self.books:
            return
        try:
            self.live.set_content(self._book(), self._content_images(), self._values())
        except Exception as exc:
            self.status.setText(f'Live view could not update: {exc}')
        self._schedule_hands()

    # ------------------------------------------------------------ hands in the live view
    def _schedule_hands(self):
        """The hands' movement depends on the timing, pages and hand options: work it out again
        (in Blender, in the background) a moment after the last change."""
        if not hasattr(self, '_hand_timer'):
            self._hand_timer = QTimer(self)
            self._hand_timer.setSingleShot(True)
            self._hand_timer.timeout.connect(self._update_hands)
        self._hand_timer.start(900)

    def _update_hands(self):
        live = getattr(self, 'live', None)
        if live is None or not hasattr(live, 'set_hands'):
            return
        book = self._book() if self.books else {}
        if self._cinematic_opening() or not self.hand_turns.isChecked() or book.get('engine') != 'journal' or not self.blender:
            live.set_hands(None)
            return
        try:
            job = self._job(self._values(), paths.cache_dir('hand_bake'), quality='draft')
        except Exception as exc:
            self.status.setText(f'The hands could not be shown in the live view: {exc}')
            return
        key = bb.hand_bake_key(job)
        folder = paths.cache_dir('hand_bake') / key
        out = folder / 'hands.npz'
        if out.exists():
            live.set_hands(str(out))
            return
        worker = getattr(self, '_hand_worker', None)
        if worker is not None and worker.isRunning():
            self._hands_pending = True             # once this one is done, the newest settings
            return
        folder.mkdir(parents=True, exist_ok=True)
        job['hand_bake_out'] = str(out)
        job['out_dir'] = str(folder)
        job_path = folder / 'job.json'
        job_path.write_text(json.dumps(job, indent=2), encoding='utf-8')
        self._hands_pending = False
        self._hand_worker = HandBakeWorker(self.blender, str(job_path), str(out))
        self._hand_worker.finished_ok.connect(self._hands_ready)
        self._hand_worker.failed.connect(self._hands_failed)
        self._hand_worker.progress.connect(self._hands_progress)
        self._hand_worker.start()
        self._hand_started = time.time()
        self.status.setText('Working out the hands\' movement for the live view… (starting Blender)')

    def _hands_progress(self, done):
        """How far along working out the hands is, and roughly how long is left."""
        if self._cinematic_opening():
            return
        took = time.time() - getattr(self, '_hand_started', time.time())
        left = ''
        if done > 0.05:
            secs = max(1, round(took * (1 - done) / done))
            left = f', about {secs} s left'
        self.status.setText(f'Working out the hands\' movement for the live view… {round(done * 100)}%{left}')

    def _hands_ready(self, path):
        if self._cinematic_opening():
            self._hands_pending = False
            return
        if getattr(self, '_hands_pending', False):
            self._update_hands()
            return
        if self.hand_turns.isChecked():
            self.live.set_hands(path)
        self.status.setText('Hands ready in the live view.')
        self._prune_hand_bakes()

    def _hands_failed(self, msg):
        if self._cinematic_opening():
            self._hands_pending = False
            return
        w = self._hand_worker
        fb = bb.fallback_blender(w.blender)
        if fb and not getattr(w, 'is_fallback', False):
            # the chosen Blender could not work out the hands: try once with the next installed one
            self._hand_worker = HandBakeWorker(fb, w.job_path, w.out_path)
            self._hand_worker.is_fallback = True
            self._hand_worker.finished_ok.connect(self._hands_ready)
            self._hand_worker.failed.connect(self._hands_failed)
            self._hand_worker.progress.connect(self._hands_progress)
            self._hand_worker.start()
            self.status.setText(f'Trying the hands again with Blender {bb.version_from_path(fb)}…')
            return
        self.status.setText(msg)
        if getattr(self, '_hands_pending', False):
            self._update_hands()

    def _prune_hand_bakes(self, keep=6):
        """Keep the few most recent hand bakes (each is a couple of megabytes)."""
        try:
            dirs = sorted((d for d in paths.cache_dir('hand_bake').iterdir() if d.is_dir()),
                          key=lambda d: d.stat().st_mtime, reverse=True)
            for d in dirs[keep:]:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass

    def _on_page_turned(self, start, duration, smoothness):
        """Record mode: a finished drag becomes a turn clip on the timeline."""
        if not self.record.isChecked():
            return
        self.recorded_clips.append({'start': int(start), 'duration': int(duration),
                                    'smoothness': float(smoothness)})
        self._refresh_live()
        self.status.setText(f'Recorded a page turn ({len(self.recorded_clips)} clip(s)).')

    # ----------------------------------------------------------- timeline
    def _init_timeline(self):
        """Fill the timeline editor from the current settings (the editable source of truth)."""
        if not self.books:
            return
        v = self._values()
        turns = self._video_turns()
        open_sec = v['open_seconds'] if v['start_closed'] else 0.0
        tl = ClipTimeline(turns, v['fps'], v['start_hold'], v['turn_seconds'], v['pause'],
                          v['end_hold'], open_sec, smoothness=v['smoothness'])
        self.timeline_panel.base_frames = max(2, round(v['turn_seconds'] * v['fps']))
        self.timeline_panel.fps = v['fps']
        self.edited_clips = [clip_to_dict(c) for c in tl.clips]
        self.timeline_panel.set_clips(tl.clips)

    @staticmethod
    def _fold(title, body, opened):
        """A section that folds open and shut with a click on its title."""
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        btn = QToolButton()
        btn.setText(title)
        btn.setCheckable(True)
        btn.setChecked(opened)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        btn.setObjectName('fold')
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        body.setVisible(opened)

        def flip(on):
            body.setVisible(on)
            btn.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        flip(opened)
        btn.toggled.connect(flip)
        v.addWidget(btn)
        v.addWidget(body)
        return box

    def _add_turn(self):
        """+ Turn a page: one turn after the selected step, with a blank page pair if the book needs it."""
        fps = self._values()['fps']
        length = max(2, round(self._values()['turn_seconds'] * fps))

        def make(before, tl, at):
            return [Clip('turn', at, length, smoothness=self._values()['smoothness'])]

        def pages_for(clips):
            need = 2 * ClipTimeline.from_clips(clips, fps).turns
            added = 0
            while self.pages.count() < need:
                self._add_page_item(None)
                added += 1
            return added
        self._insert_clips(make, pages_for)
        self.status.setText('Added a page turn. Press Play (or Space) to watch it.')

    # ---- open and close anywhere (SPEC-001 item 4) ---------------------------------------------
    def _insert_clips(self, make, before_commit=None):
        """Add clips after the selected one (or at the end); later clips move later to make room.
        make(clips_so_far, timeline_so_far, frame) -> new clips starting at `frame`, or a message."""
        v = self._values()
        fps = v['fps']
        clips = [copy.copy(c) for c in self.timeline_panel.editor.clips()]
        sel = self.timeline_panel.editor.selected
        idx = sel if sel is not None and sel < len(clips) else len(clips) - 1
        before = sorted(clips[:idx + 1], key=lambda c: c.start)
        at = (max((c.end for c in before), default=-1) + 1) + round(0.3 * fps)
        tl = ClipTimeline.from_clips(before, fps)
        new = make(before, tl, at)
        if isinstance(new, str):
            QMessageBox.information(self, APP_NAME, new)
            return
        length = max(c.end for c in new) - at + 1 + round(0.3 * fps)
        for later in clips[idx + 1:]:
            if later.start >= at - round(0.3 * fps):
                later.start += length
        clips[idx + 1:idx + 1] = new
        if before_commit is not None and before_commit(clips):
            self._pages_changed()
        self.timeline_panel.editor.selected = idx + len(new)
        self.timeline_panel.set_clips(clips)
        self._timeline_changed()
        self._update_summary()

    def _add_close(self, how):
        """how: 'riffle' (pages back, then the cover), 'follow' (the cover right after the pages,
        at their speed) or 'as_is' (close at the page it is at)."""
        fps = self._values()['fps']

        def make(before, tl, at):
            end = at - 1
            if tl.opening(end) < 0.5 and any(c.kind in ('open', 'close') for c in before):
                return 'The book is already closed there. Add "Open the book" first.'
            n = int(round(sum(tl.progress(end, k) for k in range(tl.turns))))
            if how == 'follow' and n:     # one block: the pages flip back and the cover follows
                return [Clip('close', at, riffle_frames(n + 1, fps), riffle=True, cover_follows=True)]
            if how == 'riffle' and n:     # one block: the pages flip back, then the cover shuts
                d = riffle_frames(n, fps) + round(0.15 * fps) + round(1.0 * fps)
                return [Clip('close', at, d, riffle=True)]
            return [Clip('close', at, round(1.0 * fps))]
        self._insert_clips(make)
        self.status.setText('Added closing the book. Press Play to watch it.')

    def _add_open(self, page):
        fps = self._values()['fps']
        if page == 'ask':
            last = max(1, self.pages.count())
            page, ok = QInputDialog.getInt(self, 'Open at page', 'Open the book at page:', 1, 1, last)
            if not ok:
                return

        def make(before, tl, at):
            if tl.opening(at - 1) > 0.5 or not any(c.kind in ('open', 'close') for c in before):
                return 'The book is already open there. Add "Close the book" first.'
            extra = {} if page is None else {'page': int(page)}
            return [Clip('open', at, round(1.2 * fps), **extra)]
        self._insert_clips(make)
        self.status.setText('Added opening the book. Press Play to watch it.')

    def _add_goto(self):
        """+ Go to page: the pages flip quickly to a page, forwards or backwards."""
        fps = self._values()['fps']
        last = max(1, self.pages.count())
        page, ok = QInputDialog.getInt(self, 'Go to page', 'Flip quickly to page:', 1, 1, last)
        if not ok:
            return

        def make(before, tl, at):
            return [Clip('goto', at, round(1.5 * fps), page=int(page))]
        self._insert_clips(make)
        self.status.setText(f'Added going to page {page}. Click the step to change the page or the time.')

    def _timeline_changed(self):
        clips, added = open_before_turns(self.timeline_panel.editor.clips(), self._values()['fps'])
        if added:                              # a turn after "Close": the book opens first
            self.timeline_panel.set_clips(clips)
            self.status.setText('Added "Open the book" before the page turn after closing: a page '
                                'can only turn when the book is open. Change it in the list if you like.')
        self._timeline_hand_edited = True
        self.edited_clips = [clip_to_dict(c) for c in self.timeline_panel.editor.clips()]
        self._note_change()                    # one Ctrl+Z step once typing settles
        self._refresh_live()

    def _toggle_play(self):
        if self.gltf is not None and self.views.currentIndex() == 2:
            self._gltf_playing = not getattr(self, '_gltf_playing', False)
            self.gltf.play() if self._gltf_playing else self.gltf.pause()
            self.play_btn.setText('❚❚ Pause' if self._gltf_playing else '▶ Play')
            return
        if self.live is None:
            return
        self._show_view(0)
        self.live.play(not self.live.playing)
        self.play_btn.setText('❚❚ Pause' if self.live.playing else '▶ Play')

    def _scrubbed(self, value):
        if self.gltf is not None and self.views.currentIndex() == 2:
            fps = max(1, int(self._values()['fps']))
            self.gltf.set_time(value / fps)
            return
        if self.live is not None and int(self.live.frame) != value:
            self.live.seek(value)

    def _speed_changed(self, text):
        if self.live is not None:
            self.live.speed = float(text.rstrip('×'))

    def _live_frame(self, frame, total):
        self.scrub.blockSignals(True)
        self.scrub.setRange(0, max(0, total - 1))
        self.scrub.set_marks(timeline_marks(self.live.timeline))
        if hasattr(self, 'part_mode') and self._part_total != (
                max(1, len(turn_starts(self.live.timeline))),
                round(max(0.0, (total - 1) / float(self.live.timeline.fps)), 2)):
            self._part_changed()
        self.scrub.setValue(frame)
        self.scrub.blockSignals(False)
        fps = self.live.timeline.fps
        self.time_label.setText(f'{frame / fps:4.1f} / {(total - 1) / fps:.1f} s')
        if not self.live.playing:
            self.play_btn.setText('▶ Play')
        self._update_where(frame)

    def _update_where(self, frame=None):
        """The page counter in the live view's corner, and the open pages marked in the page list."""
        if self.live is None:
            return
        if not hasattr(self, 'where_label'):
            self.where_label = QLabel(self.live)
            self.where_label.setStyleSheet('background: rgba(20,20,24,190); color: #f2d8a8; padding: 5px 10px;'
                                           'border-radius: 6px; font-weight: 600;')
            self.where_label.move(12, 12)
        text = self.live.where(frame) if self.show_where.isChecked() else ''
        self.where_label.setVisible(bool(text) and not self.live.true_shape)
        if text:
            self.where_label.setText(text)
            self.where_label.adjustSize()
        if hasattr(self, 'spreads') and text and not self.spreads.hasFocus():
            import re
            m = re.search(r'pages? (\d+)[–-](\d+)', text.lower())
            s = 0 if ('page 1' in text and 'Inside' in text) else (int(m.group(1)) // 2 if m else None)
            if s is not None and s < self.spreads.count() and self.spreads.currentRow() != s:
                self.spreads.blockSignals(True)
                self.spreads.setCurrentRow(s)
                self.spreads.blockSignals(False)

    def _add_nav_ball(self):
        """Blender's axis ball in the 3D view's corner."""
        self.nav_ball = nav_ball.NavBall(self.framing)
        self.nav_ball.orbit.connect(self._orbit)
        self.nav_ball.picked.connect(self._look_from)

    def _look_from(self, axis):
        tilt, turn = nav_ball.view_from(axis, self.tilt.value(), self.turn.value())
        self.roll.setValue(0)
        self.tilt.setValue(tilt)
        self.turn.setValue(turn)
        self.status.setText(f'Looking at the book from {nav_ball.side_name(tilt, turn)}. The video uses this camera '
                            'too; Ctrl+Z brings the one before back.')

    def _live_failed(self, reason):
        """No usable OpenGL on this PC: fall back to the outline view."""
        if self.live is None:
            return
        old = self.live
        self.live = None
        self.framing = FramingView()
        self.views.insertWidget(0, self.framing)
        self._add_nav_ball()
        self.nav_ball.show()
        self.views.removeWidget(old)
        old.deleteLater()
        self.framing.orbit.connect(self._orbit)
        self.framing.pan.connect(self._pan)
        self.framing.zoomed.connect(lambda n: self.zoom.setValue(round(self.zoom.value() * 1.08 ** n)))
        self.framing.reset.connect(lambda: self._apply_preset(self.shot.currentText()))
        self.playbar.setVisible(False)
        self._show_view(0)
        self._camera_changed()
        self.status.setText(f'The live 3D view is not available on this PC ({reason[:120]}); showing the outline instead.')

    # --------------------------------------------------------------- blender
    def _fill_blender_pick(self):
        """Lists the installed Blenders, newest first; the first entry follows the newest install."""
        saved = self.settings.value('blender') or ''
        found = bb.find_blenders()
        pick = self.blender_pick
        pick.blockSignals(True)
        pick.clear()
        newest = f' (Blender {found[0][0]})' if found else ''
        pick.addItem(f'Newest installed{newest}', '')
        for ver, path in found:
            pick.addItem(f'Blender {ver}', path)
        if saved and pick.findData(saved) < 0:
            pick.addItem(f'Blender {bb.version_from_path(saved) or "(custom)"}  -  {saved}', saved)
        pick.setCurrentIndex(max(0, pick.findData(saved)))
        pick.blockSignals(False)
        if not getattr(self, '_blender_pick_wired', False):
            pick.currentIndexChanged.connect(self._blender_picked)
            self._blender_pick_wired = True

    def _blender_picked(self, _index):
        path = self.blender_pick.currentData() or ''
        self.settings.setValue('blender', path)
        self.blender = bb.find_blender(path or None)
        self._update_blender_label()

    def _update_blender_label(self):
        if hasattr(self, 'blender_pick') and self.blender_pick.count() == 0:
            self._fill_blender_pick()
        if self.blender:
            fb = bb.fallback_blender(self.blender)
            extra = f'<br>If it fails, the app tries again with Blender {bb.version_from_path(fb)}.' if fb else ''
            self.blender_label.setText(f'Using: {self.blender}{extra}')
        else:
            self.blender_label.setText('<b>Blender not found.</b> Install it free from blender.org '
                                       '(the normal Windows installer), then restart this app, '
                                       'or click "Find blender.exe…".')

    def _browse_blender(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Find blender.exe', r'C:\Program Files\Blender Foundation',
                                              'Blender (blender.exe)')
        if path:
            self.blender = path
            self.settings.setValue('blender', path)
            self._fill_blender_pick()
            self._update_blender_label()

    def _test_blender(self):
        if not self._need_blender():
            return
        ver = bb.blender_version(self.blender)
        if ver:
            QMessageBox.information(self, APP_NAME, f'Blender {ver} is working. Now try "Render a still" under "Test".')
        else:
            QMessageBox.warning(self, APP_NAME, 'That Blender did not respond. Try reinstalling it from blender.org.')

    def _need_blender(self):
        if self.blender and Path(self.blender).exists():
            return True
        QMessageBox.warning(self, APP_NAME, 'Blender is needed for the 3D work.\n\n'
                            'Download the free Windows installer from https://www.blender.org/download/ , '
                            'install it, then restart this app.')
        return False

    # -------------------------------------------------------------- running
    def _busy(self, busy):
        for w in (self.render_btn, self.render_btn2, self.still_btn, self.anim_btn, self.picture_btn, self.pic_btn2,
                  *self.blend_btns):
            w.setEnabled(not busy)
        self.cancel_btn.setVisible(busy)
        self.progress.setVisible(busy)

    def _start(self, job, on_done, encode_opts=None):
        if not self._need_blender():
            return
        self._save_settings()
        self.play_timer.stop()
        self.progress.setValue(0)
        self._busy(True)
        self.status.setText('Starting Blender… (the first frame is slower while materials compile)')
        workers = 2 if self.parallel.isChecked() else 1
        self._last_run = (job, on_done, encode_opts)
        self._run_blender = self.blender
        self._tried_fallback = False
        self._launch(self.blender, job, on_done, encode_opts, workers)

    def _launch(self, blender, job, on_done, encode_opts, workers):
        self.worker = RenderWorker(blender, job, encode_opts, workers=workers)
        self.worker.progress.connect(self._on_progress)
        self.worker.message.connect(self.status.setText)
        self.worker.finished_ok.connect(on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, done, total, per_frame):
        self.progress.setMaximum(total)
        self.progress.setValue(done)
        left = per_frame * (total - done)
        doing = 'Saving' if self._last_run[0].get('blend_path') else 'Rendering'
        self.status.setText(f'{doing} frame {done} of {total}  ·  {per_frame:.2f} s per frame  ·  '
                            f'about {int(left // 60)} min {int(left % 60)} s left')

    def _on_failed(self, msg):
        worker = self.worker
        fb = bb.fallback_blender(getattr(self, '_run_blender', None))
        if (worker is not None and getattr(worker, 'blender_failed', False) and fb
                and not getattr(self, '_tried_fallback', False)):
            # Blender itself failed (e.g. a new version with a change): try once with the next one
            self._tried_fallback = True
            job, on_done, encode_opts = self._last_run
            self.status.setText(f'Blender {bb.version_from_path(self._run_blender) or ""} stopped; '
                                f'trying again with Blender {bb.version_from_path(fb)}…')
            self._run_blender = fb
            self._launch(fb, job, on_done, encode_opts, worker.workers)
            return
        self._busy(False)
        self.status.setText('Stopped.')
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(msg.split('\n')[0])
        box.setDetailedText(msg)
        box.exec()

    def _cancel(self):
        if self.worker:
            self.worker.cancel()

    def _scratch(self, name):
        d = paths.cache_dir(name)
        shutil.rmtree(d, ignore_errors=True)
        return d

    def _job(self, v, out, **kw):
        return bb.make_job(v, self._book(), self._content_images(), out, **kw)

    def _preview_still(self):
        v = self._values()
        tl = self._timeline(v)
        # Show the book open at its first spread rather than part-way through a page turn,
        # which is what makes the cover, pastedown and page artwork all readable at once.
        first_spread = int(getattr(tl, 'first_turn', 0))
        mid = min(max(first_spread, 0), max(tl.frames - 1, 0))
        job = self._job(v, self._scratch('still'), frames=[mid], width=960, height=540)
        self._start(job, self._show_still)

    def _show_view(self, i):
        if self.gltf is not None and i != 2:
            try:
                self.gltf.pause()
            except Exception:
                pass
        self.views.setCurrentIndex(i)
        self.view_shot.setChecked(i == 0)
        self.view_render.setChecked(i == 1)
        self.view_gltf.setChecked(bool(self.gltf) and i == 2)

    def _show_gltf(self):
        """Export the current book to .glb, then show it in the beta viewport."""
        if self.gltf is None:
            if not HAVE_WEBENGINE:
                self.status.setText('The glTF viewport needs Qt WebEngine, which is not installed.')
                return
            try:
                from gltf_view import GltfView
                self.gltf = GltfView()
                self.views.addWidget(self.gltf)
            except Exception as exc:
                self.status.setText(f'The glTF viewport is unavailable ({exc}).')
                return
        blender = bb.find_blender(self.settings.value('blender'))
        if not blender:
            self.status.setText('Blender was not found — the glTF viewport needs it to export.')
            return
        values = self._values()
        values['opening_style'] = 'standard'
        job = self._job(values, self._scratch('gltf'), quality='draft')
        job['glb_path'] = str(paths.cache_dir('gltf') / 'book.glb')
        self._gltf_worker = GltfWorker(blender, job)
        self._gltf_worker.finished_ok.connect(self._gltf_ready)
        self._gltf_worker.failed.connect(lambda m: self.status.setText(m))
        self._gltf_worker.start()
        self.status.setText('Exporting the glTF preview…')

    def _gltf_ready(self, glb):
        try:
            self.gltf.load_book(glb)
            self._show_view(2)
            self.status.setText('glTF viewport (beta) — orbit, zoom and scrub. The OpenGL view is still available.')
        except Exception as exc:
            self.status.setText(f'glTF viewport failed ({exc}); the OpenGL view is still available.')
            self._show_view(0)

    def _show_still(self, folder):
        self._busy(False)
        self.status.setText('Preview ready: the book at its first spread (Blender render).')
        self.preview_frames = [str(Path(folder) / 'frame_000000.png')]
        self.preview_index = 0
        self._show_view(1)
        self._next_preview_frame()

    def _preview_anim(self):
        v = self._values()
        v.update(fps=15, start_hold=0.3, end_hold=0.5)
        turns = layout_pages(self.pages.count())[0]
        # Only the first two turns, to keep the draft quick.
        short = self._timeline(v, min(turns, 2))
        job = self._job(v, self._scratch('anim'), frames=list(range(short.frames)),
                        width=640, height=360, quality='draft')
        self._start(job, self._show_anim)

    def _show_anim(self, folder):
        self._busy(False)
        self.status.setText('Draft preview (15 fps, low quality). The final render is smoother and sharper.')
        self.preview_frames = sorted(str(p) for p in Path(folder).glob('frame_*.png'))
        self.preview_index = 0
        self._show_view(1)
        self.play_timer.start(1000 // 15)

    def _next_preview_frame(self):
        if not self.preview_frames:
            return
        pix = QPixmap(self.preview_frames[self.preview_index % len(self.preview_frames)])
        self.preview_index += 1
        if not pix.isNull():
            pix = pix.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
            self.preview.setPixmap(checker_pixmap(pix))

    def _render(self):
        if self.pages.count() == 0:
            QMessageBox.information(self, APP_NAME, 'Add at least one page image first (or a blank page).')
            return
        if not (self.mov.isChecked() or self.webm.isChecked() or self.keep_png.isChecked()):
            self.keep_png.setChecked(True)
        if (self.mov.isChecked() or self.webm.isChecked()) and not encode.find_ffmpeg():
            QMessageBox.warning(self, APP_NAME, 'FFmpeg was not found, so only PNG frames will be made.\n'
                                'It is the same FFmpeg StrokeScribe uses; put its bin folder on PATH.')
            self.mov.setChecked(False)
            self.webm.setChecked(False)
            self.keep_png.setChecked(True)
        folder = self.output_dir / datetime.now().strftime('Render_%Y-%m-%d_%H-%M-%S')
        frames = None
        if self.part_mode.currentData() != 'all':
            first, last = self._part_frames(self._export_timeline())
            frames = list(range(first, last + 1))
        job = self._job(self._values(), folder, frames=frames)
        opts = dict(mov=self.mov.isChecked(), webm=self.webm.isChecked(), keep_png=self.keep_png.isChecked(),
                    mov_size=self.mov_size.currentData() or 'small')
        self._start(job, self._render_done, opts)

    # ---- export only part of the animation (SPEC-001 item 2) ---------------------------------
    def _build_part_box(self):
        box = QGroupBox('What to export')
        g = QGridLayout(box)
        self.part_mode = QComboBox()
        self.part_mode.addItem('The whole animation', 'all')
        self.part_mode.addItem('Only some page turns', 'turns')
        self.part_mode.addItem('From one time to another (seconds)', 'seconds')
        self.part_mode.setToolTip('Export the whole video, or only a part of it')
        self.part_from_turn, self.part_to_turn = QSpinBox(), QSpinBox()
        for sp, tip in ((self.part_from_turn, 'First page turn in the video (turn 1 also keeps the opening)'),
                        (self.part_to_turn, 'Last page turn in the video (it ends when the page has settled)')):
            sp.setRange(1, 1)
            sp.setPrefix('turn ')
            sp.setToolTip(tip + '.\nThe numbers are the marks on the play bar under the book.')
        self.part_from_sec, self.part_to_sec = QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.part_from_sec, self.part_to_sec):
            sp.setRange(0.0, 0.0)
            sp.setDecimals(1)
            sp.setSingleStep(0.5)
            sp.setSuffix(' s')
        self.part_from_btn, self.part_to_btn = QPushButton('Use slider'), QPushButton('Use slider')
        for b, which in ((self.part_from_btn, 0), (self.part_to_btn, 1)):
            b.setToolTip('Take the time the play bar under the book is on')
            b.clicked.connect(lambda _=False, w=which: self._part_from_slider(w))
        self.part_info = QLabel()
        self.part_info.setObjectName('hint')
        self.part_info.setWordWrap(True)
        g.addWidget(self.part_mode, 0, 0, 1, 4)
        self._part_rows = []
        for r, (lab, turn, sec, btn) in enumerate((('From', self.part_from_turn, self.part_from_sec, self.part_from_btn),
                                                    ('To', self.part_to_turn, self.part_to_sec, self.part_to_btn)), 1):
            label = QLabel(lab)
            g.addWidget(label, r, 0)
            g.addWidget(turn, r, 1)
            g.addWidget(sec, r, 2)
            g.addWidget(btn, r, 3)
            self._part_rows.append((label, turn, sec, btn))
        g.addWidget(self.part_info, 3, 0, 1, 4)
        self.part_mode.currentIndexChanged.connect(self._part_changed)
        for w in (self.part_from_turn, self.part_to_turn, self.part_from_sec, self.part_to_sec):
            w.valueChanged.connect(self._part_changed)
        self._part_total = None
        self._part_changed()
        return box

    def _export_timeline(self):
        """The timeline the video is made from (the live view plays the same one)."""
        if self.live is not None and getattr(self.live, 'timeline', None) is not None:
            return self.live.timeline
        return self._timeline(self._values())

    def _part_limits(self, tl):
        """Fit the boxes to the timeline (number of turns, length) when it changes."""
        n = max(1, len(turn_starts(tl)))
        length = max(0.0, (tl.frames - 1) / float(tl.fps))
        key = (n, round(length, 2))
        if key == self._part_total:
            return
        fresh = self._part_total is None
        self._part_total = key
        for sp in (self.part_from_turn, self.part_to_turn, self.part_from_sec, self.part_to_sec):
            sp.blockSignals(True)
        self.part_from_turn.setRange(1, n)
        self.part_to_turn.setRange(1, n)
        self.part_from_sec.setRange(0.0, length)
        self.part_to_sec.setRange(0.0, length)
        if fresh:
            self.part_to_turn.setValue(n)
            self.part_to_sec.setValue(length)
        for sp in (self.part_from_turn, self.part_to_turn, self.part_from_sec, self.part_to_sec):
            sp.blockSignals(False)

    def _part_changed(self, *_):
        mode = self.part_mode.currentData()
        for label, turn, sec, btn in self._part_rows:
            label.setVisible(mode != 'all')
            turn.setVisible(mode == 'turns')
            sec.setVisible(mode == 'seconds')
            btn.setVisible(mode == 'seconds')
        try:
            tl = self._export_timeline()
        except Exception:
            self.part_info.setText('')
            return
        self._part_limits(tl)
        first, last = self._part_frames(tl)
        fps = float(tl.fps)
        if mode == 'all':
            self.part_info.setText(f'The whole video: {(last + 1) / fps:.1f} s.')
        else:
            self.part_info.setText(f'Exports {first / fps:.1f} s to {last / fps:.1f} s of the animation: '
                                   f'a {(last - first + 1) / fps:.1f} s video ({last - first + 1} frames).')

    def _part_frames(self, tl):
        mode = self.part_mode.currentData()
        if mode == 'turns':
            return export_range(tl, 'turns', self.part_from_turn.value(), self.part_to_turn.value())
        if mode == 'seconds':
            return export_range(tl, 'seconds', self.part_from_sec.value(), self.part_to_sec.value())
        return export_range(tl, 'all', 0, 0)

    def _part_from_slider(self, which):
        tl = self._export_timeline()
        self._part_limits(tl)
        t = self.scrub.value() / float(tl.fps)
        (self.part_from_sec if which == 0 else self.part_to_sec).setValue(t)

    def _build_picture_box(self):
        box = QGroupBox('A picture instead of a video')
        f = QFormLayout(box)
        self.pic_when = QComboBox()
        self.pic_when.addItem('Where the play bar under the book is', 'slider')
        self.pic_when.addItem('The open book after page turn…', 'turn')
        self.pic_turn = QSpinBox()
        self.pic_turn.setRange(0, 999)
        self.pic_turn.setSpecialValueText('none yet (just opened)')
        self.pic_turn.setPrefix('turn ')
        self.pic_turn.setToolTip('The picture shows the pages once this turn has settled.\n'
                                 'The numbers are the marks on the play bar.')
        self.pic_turn.setVisible(False)
        self.pic_when.currentIndexChanged.connect(
            lambda _: self.pic_turn.setVisible(self.pic_when.currentData() == 'turn'))
        btn = QPushButton('Export picture (PNG)')
        btn.setObjectName('accent')
        btn.setToolTip('One PNG with a see-through background, same look and size as the video')
        btn.clicked.connect(lambda: self._export_picture(self._picture_frame()))
        self.pic_btn2 = btn
        f.addRow('Show', self.pic_when)
        f.addRow('', self.pic_turn)
        f.addRow(btn)
        return box

    def _picture_frame(self):
        if self.pic_when.currentData() != 'turn':
            return None
        tl = self._export_timeline()
        n = self.pic_turn.value()
        starts = turn_starts(tl)
        if n <= 0:
            return max(0, starts[0] - 1) if starts else tl.frames - 1
        return export_range(tl, 'turns', min(n, max(1, len(starts))), min(n, max(1, len(starts))))[1]

    def _export_picture(self, frame=None):
        """SPEC-001 item 3: the frame the slider is on (or `frame`), rendered like the video, as one PNG."""
        if self.pages.count() == 0:
            QMessageBox.information(self, APP_NAME, 'Add at least one page image first (or a blank page).')
            return
        v = self._values()
        frame = int(self.scrub.value()) if frame is None else int(frame)
        self._picture_name = (datetime.now().strftime('Picture_%Y-%m-%d_%H-%M-%S')
                              + f'_at_{frame / max(1, int(v["fps"])):.1f}s.png')
        job = self._job(v, self._scratch('picture'), frames=[frame])
        self._start(job, self._picture_done)

    def _picture_done(self, folder):
        self._busy(False)
        made = sorted(Path(folder).glob('frame_*.png'))
        if not made:
            self.status.setText('The picture was not made (Blender saved no image).')
            return
        target = self.output_dir / self._picture_name
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(made[0], target)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f'The picture could not be saved in {self.output_dir}:\n{exc}\n\n'
                                'Choose another folder with "Change..." next to "Save to" in the Export tab.')
            return
        self.last_output = self.output_dir
        self.status.setText(f'Picture saved: {target}')
        self._open_output(self.output_dir)

    def _build_blend_box(self):
        box = QGroupBox('Blender file (to use the book somewhere else)')
        f = QVBoxLayout(box)
        tip = QLabel('A normal Blender file with the pictures inside, to open in Blender or give to an AI '
                     'for another animation. Saved in the same folder as the videos.')
        tip.setObjectName('hint')
        tip.setWordWrap(True)
        f.addWidget(tip)
        self.blend_btns = []
        for text, kind, hint in (
                ('Save the book and its opening', 'design',
                 'Your book design in its exact size, closed and then opening. No page turns, no hands.'),
                ('Save the whole animation', 'animation',
                 'Everything in the timeline: the opening, the page turns, the hands and the camera.')):
            b = QPushButton(text)
            b.setObjectName('accent')
            b.setToolTip(hint)
            b.clicked.connect(lambda _=False, k=kind: self._export_blend(k))
            f.addWidget(b)
            self.blend_btns.append(b)
        return box

    def _export_blend(self, kind):
        """Owner request 2026-12-12: the book (design + opening), or the whole animation, as a .blend."""
        if kind == 'animation' and self.pages.count() == 0:
            QMessageBox.information(self, APP_NAME, 'Add at least one page image first (or a blank page).')
            return
        v = self._values()
        if kind == 'design':
            v = bb.opening_only(v)
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', self._book().get('name') or '').strip(' .') or 'Book'
        self._blend_name = (f'{name} - ' + ('book and opening' if kind == 'design' else 'whole animation')
                            + datetime.now().strftime(' %Y-%m-%d_%H-%M-%S') + '.blend')
        out = self._scratch('blend')
        job = self._job(v, out)
        job.update(blend_path=str(out / 'book.blend'), blend_kind=kind, blend_title=self._book().get('name') or '')
        self._start(job, self._blend_done)

    def _blend_done(self, folder):
        self._busy(False)
        made = Path(folder) / 'book.blend'
        if not made.exists():
            self.status.setText('The Blender file was not made (Blender saved nothing).')
            return
        target = self.output_dir / self._blend_name
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(made), str(target))
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f'The Blender file could not be saved in {self.output_dir}:\n{exc}\n\n'
                                'Choose another folder with "Change..." next to "Save to" in the Export tab.')
            return
        self.last_output = self.output_dir
        self.status.setText(f'Blender file saved: {target}')
        self._open_output(self.output_dir)

    def _render_done(self, folder):
        self._busy(False)
        self.last_output = folder
        self.status.setText(f'Done! Saved in {folder}')
        self._open_output(folder)

    def _choose_output(self):
        d = QFileDialog.getExistingDirectory(self, 'Save videos to', str(self.output_dir))
        if d:
            self.output_dir = Path(d)
            self.settings.setValue('out_dir', d)
            self.out_label.setText(d.replace('/', '\\').replace('\\', '\\\u200b'))

    def _open_output(self, folder=None):
        target = Path(folder or getattr(self, 'last_output', None) or self.output_dir)
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == 'win32':
            subprocess.Popen(['explorer', str(target)])

    # -------------------------------------------------------------- updates
    def _check_updates(self, quiet):
        if self.update_thread and self.update_thread.isRunning():
            return
        self.update_thread = UpdateCheck(manual=not quiet)
        self.update_thread.found.connect(self._offer_update)
        if not quiet:
            self.update_thread.none.connect(lambda msg: QMessageBox.information(self, APP_NAME, msg))
        self.update_thread.start()

    def _offer_update(self, info):
        notes = info['notes'].strip()
        text = f'Version {info["version"]} is available (you have {APP_VERSION}).'
        if not paths.is_installed():
            QMessageBox.information(self, APP_NAME, text + '\n\nYou are running from the source folder; '
                                    'get the new installer from the GitHub releases page.')
            return
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(text + '\n\nInstall it now? The app will close and reopen by itself.')
        if notes:
            box.setDetailedText(notes)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, APP_NAME, 'Please wait for the current render to finish first.')
            return
        self._pending_version = info['version']
        self.dl_dialog = QProgressDialog('Downloading update…', 'Cancel', 0, 100, self)
        self.dl_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.dl_dialog.setAutoClose(False)
        self.dl_thread = UpdateDownload(info)
        self.dl_thread.progress.connect(lambda d, t: self.dl_dialog.setValue(int(100 * d / t) if t else 0))
        self.dl_thread.done.connect(self._install_update)
        self.dl_thread.failed.connect(lambda msg: (self.dl_dialog.close(),
                                                   QMessageBox.warning(self, APP_NAME, f'Update failed: {msg}')))
        self.dl_thread.start()
        self.dl_dialog.show()

    def _install_update(self, path):
        if self.dl_dialog.wasCanceled():
            return
        self.dl_dialog.close()
        self._save_settings()
        self._write_update_marker(self._pending_version)
        updater.run_installer(path)
        QApplication.quit()

    # -------------------------------------------------- update recovery
    def _marker_path(self):
        return paths.user_dir() / 'update.json'

    def _write_update_marker(self, to_version):
        self._marker_path().write_text(json.dumps({'from': APP_VERSION, 'to': to_version}),
                                       encoding='utf-8')

    def _check_recovery(self):
        """On startup, detect a half-finished update and offer to recover."""
        marker = self._marker_path()
        if not marker.exists():
            return
        try:
            info = json.loads(marker.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            marker.unlink(missing_ok=True)
            return
        if info.get('to') == APP_VERSION:
            marker.unlink(missing_ok=True)          # the update finished successfully
            return
        QTimer.singleShot(1500, lambda: self._offer_recovery(info))

    def _offer_recovery(self, info):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(f'The update to version {info.get("to", "?")} did not finish.\n'
                    f'You are still on version {APP_VERSION}.')
        box.setInformativeText('You can try the update again, or keep this version.')
        retry = box.addButton('Try again', QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton('Keep this version', QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is retry:
            self._check_updates(quiet=False)
        else:
            self._marker_path().unlink(missing_ok=True)


def apply_theme(app):
    """One fixed dark theme, so the app looks the same whatever Windows is set to."""
    from PySide6.QtGui import QPalette
    app.setStyle('Fusion')
    p = QPalette()
    for role, col in ((QPalette.ColorRole.Window, '#1A1B1E'), (QPalette.ColorRole.WindowText, '#E6E7EA'),
                      (QPalette.ColorRole.Base, '#222428'), (QPalette.ColorRole.AlternateBase, '#26282C'),
                      (QPalette.ColorRole.Text, '#E6E7EA'), (QPalette.ColorRole.Button, '#26282C'),
                      (QPalette.ColorRole.ButtonText, '#E6E7EA'), (QPalette.ColorRole.Highlight, '#D08A2C'),
                      (QPalette.ColorRole.HighlightedText, '#ffffff'), (QPalette.ColorRole.ToolTipBase, '#2C2C2C'),
                      (QPalette.ColorRole.ToolTipText, '#E6E7EA'), (QPalette.ColorRole.PlaceholderText, '#6E727B')):
        p.setColor(role, QColor(col))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor('#6c6c74'))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor('#6c6c74'))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor('#6c6c74'))
    app.setPalette(p)


def main():
    # WebEngine and the OpenGL viewport can only coexist when they share GL contexts,
    # and this attribute must be set before the QApplication exists.
    app = QApplication.instance()           # already made for the opening screen
    if app is None:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        # Software rendering keeps Chromium's GPU process from fighting the OpenGL viewport.
        os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS', '--disable-gpu')
        app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    apply_theme(app)
    check = (paths.resource_dir() / 'assets' / 'check.svg').as_posix()
    app.setStyleSheet(
        'QCheckBox{spacing:8px}'
        'QCheckBox::indicator{width:15px;height:15px;border:1px solid #7A7E88;border-radius:5px;background:#222428}'
        'QCheckBox::indicator:hover{border-color:#A4A7AF}'
        f'QCheckBox::indicator:checked{{background:#D08A2C;border-color:#D08A2C;image:url("{check}")}}'
        'QCheckBox::indicator:disabled{border-color:#33363C;background:#1A1B1E}')
    try:
        paths.remove_old_install()
    except Exception:
        pass
    w = Studio()
    w.resize(1440, 860)                  # the size it returns to when un-maximized
    w.showMaximized()                    # HENRY II 2026-12-22: opens full screen, like StrokeScribe
    w.raise_(); w.activateWindow()
    if _INTRO is not None:
        QTimer.singleShot(60, _INTRO.finish)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()



