# FILENAME: video_ingestion.py
import os


class VideoIngestionAssetLoader:
    SUPPORTED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

    def __init__(self):
        self.selected_media_path = ""
        self.target_file_extension = ""
        self.video_byte_size = 0
        self.fps = 24.0
        self.frame_count = 0
        self.width = 0
        self.height = 0
        self.source_mode = "UNINITIALIZED"

    def _probe_video_metadata(self, media_path, fallback_fps=24.0, fallback_frames=0):
        fps = float(fallback_fps) if fallback_fps and fallback_fps > 0 else 24.0
        frame_count = max(int(fallback_frames or 0), 0)
        width = 0
        height = 0

        try:
            import cv2  # Optional OpenCV runtime dependency

            cap = cv2.VideoCapture(media_path)
            if cap is not None and cap.isOpened():
                probed_fps = cap.get(cv2.CAP_PROP_FPS)
                probed_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                probed_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                probed_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                if probed_fps and probed_fps > 0:
                    fps = float(probed_fps)
                if probed_frames > 0:
                    frame_count = probed_frames
                if probed_w > 0:
                    width = probed_w
                if probed_h > 0:
                    height = probed_h
            if cap is not None:
                cap.release()
        except Exception:
            pass

        return fps, frame_count, width, height

    def ingest_media_path(self, media_path, fallback_fps=24.0, fallback_frames=0):
        """
        Headless-safe asset registration for ComfyUI and automated pipelines.
        """
        cleaned_path = str(media_path or "").strip()
        if not cleaned_path:
            return {
                "status": "NO_PATH_PROVIDED",
                "absolute_path": "",
                "filename": "",
                "extension": "",
                "byte_size": 0,
                "fps": float(fallback_fps),
                "frame_count": max(int(fallback_frames), 0),
                "width": 0,
                "height": 0,
            }

        abs_path = os.path.abspath(cleaned_path)
        ext = os.path.splitext(abs_path)[1].lower()
        exists = os.path.isfile(abs_path)

        self.selected_media_path = abs_path
        self.target_file_extension = ext
        self.video_byte_size = os.path.getsize(abs_path) if exists else 0
        self.source_mode = "FILE_PATH" if exists else "VIRTUAL_PATH"

        if exists and ext in self.SUPPORTED_EXTENSIONS:
            self.fps, self.frame_count, self.width, self.height = self._probe_video_metadata(
                abs_path, fallback_fps=fallback_fps, fallback_frames=fallback_frames
            )
        else:
            self.fps = float(fallback_fps) if fallback_fps and fallback_fps > 0 else 24.0
            self.frame_count = max(int(fallback_frames), 0)

        status = "LOADED" if exists else "REGISTERED_VIRTUAL"
        print(
            f"🎬 [INGESTION] {status}: {os.path.basename(abs_path)} "
            f"({self.video_byte_size:,} bytes | {self.fps:.2f} fps | {self.frame_count} frames)"
        )
        return {
            "status": status,
            "absolute_path": self.selected_media_path,
            "filename": os.path.basename(self.selected_media_path),
            "extension": self.target_file_extension,
            "byte_size": self.video_byte_size,
            "fps": self.fps,
            "frame_count": self.frame_count,
            "width": self.width,
            "height": self.height,
        }

    def ingest_tensor_batch(self, images, fps=24.0):
        """
        Registers a ComfyUI IMAGE tensor batch (B, H, W, C) without requiring disk video.
        """
        frame_count = 0
        height = 0
        width = 0

        if images is not None and hasattr(images, "shape"):
            shape = tuple(images.shape)
            if len(shape) >= 3:
                frame_count = int(shape[0])
                height = int(shape[1])
                width = int(shape[2])

        self.fps = float(fps) if fps and fps > 0 else 24.0
        self.frame_count = frame_count
        self.width = width
        self.height = height
        self.source_mode = "COMFY_IMAGE_TENSOR"

        return {
            "status": "LOADED_TENSOR_BATCH" if frame_count > 0 else "EMPTY_TENSOR",
            "absolute_path": self.selected_media_path,
            "filename": os.path.basename(self.selected_media_path) if self.selected_media_path else "comfy_tensor_stream",
            "extension": ".tensor",
            "byte_size": 0,
            "fps": self.fps,
            "frame_count": self.frame_count,
            "width": self.width,
            "height": self.height,
        }

    def trigger_native_file_browser(self, parent_window_widget=None):
        """
        Launches a secure OS dialogue overlay only when PyQt6 and an active QApplication exist.
        Falls back cleanly in headless ComfyUI environments.
        """
        try:
            from PyQt6.QtWidgets import QApplication, QFileDialog
        except ImportError:
            print("⚠️ [INGESTION] PyQt6 unavailable in headless mode; skipping native file browser.")
            return {"status": "HEADLESS_UNAVAILABLE", "absolute_path": "", "filename": "", "extension": ""}

        if QApplication.instance() is None:
            print("⚠️ [INGESTION] No active QApplication instance; skipping GUI file dialog.")
            return {"status": "NO_GUI_APP", "absolute_path": "", "filename": "", "extension": ""}

        file_dialog = QFileDialog(parent_window_widget)
        file_dialog.setWindowTitle("🎥 Select Titanus Source Video Asset (.mp4)")
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        file_dialog.setNameFilter("Video Files (*.mp4 *.avi *.mov *.mkv *.webm)")
        file_dialog.setViewMode(QFileDialog.ViewMode.Detail)

        if file_dialog.exec():
            selected_files = file_dialog.selectedFiles()
            if selected_files:
                return self.ingest_media_path(selected_files[0])

        return {"status": "CANCELLED", "absolute_path": "", "filename": "", "extension": ""}