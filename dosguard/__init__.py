import time
import threading
from collections import defaultdict
from flask import request, jsonify, g


class DosGuard:
    def __init__(self, app=None, max_requests=100, window_sec=10,
                 block_sec=30, whitelist=None, on_blocked=None):
        self.max_requests = max_requests
        self.window_sec = window_sec
        self.block_sec = block_sec
        self.whitelist = set(whitelist or [])
        self.on_blocked = on_blocked
        self._store = defaultdict(list)   # ip -> [timestamps]
        self._blocked = {}                 # ip -> unblock_at (epoch)
        self._lock = threading.Lock()

        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        app.before_request(self._check)

    def _check(self):
        ip = request.remote_addr or '127.0.0.1'

        if ip in self.whitelist:
            return None

        now = time.time()

        with self._lock:
            # ── 차단 중인 IP 확인 ─────────────────────────────────────
            if ip in self._blocked:
                if now < self._blocked[ip]:
                    if self.on_blocked:
                        self.on_blocked(ip)
                    return jsonify({
                        "error": "Too many requests",
                        "message": "차단됨",
                    }), 429
                else:
                    del self._blocked[ip]

            # ── 슬라이딩 윈도우 업데이트 ──────────────────────────────
            window_start = now - self.window_sec
            self._store[ip] = [t for t in self._store[ip] if t > window_start]
            self._store[ip].append(now)
            count = len(self._store[ip])

            # Flask g에 현재 카운트 저장 (라우트 핸들러에서 참조)
            g.dosguard_count = count

            if count > self.max_requests:
                self._blocked[ip] = now + self.block_sec
                if self.on_blocked:
                    self.on_blocked(ip)
                return jsonify({
                    "error": "Too many requests",
                    "message": "차단됨",
                }), 429

        return None

    def get_count(self, ip):
        now = time.time()
        window_start = now - self.window_sec
        with self._lock:
            return len([t for t in self._store.get(ip, []) if t > window_start])
