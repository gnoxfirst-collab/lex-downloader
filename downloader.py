import os
import sys
from pathlib import Path

from PySide6.QtCore import QThread, Signal
import yt_dlp


_DOWNLOAD_DIR = None


def downloads_directory():
    global _DOWNLOAD_DIR
    if _DOWNLOAD_DIR:
        return Path(_DOWNLOAD_DIR).expanduser()
    return Path.home() / "Downloads" / "LEX Downloader"


def set_download_directory(path):
    global _DOWNLOAD_DIR
    _DOWNLOAD_DIR = str(Path(path).expanduser())


def human_size(value):
    if value is None:
        return "—"
    value = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024:
            return f"{value:.1f} {unit}/s"
        value /= 1024
    return f"{value:.1f} TB/s"


def human_eta(seconds):
    if seconds is None:
        return "Calculating…"
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02}:{minutes:02}:{secs:02}"
    return f"{minutes:02}:{secs:02}"


class DownloadWorker(QThread):
    progress = Signal(int, dict)
    finished_download = Signal(int, str)
    failed = Signal(int, str)

    def __init__(self, url, format_id, download_type, task_id):
        super().__init__()
        self.url = url
        self.format_id = format_id
        self.download_type = download_type
        self.task_id = task_id

    def run(self):
        try:
            folder = downloads_directory()
            folder.mkdir(parents=True, exist_ok=True)

            def hook(data):
                state = data.get("status")
                if state == "downloading":
                    total = data.get("total_bytes") or data.get("total_bytes_estimate")
                    downloaded = data.get("downloaded_bytes") or 0
                    percent = (downloaded / total * 100) if total else 0
                    payload = {
                        "percent": percent,
                        "speed": human_size(data.get("speed")),
                        "eta": human_eta(data.get("eta")),
                        "status": "Downloading",
                    }
                    self.progress.emit(self.task_id, payload)
                elif state == "finished":
                    self.progress.emit(self.task_id, {
                        "percent": 100.0,
                        "speed": "—",
                        "eta": "Processing…",
                        "status": "Processing",
                    })

            ffmpeg_exists = shutil_which("ffmpeg") is not None

            if self.download_type == "MP3":
                if not ffmpeg_exists:
                    raise RuntimeError(
                        "MP3 conversion requires FFmpeg. Install FFmpeg and restart LEX Downloader."
                    )
                options = {
                    "format": "bestaudio/best",
                    "outtmpl": str(folder / "%(title).180B.%(ext)s"),
                    "noplaylist": True,
                    "quiet": True,
                    "progress_hooks": [hook],
                    "postprocessors": [{
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }],
                }
            else:
                # Prefer the selected format. If it is a combined audio/video format,
                # no external merge is needed. Otherwise choose a combined MP4 format.
                selected = self.format_id or "best[ext=mp4]/best"
                options = {
                    "format": f"{selected}/best[ext=mp4]/best",
                    "outtmpl": str(folder / "%(title).180B.%(ext)s"),
                    "noplaylist": True,
                    "quiet": True,
                    "progress_hooks": [hook],
                }

            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([self.url])

            # Find the most recently modified output in the destination folder.
            candidates = [p for p in folder.iterdir() if p.is_file()]
            latest = max(candidates, key=lambda p: p.stat().st_mtime) if candidates else folder
            self.finished_download.emit(self.task_id, str(latest))

        except Exception as exc:
            self.failed.emit(self.task_id, str(exc))


def shutil_which(name):
    import shutil
    return shutil.which(name)
