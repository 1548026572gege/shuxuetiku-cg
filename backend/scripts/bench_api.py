"""接口性能基线：对关键读接口做多次请求，输出 P50 / P95 / 最大值。

只读接口，不写数据；用于观察趋势，不代表生产容量。
用法：
    python scripts/bench_api.py --base http://127.0.0.1:8001 --repeat 30
"""

from __future__ import annotations

import argparse
import statistics
import time

import httpx


def measure(client: httpx.Client, url: str, repeat: int) -> dict:
    samples: list[float] = []
    status = None
    for _ in range(repeat):
        start = time.perf_counter()
        resp = client.get(url)
        samples.append((time.perf_counter() - start) * 1000)
        status = resp.status_code
    samples.sort()
    return {
        "url": url,
        "status": status,
        "p50": round(statistics.median(samples), 1),
        "p95": round(samples[min(len(samples) - 1, int(len(samples) * 0.95))], 1),
        "max": round(samples[-1], 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="接口性能基线")
    parser.add_argument("--base", default="http://127.0.0.1:8001", help="后端地址")
    parser.add_argument("--repeat", type=int, default=30, help="每个接口请求次数")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base, timeout=30.0) as client:
        login = client.post(
            "/api/auth/login", json={"username": "student", "password": "student123456"}
        )
        token = login.json().get("token") if login.status_code == 200 else None
        if token:
            client.headers["Authorization"] = f"Bearer {token}"
        else:
            print("警告：学生账号登录失败，仅测公开接口")

        first = client.get("/api/questions", params={"page": 1, "page_size": 1}).json()
        question_id = first["items"][0]["id"] if first.get("items") else 1

        targets = [
            "/api/home",
            "/api/questions?page=1&page_size=20",
            "/api/questions?keyword=%E5%87%BD%E6%95%B0&page=1",
            f"/api/questions/{question_id}",
            "/api/papers",
            "/api/knowledge-points/tree",
            "/api/recommend/daily",
            "/api/wrong-questions",
        ]

        print(f"后端 {args.base}，每接口 {args.repeat} 次\n")
        rows = [measure(client, url, args.repeat) for url in targets]

    header = f"{'接口':<44}{'状态':>6}{'P50(ms)':>10}{'P95(ms)':>10}{'最大':>10}"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['url']:<44}{row['status']:>6}{row['p50']:>10}{row['p95']:>10}{row['max']:>10}"
        )
    slow = [row for row in rows if row["p95"] > 800]
    print(f"\nP95 超过 800ms 的接口：{len(slow)} 个" if slow else "\n所有接口 P95 均在 800ms 内")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
