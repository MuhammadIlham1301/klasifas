"""Konfigurasi Gunicorn KlasiFas khusus untuk deployment Railway.

File ini terpisah dari ``deploy/gunicorn.conf.py`` (on-premise) agar
konfigurasi Nginx/systemd lokal tidak berubah.
"""
import os

port = os.environ.get("PORT", "8000")
bind = f"0.0.0.0:{port}"
# MVP: one worker keeps the in-memory rate limiter exact. Use an external
# limiter before raising GUNICORN_WORKERS above 1.
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
worker_class = "sync"
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5

max_requests = 1000
max_requests_jitter = 100
preload_app = False

# Railway edge proxy meneruskan permintaan dari jaringan internal Railway,
# bukan loopback 127.0.0.1.
forwarded_allow_ips = os.environ.get("GUNICORN_FORWARDED_ALLOW_IPS", "*")
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
proc_name = "klasifas"
umask = 0o027
