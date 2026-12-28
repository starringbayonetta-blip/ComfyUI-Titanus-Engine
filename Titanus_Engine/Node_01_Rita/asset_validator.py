import os


class TitanusAssetValidator:
    def __init__(self):
        # Set strict production standard limits for a commercial workstation
        self.supported_extensions = [".mp4", ".avi", ".mov", ".mkv"]
        self.supported_image_extensions = [".png", ".jpg", ".jpeg", ".webp", ".tiff"]
        self.maximum_allowable_size_bytes = 2 * 1024 * 1024 * 1024  # Strict 2GB File Ceiling
        self.maximum_image_size_bytes = 256 * 1024 * 1024          # 256MB Image Ceiling

    def validate_incoming_video_container(self, absolute_file_path):
        """
        Runs a structural file pass to verify video asset safety before letting data hit RAM blocks.
        """
        if not absolute_file_path or not os.path.exists(absolute_file_path):
            return {
                "is_valid": False,
                "log_message": "🚨 [VALIDATOR RESCUE] Target file path cannot be resolved on disk drive.",
            }

        file_name = os.path.basename(absolute_file_path)
        file_extension = os.path.splitext(file_name)[1].lower()
        file_size_bytes = os.path.getsize(absolute_file_path)

        if file_extension not in self.supported_extensions:
            return {
                "is_valid": False,
                "log_message": f"🚨 [VALIDATOR REJECT] Format {file_extension} is strictly forbidden from video pipelines.",
            }

        if file_size_bytes > self.maximum_allowable_size_bytes:
            return {
                "is_valid": False,
                "log_message": (
                    f"🚨 [VALIDATOR REJECT] File payload ({file_size_bytes / (1024**2):.1f}MB) "
                    "exceeds 2GB maximum limit."
                ),
            }

        print(f"🛡️ [SECURITY] Asset validated and cleared for processing: {file_name}")
        return {
            "is_valid": True,
            "asset_type": "video",
            "filename": file_name,
            "log_message": "✅ [SECURITY LEVEL A] Asset structural data cleared for buffer injection.",
        }

    def validate_identity_reference_asset(self, asset_path="", image_tensor=None):
        """
        Validates ComfyUI IMAGE tensors or optional disk reference files (image or video)
        for Node 1 identity anchoring.
        """
        tensor_info = None
        if image_tensor is not None and hasattr(image_tensor, "shape"):
            shape = tuple(int(dim) for dim in image_tensor.shape)
            if len(shape) != 4 or shape[-1] not in (3, 4):
                return {
                    "is_valid": False,
                    "asset_type": "tensor",
                    "log_message": f"🚨 [VALIDATOR REJECT] Invalid ComfyUI IMAGE tensor shape {shape}; expected [B,H,W,C].",
                }
            tensor_info = {"shape": list(shape), "dtype": str(getattr(image_tensor, "dtype", "unknown"))}

        clean_path = (asset_path or "").strip()
        if not clean_path:
            if tensor_info is not None:
                return {
                    "is_valid": True,
                    "asset_type": "comfy_image_tensor",
                    "tensor_info": tensor_info,
                    "log_message": f"✅ [SECURITY LEVEL A] Live ComfyUI reference tensor cleared {tensor_info['shape']}.",
                }
            return {
                "is_valid": True,
                "asset_type": "seed_only",
                "log_message": "✅ [IDENTITY MODE] Seed-driven procedural identity active (no external file attached).",
            }

        if not os.path.exists(clean_path):
            return {
                "is_valid": False,
                "asset_type": "missing_file",
                "log_message": f"🚨 [VALIDATOR RESCUE] Reference asset not found on disk: {clean_path}",
            }

        ext = os.path.splitext(clean_path)[1].lower()
        if ext in self.supported_extensions:
            result = self.validate_incoming_video_container(clean_path)
            if tensor_info is not None:
                result["tensor_info"] = tensor_info
            return result

        if ext in self.supported_image_extensions:
            file_size = os.path.getsize(clean_path)
            if file_size > self.maximum_image_size_bytes:
                return {
                    "is_valid": False,
                    "asset_type": "image",
                    "log_message": f"🚨 [VALIDATOR REJECT] Reference image exceeds 256MB ceiling.",
                }
            return {
                "is_valid": True,
                "asset_type": "image",
                "filename": os.path.basename(clean_path),
                "tensor_info": tensor_info,
                "log_message": f"✅ [SECURITY LEVEL A] Reference identity image cleared: {os.path.basename(clean_path)}",
            }

        return {
            "is_valid": False,
            "asset_type": "unsupported",
            "log_message": f"🚨 [VALIDATOR REJECT] Unsupported extension {ext}.",
        }