# FILENAME: frame_buffer.py
from __future__ import annotations
from typing import Any, Dict, Optional, Tuple
import numpy as np


class HighSpeedVideoFrameBuffer:
    """
    Caches video frame pixel slices strictly in CPU RAM (never GPU VRAM)
    so high-frame-count timelines stay responsive within a 6GB VRAM ceiling.
    """

    def __init__(self, total_frames: int = 1001) -> None:
        self.total_frames = max(1, int(total_frames))
        self.ram_cache_registry: Dict[int, np.ndarray] = {}
        self.is_buffer_primed = False
        self.source_filename: str = ""
        self.frame_shape: Tuple[int, int, int] = (100, 100, 3)

    def allocate_high_speed_ram_slots(
        self,
        source_filename: str,
        frame_shape: Tuple[int, int, int] = (100, 100, 3),
        preallocate_zeros: bool = True,
    ) -> bool:
        """
        Allocates uncompressed pixel slots straight inside high-speed CPU memory.
        """
        self.ram_cache_registry.clear()
        self.source_filename = str(source_filename)
        self.frame_shape = (int(frame_shape[0]), int(frame_shape[1]), int(frame_shape[2]))

        if preallocate_zeros:
            for frame_idx in range(self.total_frames):
                self.ram_cache_registry[frame_idx] = np.zeros(self.frame_shape, dtype=np.uint8)

        self.is_buffer_primed = True
        print(f"[RAM BUFFER] Pre-cached {len(self.ram_cache_registry)} frames for: {self.source_filename}")
        return self.is_buffer_primed

    def _to_cpu_uint8_array(self, frame_data: Any) -> np.ndarray:
        """Safely detaches PyTorch tensors (if supplied) to CPU uint8 NumPy arrays."""
        if hasattr(frame_data, "detach"):
            arr = frame_data.detach().cpu().numpy()
        else:
            arr = np.asarray(frame_data)

        if arr.dtype != np.uint8:
            if np.issubdtype(arr.dtype, np.floating) and arr.max() <= 1.0:
                arr = np.clip(arr * 255.0, 0.0, 255.0).astype(np.uint8)
            else:
                arr = np.clip(arr, 0, 255).astype(np.uint8)
        return np.ascontiguousarray(arr)

    def store_cached_pixel_slice(self, frame_index: int, frame_data: Any) -> None:
        idx = int(frame_index)
        arr = self._to_cpu_uint8_array(frame_data)
        self.ram_cache_registry[idx] = arr
        if arr.ndim == 3:
            self.frame_shape = (arr.shape[0], arr.shape[1], arr.shape[2])
        self.is_buffer_primed = True

    def prime_from_batch(self, source_filename: str, frame_batch: Any) -> int:
        """
        Ingests a ComfyUI IMAGE batch (B, H, W, C) directly into CPU RAM slots.
        """
        self.ram_cache_registry.clear()
        self.source_filename = str(source_filename)

        if hasattr(frame_batch, "detach"):
            batch_np = frame_batch.detach().cpu().numpy()
        else:
            batch_np = np.asarray(frame_batch)

        if batch_np.ndim == 3:
            batch_np = batch_np[np.newaxis, ...]

        self.total_frames = int(batch_np.shape[0])
        for idx in range(self.total_frames):
            self.store_cached_pixel_slice(idx, batch_np[idx])

        self.is_buffer_primed = self.total_frames > 0
        return self.total_frames

    def fetch_cached_pixel_slice(self, current_frame_index: int) -> Optional[np.ndarray]:
        if not self.is_buffer_primed:
            return None
        idx = int(current_frame_index)
        if idx in self.ram_cache_registry:
            return self.ram_cache_registry[idx]
        if self.ram_cache_registry:
            clamped = max(0, min(idx, max(self.ram_cache_registry.keys())))
            return self.ram_cache_registry.get(clamped)
        return None

    def get_ram_usage_mb(self) -> float:
        total_bytes = sum(arr.nbytes for arr in self.ram_cache_registry.values())
        return round(total_bytes / (1024.0 * 1024.0), 4)

    def clear_buffer(self) -> None:
        self.ram_cache_registry.clear()
        self.is_buffer_primed = False