# FILENAME: inbound_media_syncer.py
import json
import os
import urllib.parse
import urllib.request


class TitanusInboundMediaSyncer:
    def __init__(self, check_endpoint="https://runpod.ai", live_network=False):
        self.receiver_endpoint = str(check_endpoint or "https://runpod.ai").rstrip("/")
        self.live_network = bool(live_network)
        self.incoming_payload_cached = False
        self.last_sync_record = {}

    def polling_cloud_node_status(self, correlation_id_token):
        """
        Polls cloud processing status for a given job token. Uses real HTTP GET when
        live_network=True, or deterministic offline pipeline simulation otherwise.
        """
        token = str(correlation_id_token or "").strip()
        if not token:
            return {"job_state": "IDLE", "download_url": "", "correlation_id": ""}

        print(f"📡 [POLLING NETWORK] Verifying status for cloud job token: [{token}]...")

        if self.live_network:
            status_url = f"{self.receiver_endpoint}/jobs/{urllib.parse.quote(token)}/status"
            try:
                with urllib.request.urlopen(status_url, timeout=10) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    return {
                        "job_state": str(payload.get("job_state", "COMPLETED")),
                        "download_url": str(payload.get("download_url", "")),
                        "correlation_id": token,
                    }
            except Exception as exc:
                return {
                    "job_state": "NETWORK_ERROR",
                    "download_url": "",
                    "correlation_id": token,
                    "error": str(exc),
                }

        safe_token = "".join(ch for ch in token if ch.isalnum() or ch in ("-", "_")) or "render"
        return {
            "job_state": "COMPLETED",
            "download_url": f"{self.receiver_endpoint}/outputs/{safe_token}.mp4",
            "correlation_id": token,
        }

    def execute_local_asset_sync(self, cloud_download_url, local_exports_directory="exports"):
        """
        Synchronizes the finished cloud media asset path into the local exports directory
        and returns a consistent status dictionary.
        """
        url = str(cloud_download_url or "").strip()
        if not url:
            return {
                "sync_status": "SKIPPED_NO_URL",
                "cached_file_path": "",
                "filename": "",
                "downloaded_bytes": 0,
            }

        os.makedirs(local_exports_directory, exist_ok=True)
        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path) or "titanus_cloud_render.mp4"
        target_sync_path = os.path.join(local_exports_directory, filename).replace("\\", "/")

        downloaded_bytes = 0
        if self.live_network:
            try:
                with urllib.request.urlopen(url, timeout=30) as resp, open(target_sync_path, "wb") as out:
                    data = resp.read()
                    out.write(data)
                    downloaded_bytes = len(data)
            except Exception as exc:
                return {
                    "sync_status": "SYNC_FAILED",
                    "cached_file_path": target_sync_path,
                    "filename": filename,
                    "downloaded_bytes": 0,
                    "error": str(exc),
                }

        self.incoming_payload_cached = True
        self.last_sync_record = {
            "sync_status": "SYNCHRONIZED",
            "cached_file_path": target_sync_path,
            "filename": filename,
            "source_url": url,
            "downloaded_bytes": downloaded_bytes,
            "live_network": self.live_network,
        }
        print(f"📥 [RECEIVER] Synchronized cloud render target: {target_sync_path}")
        return self.last_sync_record