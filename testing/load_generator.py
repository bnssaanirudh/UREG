"""
UREG Load Generator
====================
Carbon Credit Transfer System Load Testing

Sends N identical requests to the API Gateway and generates a report of:
  - Mean D(f)
  - Max D(f)
  - Path variations (unique execution orders)
  - Output variations (unique output hashes)
  - Non-determinism class frequencies
  - Oracle status distribution
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

GATEWAY_URL = "http://localhost:8000"
GOVERNANCE_URL = "http://localhost:8002"
TOTAL_REQUESTS = 1000
CONCURRENCY = 20  # simultaneous requests
TIMEOUT_SECONDS = 30.0

# Identical payload for all requests — this is the key: same input, different outputs
CANONICAL_PAYLOAD = {
    "user_id": "researcher-001",
    "text": "Transfer 500 carbon credits from Acme Corp to GreenFutures LLC",
    "credit_amount": 500.0,
    "source_wallet": "0xDEADBEEF",
    "destination_wallet": "0xC0FFEE00",
}


@dataclass
class RequestResult:
    request_id: str
    success: bool
    duration_ms: float
    nd_classes: list[str]
    oracle_status: str
    fraud_score: float | None
    fraud_variance: float | None
    execution_order: str
    output_hash: str
    error: str | None = None


def compute_output_hash(response: dict) -> str:
    ml = response.get("ml_result", {})
    oracle = response.get("oracle_result", {})
    canonical = json.dumps(
        {
            "fraud_score_mean": ml.get("fraud_score_mean"),
            "is_fraud": ml.get("is_fraud"),
            "oracle_status": oracle.get("oracle_status"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def extract_execution_order(response: dict) -> str:
    worker = response.get("worker_result", {})
    mempool = worker.get("mempool_validation", {})
    order = mempool.get("executionOrder", [])
    return "->".join(order) if order else "unknown"


async def send_request(client: httpx.AsyncClient, idx: int) -> RequestResult:
    start = time.time()
    try:
        resp = await client.post(
            f"{GATEWAY_URL}/predict",
            json=CANONICAL_PAYLOAD,
            timeout=TIMEOUT_SECONDS,
        )
        duration_ms = (time.time() - start) * 1000

        if resp.status_code == 504:
            return RequestResult(
                request_id=f"timeout-{idx}",
                success=False,
                duration_ms=duration_ms,
                nd_classes=["X"],
                oracle_status="timeout",
                fraud_score=None,
                fraud_variance=None,
                execution_order="unknown",
                output_hash="timeout",
                error="HTTP 504 Oracle Timeout",
            )

        data = resp.json()
        ml = data.get("ml_result", {})
        oracle = data.get("oracle_result", {})

        return RequestResult(
            request_id=data.get("request_id", f"req-{idx}"),
            success=True,
            duration_ms=duration_ms,
            nd_classes=data.get("nd_classes_triggered", []),
            oracle_status=oracle.get("oracle_status", "unknown"),
            fraud_score=ml.get("fraud_score_mean"),
            fraud_variance=ml.get("fraud_score_variance"),
            execution_order=extract_execution_order(data),
            output_hash=compute_output_hash(data),
        )
    except Exception as exc:
        duration_ms = (time.time() - start) * 1000
        return RequestResult(
            request_id=f"error-{idx}",
            success=False,
            duration_ms=duration_ms,
            nd_classes=[],
            oracle_status="error",
            fraud_score=None,
            fraud_variance=None,
            execution_order="unknown",
            output_hash="error",
            error=str(exc),
        )


async def fetch_df_report() -> dict:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{GOVERNANCE_URL}/metrics/summary")
            return resp.json()
    except Exception:
        return {}


async def run_load_test():
    print(f"\n{'='*70}")
    print(f"  UREG LOAD GENERATOR — Carbon Credit Transfer System")
    print(f"{'='*70}")
    print(f"  Target:       {GATEWAY_URL}/predict")
    print(f"  Requests:     {TOTAL_REQUESTS}")
    print(f"  Concurrency:  {CONCURRENCY}")
    print(f"  Payload hash: {hashlib.sha256(json.dumps(CANONICAL_PAYLOAD, sort_keys=True).encode()).hexdigest()[:16]}")
    print(f"{'='*70}\n")

    results: list[RequestResult] = []
    semaphore = asyncio.Semaphore(CONCURRENCY)
    start_total = time.time()

    async def bounded_request(client: httpx.AsyncClient, idx: int):
        async with semaphore:
            result = await send_request(client, idx)
            results.append(result)
            status = "✅" if result.success else "❌"
            if idx % 50 == 0 or not result.success:
                print(
                    f"  [{idx+1:04d}/{TOTAL_REQUESTS}] {status} "
                    f"{result.oracle_status:<18} order={result.execution_order:<12} "
                    f"fraud={result.fraud_score or 'N/A':<6} "
                    f"{result.duration_ms:.0f}ms"
                )

    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        tasks = [bounded_request(client, i) for i in range(TOTAL_REQUESTS)]
        await asyncio.gather(*tasks)

    total_time = time.time() - start_total

    # ── Analysis ─────────────────────────────────────────────────────────────
    successful = [r for r in results if r.success]
    failed = [r for r in results if not r.success]

    durations = [r.duration_ms for r in successful]
    execution_orders = [r.execution_order for r in successful]
    output_hashes = [r.output_hash for r in successful]
    fraud_scores = [r.fraud_score for r in successful if r.fraud_score is not None]
    fraud_variances = [r.fraud_variance for r in successful if r.fraud_variance is not None]

    # Class frequencies
    class_counts: dict[str, int] = {"X": 0, "T": 0, "L": 0, "I": 0, "E": 0}
    for r in results:
        for c in r.nd_classes:
            if c in class_counts:
                class_counts[c] += 1

    oracle_statuses: dict[str, int] = {}
    for r in results:
        oracle_statuses[r.oracle_status] = oracle_statuses.get(r.oracle_status, 0) + 1

    # Path divergence
    unique_orders = set(execution_orders)
    path_variations = len(unique_orders)
    path_divergence = (path_variations - 1) / max(len(execution_orders) - 1, 1)

    # Output divergence
    unique_outputs = set(output_hashes)
    output_variations = len(unique_outputs)
    output_divergence = (output_variations - 1) / max(len(output_hashes) - 1, 1)

    # Timing divergence
    timing_cv = statistics.stdev(durations) / statistics.mean(durations) if len(durations) > 1 and statistics.mean(durations) > 0 else 0

    # D(f) estimate from load test data
    df_estimate = round(min(0.4 * path_divergence + 0.4 * output_divergence + 0.2 * min(timing_cv, 1.0), 1.0), 4)

    # Fetch governance D(f)
    governance_summary = await fetch_df_report()
    gov_df = governance_summary.get("avg_df", "N/A")
    gov_max_df = governance_summary.get("max_df", "N/A")

    # ── Report ────────────────────────────────────────────────────────────────
    report = {
        "summary": {
            "total_requests": TOTAL_REQUESTS,
            "successful": len(successful),
            "failed": len(failed),
            "total_time_seconds": round(total_time, 2),
            "requests_per_second": round(TOTAL_REQUESTS / total_time, 2),
        },
        "nondeterminism": {
            "mean_df_local_estimate": df_estimate,
            "mean_df_governance": gov_df,
            "max_df_governance": gov_max_df,
            "path_variations": path_variations,
            "output_variations": output_variations,
            "path_divergence": round(path_divergence, 4),
            "output_divergence": round(output_divergence, 4),
            "timing_divergence_cv": round(timing_cv, 4),
            "unique_execution_orders": list(unique_orders),
        },
        "timing": {
            "mean_ms": round(statistics.mean(durations), 2) if durations else 0,
            "median_ms": round(statistics.median(durations), 2) if durations else 0,
            "stdev_ms": round(statistics.stdev(durations), 2) if len(durations) > 1 else 0,
            "min_ms": round(min(durations), 2) if durations else 0,
            "max_ms": round(max(durations), 2) if durations else 0,
        },
        "ml_inference": {
            "mean_fraud_score": round(statistics.mean(fraud_scores), 4) if fraud_scores else None,
            "stdev_fraud_score": round(statistics.stdev(fraud_scores), 4) if len(fraud_scores) > 1 else 0,
            "mean_dropout_variance": round(statistics.mean(fraud_variances), 6) if fraud_variances else None,
        },
        "oracle_distribution": oracle_statuses,
        "class_frequencies": class_counts,
    }

    print(f"\n{'='*70}")
    print("  UREG LOAD TEST REPORT")
    print(f"{'='*70}")
    print(json.dumps(report, indent=2))
    print(f"{'='*70}")
    print(f"\n  💡 Open Jaeger at  http://localhost:16686")
    print(f"  💡 Open Dashboard at http://localhost:8501")
    print(f"{'='*70}\n")

    return report


if __name__ == "__main__":
    asyncio.run(run_load_test())
