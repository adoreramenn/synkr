import re, subprocess, sys
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import *


def windows_value(key, name):
    """Read a per-user Windows setting; None on other systems or if missing."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except (ImportError, OSError):
        return None


def system_look(app, fallback_accent):
    light = windows_value(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme")
    dark = light == 0 if light is not None else app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    abgr = windows_value(r"Software\Microsoft\Windows\DWM", "AccentColor")
    accent = fallback_accent if abgr is None else QColor(abgr & 255, abgr >> 8 & 255, abgr >> 16 & 255).name()
    return dark, accent


def make_palette(dark, accent):
    window, base, button, text = (("#202020", "#2b2b2b", "#333333", "#f0f0f0") if dark
                                  else ("#f3f3f3", "#ffffff", "#e6e6e6", "#1a1a1a"))
    on_accent = "#000000" if QColor(accent).lightness() > 150 else "#ffffff"
    p = QPalette()
    R = QPalette.ColorRole
    for role, color in ((R.Window, window), (R.Base, base), (R.AlternateBase, window),
                        (R.Button, button), (R.WindowText, text), (R.Text, text),
                        (R.ButtonText, text), (R.ToolTipBase, base), (R.ToolTipText, text),
                        (R.PlaceholderText, "#8a8a8a"), (R.Highlight, accent),
                        (R.HighlightedText, on_accent)):
        p.setColor(role, QColor(color))
    if hasattr(R, "Accent"):
        p.setColor(R.Accent, QColor(accent))
    for role in (R.Text, R.ButtonText, R.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor("#777777"))
    return p


def fmt(seconds):
    cs = round(seconds * 100)
    return f"{cs // 6000:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def parse(stamp):
    m = re.fullmatch(r"\s*(\d+):([0-5]?\d(?:\.\d+)?)\s*", stamp)
    if not m:
        raise ValueError(stamp)
    return int(m[1]) * 60 + float(m[2])


class Aligner(QThread):
    status = Signal(str)
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, song, lines, language, isolate):
        super().__init__()
        self.song, self.lines, self.language, self.isolate = song, lines, language, isolate

    def process(self, audio, device):
        import torch, torchaudio, stable_whisper
        if self.isolate:
            self.status.emit(f"Isolating vocals on {device}… (first run downloads a model)")
            from demucs.apply import apply_model
            from demucs.pretrained import get_model
            # Demucs predates PyTorch's safer loading default; its official model needs the old one
            load = torch.load
            torch.load = lambda *a, **k: load(*a, **{**k, "weights_only": False})
            try:
                demucs = get_model("htdemucs")
            finally:
                torch.load = load
            ref = audio.mean(0)
            mean, std = ref.mean(), ref.std() + 1e-8
            stems = apply_model(demucs, ((audio - mean) / std)[None], device=device, split=True)[0]
            audio = stems[demucs.sources.index("vocals")].cpu() * std + mean
            del demucs, stems
            if device == "cuda":
                torch.cuda.empty_cache()

        mono = torchaudio.functional.resample(audio.mean(0), 44100, 16000)
        self.status.emit(f"Timing lyrics on {device}… (first run downloads a model)")
        model = stable_whisper.load_model("turbo", device=device)
        return model.align(mono, "\n".join(self.lines), language=self.language, original_split=True)

    def run(self):
        try:
            import imageio_ffmpeg, numpy as np, torch
            if torch.cuda.is_available():  # NVIDIA, or AMD through ROCm
                device = "cuda"
            elif hasattr(torch, "xpu") and torch.xpu.is_available():  # Intel
                device = "xpu"
            else:
                device = "cpu"

            self.status.emit("Reading the song…")
            raw = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", self.song,
                 "-f", "f32le", "-ac", "2", "-ar", "44100", "-"],
                capture_output=True, check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            audio = torch.from_numpy(np.frombuffer(raw, np.float32).copy().reshape(-1, 2).T)

            try:
                result = self.process(audio, device)
            except (RuntimeError, NotImplementedError) as e:
                if device == "cpu":
                    raise
                print(f"GPU run failed: {e}")
                self.status.emit("The GPU run failed. Retrying on the CPU…")
                result = self.process(audio, "cpu")
            if result is None or not result.segments:
                raise RuntimeError("Couldn't match these lyrics to the song. Check the lyrics and language.")
            self.done.emit([(seg.start, seg.text.strip()) for seg in result.segments])
        except subprocess.CalledProcessError as e:
            self.failed.emit("Couldn't read the song:\n" + e.stderr.decode(errors="replace"))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class Window(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app, self.song, self.worker, self.look = app, None, None, None
        self.fallback_accent = ("#8b5cf6" if sys.platform.startswith("linux")  # purple
                                else app.palette().color(QPalette.ColorRole.Highlight).name())
        self.setWindowTitle("Lyric Timer")
        self.resize(900, 650)

        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        def row(*widgets):
            h = QHBoxLayout()
            for w in widgets:
                h.addWidget(w)
            layout.addLayout(h)

        def button(label, action):
            b = QPushButton(label)
            b.clicked.connect(action)
            return b

        self.song_label = QLabel("No song chosen")
        self.theme = QComboBox()
        self.theme.addItems(["System", "Dark", "Light"])
        self.theme.currentTextChanged.connect(lambda _: self.apply_theme())
        row(button("Open song", self.open_song), self.song_label, QLabel("Theme"), self.theme)
        layout.itemAt(0).layout().setStretch(1, 1)

        self.lyrics = QPlainTextEdit()
        self.lyrics.setPlaceholderText("Type or paste lyrics here, one line per row.")
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Time", "Line"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(lambda r, c: c == 0 and self.play_from(r))
        split = QSplitter()
        split.addWidget(self.lyrics)
        split.addWidget(self.table)
        split.setSizes([350, 550])
        layout.addWidget(split, 1)

        self.language = QComboBox()
        for name, code in (("English", "en"), ("Spanish", "es"), ("French", "fr"), ("German", "de"),
                           ("Japanese", "ja"), ("Korean", "ko"), ("Portuguese", "pt")):
            self.language.addItem(name, code)
        self.isolate = QCheckBox("Isolate vocals first")
        self.isolate.setChecked(True)
        self.go = button("Time lyrics", self.start)
        row(button("Load lyrics file", self.open_lyrics), QLabel("Language"),
            self.language, self.isolate, self.go)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.sliderMoved.connect(self.player.setPosition)
        self.player.durationChanged.connect(lambda d: self.slider.setMaximum(d))
        self.clock = QLabel(fmt(0))
        self.player.positionChanged.connect(self.tick)
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setRange(0, 100)
        volume.setFixedWidth(110)
        volume.valueChanged.connect(lambda v: self.output.setVolume((v / 100) ** 2))
        volume.setValue(80)
        row(button("Play / pause", self.toggle), self.slider, self.clock, QLabel("Volume"), volume)
        row(button("Set selected line to current time", self.stamp),
            button("Play from selected line", lambda: self.play_from(self.table.currentRow())),
            button("Copy to clipboard", self.copy), button("Save .lrc", self.save))

        self.current = -1
        app.installEventFilter(self)
        self.setAcceptDrops(True)

        self.apply_theme()
        timer = QTimer(self)  # picks up Windows theme/accent changes while open
        timer.timeout.connect(self.apply_theme)
        timer.start(2000)
        self.statusBar().showMessage("Open a song, add lyrics, then select Time lyrics.")

    def apply_theme(self):
        dark, accent = system_look(self.app, self.fallback_accent)
        choice = self.theme.currentText()
        if choice != "System":
            dark = choice == "Dark"
        if (dark, accent) != self.look:
            self.look = (dark, accent)
            self.app.setPalette(make_palette(dark, accent))
            self.paint(self.current, True)

    def open_song(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open song", "", "Audio (*.mp3 *.flac)")
        if path:
            self.load_song(path)

    def load_song(self, path):
        self.song = path
        self.song_label.setText(Path(path).name)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.table.setRowCount(0)
        self.current = -1

    def open_lyrics(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load lyrics", "", "Text (*.txt);;All files (*)")
        if path:
            self.load_lyrics(path)

    def load_lyrics(self, path):
        try:
            data = Path(path).read_bytes()
        except OSError as e:
            QMessageBox.warning(self, "Couldn't open lyrics", str(e))
            return
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
        self.lyrics.setPlainText(text)

    def eventFilter(self, obj, event):
        kinds = (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop)
        if (event.type() in kinds and isinstance(obj, QWidget) and obj.window() is self
                and event.mimeData().hasUrls()):
            event.acceptProposedAction()
            if event.type() == QEvent.Type.Drop:
                for url in event.mimeData().urls():
                    path = url.toLocalFile()
                    ext = Path(path).suffix.lower()
                    if ext in (".mp3", ".flac"):
                        self.load_song(path)
                    elif ext == ".txt":
                        self.load_lyrics(path)
                    else:
                        self.statusBar().showMessage("Drop an MP3, FLAC or TXT file.")
            return True
        return super().eventFilter(obj, event)

    def start(self):
        lines = [l.strip() for l in self.lyrics.toPlainText().splitlines()]
        lines = [l for l in lines if l and not re.fullmatch(r"\[.*\]", l)]  # skip [Chorus] etc.
        if not self.song or not lines:
            self.statusBar().showMessage("Choose a song and add some lyrics first.")
            return
        self.go.setEnabled(False)
        self.worker = Aligner(self.song, lines, self.language.currentData(), self.isolate.isChecked())
        song = self.song
        self.worker.status.connect(self.statusBar().showMessage)
        self.worker.done.connect(lambda rows: self.show_rows(song, rows))
        self.worker.failed.connect(lambda msg: (self.statusBar().showMessage("Timing failed."),
                                                QMessageBox.warning(self, "Timing failed", msg)))
        self.worker.finished.connect(lambda: self.go.setEnabled(True))
        self.worker.start()

    def show_rows(self, song, rows):
        if song != self.song:
            return
        self.table.setRowCount(0)
        self.current = -1
        self.table.setRowCount(len(rows))
        for i, (start, text) in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(fmt(start)))
            self.table.setItem(i, 1, QTableWidgetItem(text))
        self.statusBar().showMessage("Done. Play the song and fix any lines that are off.")

    def toggle(self):
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.player.pause() if playing else self.player.play()

    def tick(self, ms):
        self.slider.setValue(ms)
        self.clock.setText(fmt(ms / 1000))
        self.highlight(ms / 1000)

    def highlight(self, now):
        best, best_start = -1, -1.0
        for i in range(self.table.rowCount()):
            try:
                start = parse(self.table.item(i, 0).text())
            except (ValueError, AttributeError):
                continue
            if best_start <= start <= now + 0.01:
                best, best_start = i, start
        if best == self.current:
            return
        self.paint(self.current, False)
        self.current = best
        self.paint(best, True)
        if best >= 0:
            self.table.scrollToItem(self.table.item(best, 0))

    def paint(self, row, on):
        for col in range(2):
            item = self.table.item(row, col)
            if item:
                color = QColor(self.look[1])
                color.setAlpha(90)
                item.setData(Qt.ItemDataRole.BackgroundRole, color if on else None)
                font = item.font()
                font.setBold(on)
                item.setFont(font)

    def play_from(self, row):
        item = self.table.item(row, 0)
        if item:
            try:
                self.player.setPosition(int(parse(item.text()) * 1000))
                self.player.play()
            except ValueError:
                self.statusBar().showMessage("Times need to look like 01:23.45")

    def stamp(self):
        row = self.table.currentRow()
        if self.table.item(row, 0):
            self.table.item(row, 0).setText(fmt(self.player.position() / 1000))
            self.table.selectRow(min(row + 1, self.table.rowCount() - 1))

    def build_lrc(self):
        if not self.table.rowCount():
            self.statusBar().showMessage("No timed lyrics yet.")
            return None
        try:
            return "".join(f"[{fmt(parse(self.table.item(i, 0).text()))}]{self.table.item(i, 1).text()}\n"
                           for i in range(self.table.rowCount()))
        except ValueError as e:
            self.statusBar().showMessage(f"Fix this time (use 01:23.45): {e}")
            return None

    def copy(self):
        lrc = self.build_lrc()
        if lrc:
            self.app.clipboard().setText(lrc)
            self.statusBar().showMessage("Copied to clipboard.")

    def save(self):
        lrc = self.build_lrc()
        if not lrc:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save lyrics", str(Path(self.song).with_suffix(".lrc")), "LRC (*.lrc)")
        if path:
            try:
                Path(path).write_text(lrc, encoding="utf-8")
                self.statusBar().showMessage(f"Saved {path}")
            except OSError as e:
                QMessageBox.warning(self, "Couldn't save", str(e))

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.statusBar().showMessage("Still timing. Close the window after it finishes.")
            event.ignore()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = Window(app)
    window.show()
    sys.exit(app.exec())
