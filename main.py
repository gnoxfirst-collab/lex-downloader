import os
import sys
import re
import shutil
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QProgressBar,
    QMessageBox, QStackedWidget, QFrame, QTableWidget,
    QTableWidgetItem, QHeaderView, QSlider, QFileDialog
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from analyzer import VideoAnalyzer
from downloader import DownloadWorker, downloads_directory


THEMES = {
    "Obsidian Silver": {
        "bg": "#090A0C", "panel": "#14171B", "panel2": "#1B2026",
        "text": "#F1F3F5", "muted": "#929BA6", "accent": "#C5CDD6",
        "border": "#303842", "button_text": "#101317"
    },
    "Midnight Blue": {
        "bg": "#0A1220", "panel": "#111D30", "panel2": "#192A43",
        "text": "#EDF4FF", "muted": "#91A6C2", "accent": "#78AFFF",
        "border": "#29415F", "button_text": "#081321"
    },
    "Royal Purple": {
        "bg": "#130D1B", "panel": "#21162D", "panel2": "#2C1D3D",
        "text": "#F7F0FF", "muted": "#B5A1C8", "accent": "#C49AFF",
        "border": "#49335F", "button_text": "#160D20"
    },
    "Emerald Dark": {
        "bg": "#081611", "panel": "#10231B", "panel2": "#183328",
        "text": "#EDFFF5", "muted": "#91B6A2", "accent": "#68D5A0",
        "border": "#2A5942", "button_text": "#07160F"
    },
    "Crimson Black": {
        "bg": "#190D10", "panel": "#281519", "panel2": "#391D24",
        "text": "#FFF1F3", "muted": "#C19AA1", "accent": "#F08091",
        "border": "#61313D", "button_text": "#1B090D"
    },
    "Pure White": {
        "bg": "#F0F2F5", "panel": "#FFFFFF", "panel2": "#E6E9EE",
        "text": "#171A20", "muted": "#626B78", "accent": "#606C7A",
        "border": "#CDD2DA", "button_text": "#FFFFFF"
    },
}


def app_stylesheet(theme_name):
    t = THEMES.get(theme_name, THEMES["Obsidian Silver"])
    return f"""
    QMainWindow, QWidget {{
        background: {t['bg']};
        color: {t['text']};
        font-family: Segoe UI;
        font-size: 13px;
    }}
    QFrame#Panel, QFrame#Sidebar {{
        background: {t['panel']};
        border: 1px solid {t['border']};
        border-radius: 14px;
    }}
    QLabel#Logo {{
        font-size: 30px; font-weight: 900; letter-spacing: 7px;
        color: {t['text']};
    }}
    QLabel#Muted {{ color: {t['muted']}; }}
    QLabel#PageTitle {{ font-size: 24px; font-weight: 750; }}
    QLineEdit, QComboBox {{
        background: {t['panel2']}; color: {t['text']};
        border: 1px solid {t['border']}; border-radius: 9px;
        padding: 11px;
        selection-background-color: {t['accent']};
    }}
    QComboBox QAbstractItemView {{
        background: {t['panel']}; color: {t['text']};
        selection-background-color: {t['accent']};
    }}
    QPushButton {{
        background: {t['panel2']}; color: {t['text']};
        border: 1px solid {t['border']}; border-radius: 9px;
        padding: 10px 15px; font-weight: 650;
    }}
    QPushButton:hover {{ border: 1px solid {t['accent']}; }}
    QPushButton#Primary {{
        background: {t['accent']}; color: {t['button_text']};
        border: 1px solid {t['accent']}; font-weight: 800;
    }}
    QPushButton#Nav {{
        text-align: left; padding: 12px; background: transparent;
        border: 1px solid transparent;
    }}
    QPushButton#Nav:checked {{
        background: {t['panel2']}; border: 1px solid {t['border']};
    }}
    QProgressBar {{
        background: {t['panel2']}; border: 0; border-radius: 6px;
        height: 11px; color: {t['text']}; text-align: center;
    }}
    QProgressBar::chunk {{
        background: {t['accent']}; border-radius: 6px;
    }}
    QTableWidget {{
        background: {t['panel']}; alternate-background-color: {t['panel2']};
        border: 1px solid {t['border']}; border-radius: 10px;
        gridline-color: {t['border']}; color: {t['text']};
    }}
    QHeaderView::section {{
        background: {t['panel2']}; color: {t['text']};
        padding: 9px; border: 0; font-weight: 700;
    }}
    QSlider::groove:horizontal {{ height: 5px; background: {t['panel2']}; }}
    QSlider::handle:horizontal {{
        background: {t['accent']}; width: 13px; margin: -5px 0;
        border-radius: 6px;
    }}
    """


class AnalyzeWorker(QThread):
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            self.done.emit(VideoAnalyzer.analyze(self.url))
        except Exception as exc:
            self.failed.emit(str(exc))


class LEXDownloader(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LEX Downloader")
        self.resize(1320, 880)
        self.setMinimumSize(1050, 700)

        self.theme_name = "Obsidian Silver"
        self.video_info = None
        self.current_url = ""
        self.analyzer_thread = None
        self.download_workers = []
        self.download_rows = {}
        self.download_counter = 0
        self.is_video_fullscreen = False

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(0.75)

        self.build_ui()
        self.apply_theme()
        self.load_download_history()

        self.fullscreen_shortcut = QShortcut(QKeySequence("F11"), self)
        self.fullscreen_shortcut.setContext(Qt.ApplicationShortcut)
        self.fullscreen_shortcut.activated.connect(self.toggle_video_fullscreen)
        self.escape_shortcut = QShortcut(QKeySequence("Escape"), self)
        self.escape_shortcut.setContext(Qt.ApplicationShortcut)
        self.escape_shortcut.activated.connect(self.exit_video_fullscreen)

    def build_ui(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(18, 18, 18, 18)
        root_layout.setSpacing(16)
        self.setCentralWidget(root)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 20, 16, 18)
        side.setSpacing(10)

        logo = QLabel("LEX")
        logo.setObjectName("Logo")
        side.addWidget(logo)
        tagline = QLabel("DOWNLOADER STUDIO")
        tagline.setObjectName("Muted")
        side.addWidget(tagline)
        side.addSpacing(25)

        self.nav_home = self.nav_button("⌂   Home", 0)
        self.nav_downloads = self.nav_button("↓   Downloads", 1)
        self.nav_settings = self.nav_button("⚙   Settings", 2)
        side.addWidget(self.nav_home)
        side.addWidget(self.nav_downloads)
        side.addWidget(self.nav_settings)
        side.addStretch()

        folder_label = QLabel("SAVE LOCATION")
        folder_label.setObjectName("Muted")
        side.addWidget(folder_label)
        self.folder_label = QLabel(str(downloads_directory()))
        self.folder_label.setWordWrap(True)
        self.folder_label.setObjectName("Muted")
        side.addWidget(self.folder_label)

        self.pages = QStackedWidget()
        self.home_page = self.create_home_page()
        self.downloads_page = self.create_downloads_page()
        self.settings_page = self.create_settings_page()
        self.pages.addWidget(self.home_page)
        self.pages.addWidget(self.downloads_page)
        self.pages.addWidget(self.settings_page)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.pages, 1)
        self.nav_home.setChecked(True)

    def nav_button(self, text, index):
        btn = QPushButton(text)
        btn.setObjectName("Nav")
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self.navigate(index))
        return btn

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.nav_home.setChecked(index == 0)
        self.nav_downloads.setChecked(index == 1)
        self.nav_settings.setChecked(index == 2)

    def page_shell(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(14)
        title_label = QLabel(title)
        title_label.setObjectName("PageTitle")
        sub = QLabel(subtitle)
        sub.setObjectName("Muted")
        layout.addWidget(title_label)
        layout.addWidget(sub)
        return page, layout

    def create_home_page(self):
        page, layout = self.page_shell(
            "Video downloader",
            "Paste a public video link, preview it, then choose your format."
        )

        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste video URL here...")
        self.analyze_button = QPushButton("ANALYZE")
        self.analyze_button.setObjectName("Primary")
        self.analyze_button.clicked.connect(self.analyze_video)
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.analyze_button)
        layout.addLayout(url_row)

        self.video_panel = QFrame()
        self.video_panel.setObjectName("Panel")
        video_layout = QVBoxLayout(self.video_panel)
        video_layout.setContentsMargins(10, 10, 10, 10)
        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(340)
        self.video_widget.setStyleSheet("background:#000000; border-radius:10px;")
        self.player.setVideoOutput(self.video_widget)
        video_layout.addWidget(self.video_widget, 1)
        controls = QHBoxLayout()
        self.play_button = QPushButton("▶ Play")
        self.pause_button = QPushButton("Ⅱ Pause")
        self.stop_button = QPushButton("■ Stop")
        self.play_button.clicked.connect(self.player.play)
        self.pause_button.clicked.connect(self.player.pause)
        self.stop_button.clicked.connect(self.player.stop)
        controls.addWidget(self.play_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        controls.addStretch()
        volume_label = QLabel("Volume")
        volume_label.setObjectName("Muted")
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(75)
        self.volume_slider.setFixedWidth(110)
        self.volume_slider.valueChanged.connect(
            lambda value: self.audio.setVolume(value / 100)
        )
        controls.addWidget(volume_label)
        controls.addWidget(self.volume_slider)
        video_layout.addLayout(controls)
        layout.addWidget(self.video_panel, 1)

        self.video_title = QLabel("Your video title will appear here")
        self.video_title.setStyleSheet("font-size:17px; font-weight:700;")
        self.video_details = QLabel("Duration: —     •     Channel: —")
        self.video_details.setObjectName("Muted")
        layout.addWidget(self.video_title)
        layout.addWidget(self.video_details)

        download_row = QHBoxLayout()
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("Analyze a video to see qualities")
        self.type_combo = QComboBox()
        self.type_combo.addItems(["MP4", "MP3"])
        self.download_button = QPushButton("DOWNLOAD")
        self.download_button.setObjectName("Primary")
        self.download_button.clicked.connect(self.start_download)
        download_row.addWidget(self.quality_combo, 2)
        download_row.addWidget(self.type_combo)
        download_row.addWidget(self.download_button)
        layout.addLayout(download_row)

        self.home_status = QLabel("Ready")
        self.home_status.setObjectName("Muted")
        layout.addWidget(self.home_status)
        return page

    def create_downloads_page(self):
        page, layout = self.page_shell(
            "Downloads",
            "Monitor active tasks, completed files, speed and estimated time remaining."
        )
        top = QHBoxLayout()
        self.downloads_folder_button = QPushButton("Open downloads folder")
        self.downloads_folder_button.clicked.connect(self.open_download_folder)
        top.addStretch()
        top.addWidget(self.downloads_folder_button)
        layout.addLayout(top)

        self.download_table = QTableWidget(0, 5)
        self.download_table.setHorizontalHeaderLabels(
            ["File", "Progress", "Speed", "Time left", "Status"]
        )
        self.download_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        for col in range(1, 5):
            self.download_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeToContents
            )
        self.download_table.setAlternatingRowColors(True)
        self.download_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.download_table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.download_table, 1)
        return page

    def create_settings_page(self):
        page, layout = self.page_shell(
            "Settings",
            "Personalize the look and manage where LEX saves your downloads."
        )
        theme_panel = QFrame()
        theme_panel.setObjectName("Panel")
        theme_layout = QVBoxLayout(theme_panel)
        theme_title = QLabel("Appearance")
        theme_title.setStyleSheet("font-size:17px; font-weight:700;")
        theme_layout.addWidget(theme_title)
        theme_desc = QLabel("Choose a premium color theme for the whole application.")
        theme_desc.setObjectName("Muted")
        theme_layout.addWidget(theme_desc)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(list(THEMES.keys()))
        self.theme_combo.setCurrentText(self.theme_name)
        self.theme_combo.currentTextChanged.connect(self.change_theme)
        theme_layout.addWidget(self.theme_combo)
        layout.addWidget(theme_panel)

        folder_panel = QFrame()
        folder_panel.setObjectName("Panel")
        folder_layout = QVBoxLayout(folder_panel)
        folder_title = QLabel("Download location")
        folder_title.setStyleSheet("font-size:17px; font-weight:700;")
        folder_layout.addWidget(folder_title)
        self.settings_folder_label = QLabel(str(downloads_directory()))
        self.settings_folder_label.setWordWrap(True)
        self.settings_folder_label.setObjectName("Muted")
        folder_layout.addWidget(self.settings_folder_label)
        change_folder = QPushButton("Choose folder")
        change_folder.clicked.connect(self.choose_download_folder)
        folder_layout.addWidget(change_folder, alignment=Qt.AlignLeft)
        layout.addWidget(folder_panel)
        layout.addStretch()
        return page

    def apply_theme(self):
        self.setStyleSheet(app_stylesheet(self.theme_name))

    def change_theme(self, name):
        if name in THEMES:
            self.theme_name = name
            self.apply_theme()

    def analyze_video(self):
        url = self.url_input.text().strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            QMessageBox.warning(self, "LEX Downloader", "Invalid URL")
            return
        self.current_url = url
        self.analyze_button.setEnabled(False)
        self.home_status.setText("Analyzing video...")
        self.quality_combo.clear()
        self.quality_combo.addItem("Loading qualities...")
        self.analyzer_thread = AnalyzeWorker(url)
        self.analyzer_thread.done.connect(self.analysis_done)
        self.analyzer_thread.failed.connect(self.analysis_failed)
        self.analyzer_thread.start()

    def analysis_done(self, info):
        self.analyze_button.setEnabled(True)
        self.video_info = info
        self.video_title.setText(info.get("title") or "Untitled video")
        self.video_details.setText(
            f"Duration: {info.get('duration', 'Unknown')}    •    "
            f"Channel: {info.get('uploader', 'Unknown')}"
        )
        self.quality_combo.clear()
        video_formats = info.get("formats", [])
        for fmt in video_formats:
            if fmt.get("type") == "MP4":
                label = (
                    f"{fmt.get('quality', '?')}  •  "
                    f"{fmt.get('size_text', 'Unknown')}  •  "
                    f"ID {fmt.get('id')}"
                )
                self.quality_combo.addItem(label, fmt)
        if self.quality_combo.count() == 0:
            self.quality_combo.addItem("Best available MP4")
        preview = info.get("preview_url")
        if preview:
            self.player.setSource(QUrl(preview))
            self.home_status.setText("Video analyzed. Press Play to preview.")
        else:
            self.home_status.setText("Analyzed. Preview is not available for this source.")

    def analysis_failed(self, message):
        self.analyze_button.setEnabled(True)
        self.home_status.setText("Analysis failed")
        QMessageBox.warning(self, "LEX Downloader", "Could not analyze this URL.\n\n" + message)

    def start_download(self):
        if not self.current_url:
            QMessageBox.information(self, "LEX Downloader", "Analyze a video first.")
            return

        kind = self.type_combo.currentText()
        selected = self.quality_combo.currentData()
        format_id = selected.get("id") if isinstance(selected, dict) else None

        if kind == "MP4" and not format_id:
            format_id = "best[ext=mp4]/best"

        self.download_counter += 1
        row = self.download_table.rowCount()
        self.download_table.insertRow(row)
        title = self.video_info.get("title", "Video") if self.video_info else "Video"
        self.download_table.setItem(row, 0, QTableWidgetItem(title))
        self.download_table.setItem(row, 1, QTableWidgetItem("0%"))
        self.download_table.setItem(row, 2, QTableWidgetItem("—"))
        self.download_table.setItem(row, 3, QTableWidgetItem("Calculating…"))
        self.download_table.setItem(row, 4, QTableWidgetItem("Queued"))
        self.download_rows[self.download_counter] = row

        self.navigate(1)
        worker = DownloadWorker(
            self.current_url, format_id, kind, self.download_counter
        )
        worker.progress.connect(self.update_download_progress)
        worker.finished_download.connect(self.download_finished)
        worker.failed.connect(self.download_failed)
        self.download_workers.append(worker)
        self.home_status.setText("Download started.")
        worker.start()

    def update_download_progress(self, task_id, data):
        row = self.download_rows.get(task_id)
        if row is None:
            return
        percent = data.get("percent", 0)
        speed = data.get("speed", "—")
        eta = data.get("eta", "Calculating…")
        status = data.get("status", "Downloading")
        self.download_table.item(row, 1).setText(f"{percent:.1f}%")
        self.download_table.item(row, 2).setText(speed)
        self.download_table.item(row, 3).setText(eta)
        self.download_table.item(row, 4).setText(status)

    def download_finished(self, task_id, file_path):
        row = self.download_rows.get(task_id)
        if row is not None:
            self.download_table.item(row, 1).setText("100%")
            self.download_table.item(row, 2).setText("—")
            self.download_table.item(row, 3).setText("00:00")
            self.download_table.item(row, 4).setText("Completed")
            self.download_table.item(row, 0).setText(Path(file_path).name)
        QMessageBox.information(
            self, "LEX Downloader",
            "Download completed!\n\nSaved to:\n" + file_path
        )

    def download_failed(self, task_id, message):
        row = self.download_rows.get(task_id)
        if row is not None:
            self.download_table.item(row, 4).setText("Failed")
            self.download_table.item(row, 3).setText("—")
        QMessageBox.warning(self, "Download failed", message)

    def load_download_history(self):
        # The table is a live session monitor. Previously downloaded files remain in
        # the Windows Downloads/LEX Downloader folder.
        pass

    def open_download_folder(self):
        folder = downloads_directory()
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform.startswith("win"):
            os.startfile(str(folder))
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(folder)])

    def choose_download_folder(self):
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose download folder", str(downloads_directory())
        )
        if chosen:
            from downloader import set_download_directory
            set_download_directory(chosen)
            self.folder_label.setText(chosen)
            self.settings_folder_label.setText(chosen)

    def toggle_video_fullscreen(self):
        if self.is_video_fullscreen:
            self.exit_video_fullscreen()
        else:
            self.is_video_fullscreen = True
            self.video_widget.setParent(None)
            self.video_widget.showFullScreen()

    def exit_video_fullscreen(self):
        if self.is_video_fullscreen:
            self.is_video_fullscreen = False
            self.video_widget.showNormal()
            self.video_widget.setParent(self.video_panel.layout().parentWidget())
            self.video_panel.layout().insertWidget(0, self.video_widget)
            self.video_widget.show()

    def closeEvent(self, event):
        self.player.stop()
        for worker in self.download_workers:
            if worker.isRunning():
                worker.wait(1500)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("LEX Downloader")
    window = LEXDownloader()
    window.show()
    sys.exit(app.exec())
