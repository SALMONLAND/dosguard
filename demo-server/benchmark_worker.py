"""
벤치마크를 독립 프로세스로 실행하는 워커 스크립트.
stdout에 JSON 한 줄만 출력하고 종료.
"""
import json, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from benchmark import run_benchmark

result = run_benchmark()
print(json.dumps(result))
