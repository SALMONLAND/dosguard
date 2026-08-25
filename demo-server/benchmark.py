"""
benchmark.py — dosguard 적용/미적용 응답 시간 비교

Flask test client를 사용하므로 외부 서버 없이 동작합니다.
threading.Barrier 로 동시 요청을 동기화하여 정확한 동시성을 재현합니다.
"""

import threading
import time
from flask import Flask, jsonify

LEVELS = [10, 30, 50, 100, 200]
BENCH_IP = '10.0.0.1'   # 벤치마크 전용 가상 IP (dosguard 트리거용)
MAX_REQUESTS = 30        # dosguard 임계값
WINDOW_SEC = 5           # dosguard 윈도우 크기


# ── 앱 팩토리 ──────────────────────────────────────────────────────────────

def _make_guarded_app():
    """dosguard가 적용된 Flask 앱 생성 (매 측정마다 상태 초기화)"""
    from dosguard import DosGuard
    app = Flask(f'bench_guarded_{time.time()}')
    app.config['TESTING'] = True

    DosGuard(app, max_requests=MAX_REQUESTS, window_sec=WINDOW_SEC, block_sec=60)

    @app.route('/bench')
    def bench():
        time.sleep(0.005)   # 5ms 실제 처리 시뮬레이션 (차단된 요청은 이 단계에 도달하지 못함)
        return jsonify({"ok": True})

    return app


def _make_plain_app():
    """dosguard 미적용 Flask 앱 생성"""
    app = Flask(f'bench_plain_{time.time()}')
    app.config['TESTING'] = True

    @app.route('/bench')
    def bench():
        time.sleep(0.005)   # 동일 조건으로 5ms 처리
        return jsonify({"ok": True})

    return app


# ── 동시 측정 ──────────────────────────────────────────────────────────────

def _measure(app, num_concurrent: int) -> float:
    """
    num_concurrent 개 스레드를 동시에 출발시켜 평균 응답 시간(ms)을 반환.
    차단(429)된 요청도 측정에 포함 — 차단 자체가 빠른 처리이므로 정상.
    """
    times: list[float] = []
    lock = threading.Lock()
    # 워커 + 메인 스레드가 함께 기다리도록 party = num_concurrent + 1
    barrier = threading.Barrier(num_concurrent + 1)

    def worker():
        client = app.test_client()
        barrier.wait()  # 모든 스레드가 준비될 때까지 대기
        t0 = time.perf_counter()
        try:
            client.get('/bench', environ_base={'REMOTE_ADDR': BENCH_IP})
        except Exception:
            pass
        elapsed = (time.perf_counter() - t0) * 1000  # ms
        with lock:
            times.append(elapsed)

    threads = [threading.Thread(target=worker, daemon=True)
               for _ in range(num_concurrent)]
    for t in threads:
        t.start()

    barrier.wait()   # 메인 스레드도 배리어 진입 → 전체 동시 출발
    for t in threads:
        t.join(timeout=60)

    return round(sum(times) / len(times), 2) if times else 0.0


# ── 공개 API ───────────────────────────────────────────────────────────────

def run_benchmark() -> dict:
    """
    동시 요청 수를 단계적으로 늘려가며 dosguard 적용/미적용 응답 시간을 비교.

    반환값:
        {
            "labels": [10, 30, 50, 100, 200],
            "with_dosguard":    [float, ...],   # 평균 응답 시간(ms)
            "without_dosguard": [float, ...],
        }
    """
    with_dosguard: list[float] = []
    without_dosguard: list[float] = []

    for level in LEVELS:
        # ── with dosguard ──
        app_g = _make_guarded_app()
        t_g = _measure(app_g, level)
        with_dosguard.append(t_g)

        # ── without dosguard ──
        app_p = _make_plain_app()
        t_p = _measure(app_p, level)
        without_dosguard.append(t_p)

        time.sleep(0.15)   # 측정 간 짧은 휴식

    return {
        "labels": LEVELS,
        "with_dosguard": with_dosguard,
        "without_dosguard": without_dosguard,
    }
