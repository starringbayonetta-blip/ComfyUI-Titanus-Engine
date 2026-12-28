# FILENAME: video_playback_controls.py
import threading
import time


class VideoPlaybackControls:
    def __init__(self, fps=24.0, total_frames=0):
        self._lock = threading.Lock()
        self.is_playing = False
        self.current_frame = 0
        self.fps = max(float(fps), 1.0)
        self.total_frames = max(int(total_frames), 0)
        self.current_timestamp_sec = 0.0
        self.is_holding_frame = False
        self.active_hold_reason = ""
        self.last_state_change_epoch = time.time()

    def configure_timeline(self, fps, total_frames):
        with self._lock:
            self.fps = max(float(fps), 1.0)
            self.total_frames = max(int(total_frames), 0)
            if self.total_frames > 0:
                self.current_frame = min(max(self.current_frame, 0), self.total_frames - 1)
            else:
                self.current_frame = 0
            self.current_timestamp_sec = round(self.current_frame / self.fps, 6)
            return {
                "fps": self.fps,
                "total_frames": self.total_frames,
                "current_frame": self.current_frame,
            }

    def set_playback_state(self, state_command):
        """
        Background OpenCV playback states driven on an isolated thread.
        """
        cmd = str(state_command or "").strip().upper()
        with self._lock:
            if cmd == "PLAY":
                self.is_playing = True
            elif cmd == "PAUSE":
                self.is_playing = False
            elif cmd == "STOP":
                self.is_playing = False
                self.current_frame = 0
                self.current_timestamp_sec = 0.0
                self.is_holding_frame = False
                self.active_hold_reason = ""
            self.last_state_change_epoch = time.time()
            return self.is_playing

    def sync_timeline_scrub(self, manual_frame_number):
        """
        Frame-scrubbing parameter synchronization link for image layers.
        """
        with self._lock:
            target = int(manual_frame_number)
            if self.total_frames > 0:
                target = min(max(target, 0), self.total_frames - 1)
            else:
                target = max(target, 0)
            self.current_frame = target
            self.current_timestamp_sec = round(self.current_frame / self.fps, 6)
            return self.current_frame

    def apply_pacing_step(self, paced_frame_entry):
        """
        Synchronizes playback pointer and hold flags with a single frame entry
        produced by EaseInPacingCurve.
        """
        with self._lock:
            frame_idx = int(paced_frame_entry.get("paced_frame_index", self.current_frame))
            if self.total_frames > 0:
                frame_idx = min(max(frame_idx, 0), self.total_frames - 1)
            self.current_frame = frame_idx
            self.current_timestamp_sec = round(self.current_frame / self.fps, 6)
            self.is_holding_frame = bool(paced_frame_entry.get("is_held_frame", False))
            self.active_hold_reason = str(paced_frame_entry.get("hold_reason", ""))
            return self.get_playback_snapshot_unlocked()

    def frame_to_timestamp(self, frame_index):
        with self._lock:
            return round(max(int(frame_index), 0) / self.fps, 6)

    def get_playback_snapshot_unlocked(self):
        progress = 0.0
        if self.total_frames > 1:
            progress = round(self.current_frame / float(self.total_frames - 1), 6)
        return {
            "is_playing": self.is_playing,
            "current_frame": self.current_frame,
            "total_frames": self.total_frames,
            "fps": self.fps,
            "current_timestamp_sec": self.current_timestamp_sec,
            "normalized_progress": progress,
            "is_holding_frame": self.is_holding_frame,
            "active_hold_reason": self.active_hold_reason,
        }

    def get_playback_snapshot(self):
        with self._lock:
            return self.get_playback_snapshot_unlocked()