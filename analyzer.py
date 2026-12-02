import yt_dlp


class VideoAnalyzer:
    @staticmethod
    def format_size(size):
        if not size:
            return "Unknown"
        size = float(size)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    @staticmethod
    def format_duration(seconds):
        if seconds is None:
            return "Unknown"
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"

    @staticmethod
    def analyze(url):
        options = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 25,
        }
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)

        formats = []
        for item in info.get("formats", []):
            has_video = item.get("vcodec") not in (None, "none")
            has_audio = item.get("acodec") not in (None, "none")
            if has_video and has_audio:
                size = item.get("filesize") or item.get("filesize_approx")
                formats.append({
                    "id": item.get("format_id"),
                    "type": "MP4",
                    "quality": f"{item.get('height') or '?'}p",
                    "size_text": VideoAnalyzer.format_size(size),
                })

        preview_url = None
        for item in reversed(info.get("formats", [])):
            if (
                item.get("vcodec") not in (None, "none")
                and item.get("acodec") not in (None, "none")
                and item.get("url")
            ):
                preview_url = item["url"]
                break

        if not preview_url:
            preview_url = info.get("url")

        return {
            "title": info.get("title") or "Unknown",
            "duration": VideoAnalyzer.format_duration(info.get("duration")),
            "uploader": info.get("uploader") or "Unknown",
            "formats": formats,
            "preview_url": preview_url,
        }
