"""
dosguard 데모 서버

실행 전 준비:
    cd demo-server
    pip install -r requirements.txt
    pip install -e ../          # 상위 디렉토리의 dosguard 패키지 설치
    python app.py
"""

import json
import os
import subprocess
import sys
import threading
import time

from flask import Flask, request, jsonify, g
from flask_cors import CORS

from dosguard import DosGuard


# ── 앱 초기화 ──────────────────────────────────────────────────────────────

app = Flask(__name__)

CORS(
    app,
    origins=["http://localhost:5173", "http://localhost:5174"],
    expose_headers=["X-Response-Time"],
)

# 벤치마크 결과 캐시
_benchmark_result: dict | None = None
_is_ready = False


# ── 공통 미들웨어 ──────────────────────────────────────────────────────────

@app.before_request
def _record_start():
    """요청 시작 시각 기록 — dosguard보다 먼저 등록되어야 함"""
    g.start_time = time.perf_counter()


# /api/ping 전용 dosguard (등록 순서: record_start → dosguard_check)
guard = DosGuard(app, max_requests=5, window_sec=10, block_sec=10)


@app.after_request
def _add_response_time(response):
    """모든 응답(429 포함)에 X-Response-Time 헤더 추가"""
    if hasattr(g, 'start_time'):
        elapsed = (time.perf_counter() - g.start_time) * 1000
        response.headers['X-Response-Time'] = f"{elapsed:.2f}"
    return response


# ── 엔드포인트 ─────────────────────────────────────────────────────────────

@app.get('/api/ping')
def ping():
    """dosguard 적용 — max_requests=5, window_sec=10, block_sec=10"""
    ip = request.remote_addr or '127.0.0.1'
    count = guard.get_count(ip)
    remaining = max(0, 5 - count)

    return jsonify({
        "status": "ok",
        "message": "요청이 정상 처리되었습니다.",
        "request_count": count,
        "remaining": remaining,
        "limit": 5,
    })


@app.get('/api/benchmark')
def benchmark():
    """벤치마크 결과 반환. 측정 중이면 202, 완료 시 200."""
    if not _is_ready:
        return jsonify({
            "status": "measuring",
            "message": "벤치마크 측정 중입니다. 잠시 후 다시 요청해주세요.",
        }), 202

    return jsonify(_benchmark_result)


# ── 백그라운드 벤치마크 ────────────────────────────────────────────────────

def _run_benchmark_bg():
    """별도 프로세스에서 벤치마크를 실행 — Flask 앱 컨텍스트 충돌 방지."""
    global _benchmark_result, _is_ready
    try:
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'benchmark_worker.py')
        result = subprocess.run(
            [sys.executable, '-B', worker],
            capture_output=True,
            text=True,
            timeout=300,
        )
        last_line = result.stdout.strip().splitlines()[-1]
        _benchmark_result = json.loads(last_line)
        _is_ready = True
        print("[dosguard demo] 벤치마크 완료 — /api/benchmark 에서 확인 가능")
    except Exception as e:
        print(f"[dosguard demo] 벤치마크 오류: {e}")
        _is_ready = True


# ── 진입점 ─────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    print("[dosguard demo] 서버 시작 — http://localhost:5001")
    print("[dosguard demo] 벤치마크 측정 시작...")

    t = threading.Thread(target=_run_benchmark_bg, daemon=True)
    t.start()

    app.run(port=5001, debug=False, threaded=True)
