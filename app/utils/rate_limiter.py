"""
Utilitas pembatasan frekuensi permintaan (Rate Limiter) berbasis in-memory sliding window.
Digunakan untuk melindungi endpoint publik dari serangan brute-force dan enumerasi (FR-02).
"""
import ipaddress
import math
import threading
import time
from collections import defaultdict

from flask import Request, current_app, has_app_context


class SlidingWindowRateLimiter:
    """
    Rate limiter berbasis in-memory sliding window dengan jaminan thread safety.

    Keterbatasan arsitektural:
    - Status disimpan di memori proses. Beberapa Gunicorn worker tidak berbagi kuota.
    - Restart proses menghapus riwayat sliding window.
    Untuk skala multi-worker/server, gunakan penyimpanan bersama seperti Redis.
    """

    def __init__(self, limit: int = 15, window_seconds: int = 60):
        self.limit = limit
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._requests: dict[str, list[float]] = defaultdict(list)

    def _resolve_limits(self) -> tuple[int, int]:
        return self.limit, self.window_seconds

    def hit(self, key: str) -> tuple[bool, int]:
        """Catat percobaan untuk key dan kembalikan (allowed, retry_after)."""
        limit, window_seconds = self._resolve_limits()
        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            timestamps = [
                timestamp
                for timestamp in self._requests.get(key, [])
                if timestamp > cutoff
            ]

            if len(self._requests) > 200:
                self._prune_expired_locked(cutoff)

            if len(timestamps) >= limit:
                oldest_timestamp = timestamps[0]
                retry_after = max(
                    1,
                    math.ceil((oldest_timestamp + window_seconds) - now),
                )
                self._requests[key] = timestamps
                return False, int(retry_after)

            timestamps.append(now)
            self._requests[key] = timestamps
            return True, 0

    def _prune_expired_locked(self, cutoff: float) -> None:
        """Bersihkan key yang seluruh timestamp-nya sudah kedaluwarsa."""
        stale_keys = [
            key
            for key, timestamps in self._requests.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._requests[key]

    def clear(self, key: str) -> None:
        """Hapus riwayat satu key setelah autentikasi berhasil."""
        with self._lock:
            self._requests.pop(key, None)

    def reset(self) -> None:
        """Kosongkan seluruh riwayat rate limiter untuk isolasi pengujian."""
        with self._lock:
            self._requests.clear()


def get_client_ip(req: Request) -> str:
    """
    Ambil IP untuk key rate limiter.

    Pada request melalui Railway Public HTTP Edge, X-Real-IP ditimpa
    oleh edge dengan IP sumber yang diamati. X-Forwarded-For sengaja
    tidak diparse karena jumlah hop proxy tidak dijamin tetap.

    BATAS KEPERCAYAAN:
    Request melalui Railway private networking atau TCP proxy tidak
    melewati sanitasi Public HTTP Edge. Karena itu, penggunaan X-Real-IP
    mengasumsikan semua workload yang dapat menjangkau service ini dalam
    project/environment Railway adalah workload tepercaya.
    """
    candidate = req.headers.get("X-Real-IP", "").strip()

    if candidate:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass

    remote_addr = (req.remote_addr or "").strip()
    try:
        return str(ipaddress.ip_address(remote_addr))
    except ValueError:
        return "127.0.0.1"


class ConfigBoundRateLimiter(SlidingWindowRateLimiter):
    """Rate limiter yang membaca konfigurasi Flask saat app context aktif."""

    def _resolve_limits(self) -> tuple[int, int]:
        if has_app_context():
            return (
                current_app.config.get("TRACK_RATE_LIMIT_PER_MINUTE", 15),
                current_app.config.get("TRACK_RATE_LIMIT_WINDOW_SECONDS", 60),
            )
        return 15, 60


# Instance singleton default untuk pelacakan tiket publik (/lacak)
track_limiter = ConfigBoundRateLimiter(limit=15, window_seconds=60)
