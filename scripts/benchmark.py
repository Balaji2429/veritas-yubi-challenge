import argparse
import concurrent.futures
import json
import statistics
import time
import urllib.error
import urllib.request
import uuid


def post_json(url: str, payload: dict) -> tuple[float, bool]:
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            return (time.perf_counter() - started) * 1000, response.status < 400
    except (urllib.error.URLError, TimeoutError):
        return (time.perf_counter() - started) * 1000, False


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((p / 100) * (len(ordered) - 1)))))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--concurrency", type=int, default=20)
    args = parser.parse_args()
    if args.count < 1 or args.concurrency < 1 or args.concurrency > 500:
        parser.error("count must be >= 1 and concurrency must be between 1 and 500")

    endpoint = args.url.rstrip("/") + "/api/v1/audits"
    payloads = []
    for i in range(args.count):
        payloads.append({
            "conversation_id": f"bench-{uuid.uuid4().hex}",
            "agent_id": "benchmark-agent",
            "channel": "voice",
            "turns": [
                {"speaker": "customer", "text": "Can you guarantee my loan?"},
                {"speaker": "agent", "text": "Your loan is guaranteed to be approved tomorrow."},
            ],
        })

    # Warm up the app separately so startup cost does not contaminate request latency.
    warmup_payload = {
        "conversation_id": f"bench-warmup-{uuid.uuid4().hex}",
        "agent_id": "benchmark-agent",
        "channel": "voice",
        "turns": [{"speaker": "agent", "text": "Your application is under review."}],
    }
    warmup_ms, warmup_ok = post_json(endpoint, warmup_payload)
    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda p: post_json(endpoint, p), payloads))
    elapsed = time.perf_counter() - started

    latencies = [latency for latency, _ in results]
    successes = sum(1 for _, ok in results if ok)
    print(json.dumps({
        "requests": args.count,
        "concurrency": args.concurrency,
        "successes": successes,
        "errors": args.count - successes,
        "warmup_success": warmup_ok,
        "warmup_latency_ms": round(warmup_ms, 2),
        "elapsed_seconds": round(elapsed, 3),
        "throughput_requests_per_second": round(args.count / elapsed, 2) if elapsed else 0,
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 2),
            "p95": round(percentile(latencies, 95), 2),
            "p99": round(percentile(latencies, 99), 2),
            "mean": round(statistics.mean(latencies), 2) if latencies else 0,
        },
        "note": "Local synthetic benchmark; not proof of 100,000-call/day production capacity."
    }, indent=2))


if __name__ == "__main__":
    main()
