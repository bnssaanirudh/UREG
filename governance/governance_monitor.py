"""
UREG Governance Monitor — Active Policy Engine
================================================
Carbon Credit Transfer System

Responsibilities:
  1. Ingest trace data from the API Gateway via POST /ingest
  2. Store in SQLite (requests, traces, metrics tables)
  3. Compute D(f) = alpha*P + beta*O + gamma*T for each request_hash group
  4. Active Governance: when D(f) > threshold, auto-remediate:
       - Tighten API Gateway oracle timeout
       - Force ML Service into deterministic mode (dropout_rate = 0.0)
  5. Expose metrics via REST for the Streamlit dashboard
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import statistics
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# ─────────────────────────────────────────────────────────────────────────────
# OpenTelemetry Bootstrap
# ─────────────────────────────────────────────────────────────────────────────
OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
resource = Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "ureg-governance")})
tracer_provider = TracerProvider(resource=resource)
otel_exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True)
tracer_provider.add_span_processor(BatchSpanProcessor(otel_exporter))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("ureg.governance")

# ─────────────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────────────
DB_PATH = os.getenv("DB_PATH", "/data/ureg.db")
GATEWAY_MGMT_URL = os.getenv("GATEWAY_MGMT_URL", "http://gateway:8000")
ML_MGMT_URL = os.getenv("ML_MGMT_URL", "http://ml-service:8001")

# D(f) weights — must sum to 1.0
ALPHA = 0.4  # Path divergence weight
BETA = 0.4   # Output divergence weight
GAMMA = 0.2  # Timing divergence weight

# Governance policy thresholds
DF_REMEDIATION_THRESHOLD = 0.65   # Trigger active remediation above this
DF_HYSTERESIS_THRESHOLD = 0.35    # Release remediation below this
MIN_SAMPLES_FOR_DF = 3            # Minimum traces per hash before computing D(f)

# ─────────────────────────────────────────────────────────────────────────────
# DB Utilities
# ─────────────────────────────────────────────────────────────────────────────
_db_lock = threading.Lock()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with get_db() as conn:
        with open(schema_path) as f:
            conn.executescript(f.read())
    print(f"[Governance] Database initialised at {DB_PATH}")


# ─────────────────────────────────────────────────────────────────────────────
# D(f) Computation
# D(f) = alpha * P + beta * O + gamma * T
# ─────────────────────────────────────────────────────────────────────────────
def compute_path_divergence(execution_orders: list[str]) -> float:
    """P: Fraction of unique execution paths vs total executions."""
    if not execution_orders:
        return 0.0
    unique = len(set(execution_orders))
    total = len(execution_orders)
    return round((unique - 1) / max(total - 1, 1), 4)


def compute_output_divergence(output_hashes: list[str]) -> float:
    """O: Fraction of unique output hashes vs total executions."""
    if not output_hashes:
        return 0.0
    unique = len(set(output_hashes))
    total = len(output_hashes)
    return round((unique - 1) / max(total - 1, 1), 4)


def compute_timing_divergence(durations_ms: list[float]) -> float:
    """T: Normalised standard deviation of execution duration."""
    if len(durations_ms) < 2:
        return 0.0
    mean = statistics.mean(durations_ms)
    stdev = statistics.stdev(durations_ms)
    if mean == 0:
        return 0.0
    # Coefficient of variation, capped at 1.0
    cv = stdev / mean
    return round(min(cv, 1.0), 4)


def compute_df(p: float, o: float, t: float) -> float:
    """UREG Degree of Non-Determinism: D(f) = alpha*P + beta*O + gamma*T."""
    df = ALPHA * p + BETA * o + GAMMA * t
    return round(min(max(df, 0.0), 1.0), 4)


def build_output_hash(trace_data: dict) -> str:
    """Canonical hash of outputs for output divergence calculation."""
    ml = trace_data.get("ml_result", {})
    oracle = trace_data.get("oracle_result", {})
    canonical = json.dumps(
        {
            "fraud_score_mean": ml.get("fraud_score_mean"),
            "is_fraud": ml.get("is_fraud"),
            "oracle_status": oracle.get("oracle_status"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def extract_execution_path(trace_data: dict) -> str:
    """Extract the execution order recorded by the mempool worker."""
    worker = trace_data.get("worker_result", {})
    mempool = worker.get("mempool_validation", {})
    order = mempool.get("executionOrder", [])
    return "->".join(order) if order else "unknown"


# ─────────────────────────────────────────────────────────────────────────────
# Governance Policy Engine
# ─────────────────────────────────────────────────────────────────────────────
# Track which hashes are currently under active remediation
_active_remediations: set[str] = set()


async def apply_remediation(request_hash: str, df: float):
    """
    When D(f) exceeds threshold, apply governance mitigations:
    1. Tighten the API Gateway oracle timeout
    2. Force the ML service to deterministic mode
    """
    if request_hash in _active_remediations:
        return  # Already remediating

    _active_remediations.add(request_hash)
    print(f"[Governance] 🚨 REMEDIATION TRIGGERED — hash={request_hash}, D(f)={df:.3f}")

    actions = [
        {
            "type": "tighten_timeout",
            "service": "gateway",
            "url": f"{GATEWAY_MGMT_URL}/mgmt/config",
            "payload": {"oracle_timeout_seconds": 3.0, "chaos_class_x_enabled": False},
        },
        {
            "type": "force_deterministic_ml",
            "service": "ml-service",
            "url": f"{ML_MGMT_URL}/mgmt/config",
            "payload": {"force_deterministic": True, "dropout_rate": 0.0},
        },
    ]

    async with httpx.AsyncClient(timeout=5.0) as client:
        for action in actions:
            try:
                resp = await client.post(action["url"], json=action["payload"])
                _record_governance_action(
                    trigger_hash=request_hash,
                    trigger_df=df,
                    action_type=action["type"],
                    target_service=action["service"],
                    payload=action["payload"],
                    response_status=resp.status_code,
                    success=resp.status_code < 300,
                )
                print(f"[Governance] ✅ Applied '{action['type']}' to {action['service']}")
            except Exception as exc:
                print(f"[Governance] ❌ Failed to apply '{action['type']}': {exc}")
                _record_governance_action(
                    trigger_hash=request_hash,
                    trigger_df=df,
                    action_type=action["type"],
                    target_service=action["service"],
                    payload=action["payload"],
                    response_status=None,
                    success=False,
                )


async def release_remediation(request_hash: str, df: float):
    """Release remediation constraints when D(f) returns below hysteresis threshold."""
    if request_hash not in _active_remediations:
        return

    _active_remediations.discard(request_hash)
    print(f"[Governance] 🟢 REMEDIATION RELEASED — hash={request_hash}, D(f)={df:.3f}")

    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            await client.post(
                f"{GATEWAY_MGMT_URL}/mgmt/config",
                json={"oracle_timeout_seconds": 12.0, "chaos_class_x_enabled": True},
            )
            await client.post(
                f"{ML_MGMT_URL}/mgmt/config",
                json={"force_deterministic": False, "dropout_rate": 0.5},
            )
        except Exception as exc:
            print(f"[Governance] Warning: failed to release remediation: {exc}")


def _record_governance_action(
    trigger_hash: str,
    trigger_df: float,
    action_type: str,
    target_service: str,
    payload: dict,
    response_status: int | None,
    success: bool,
):
    with _db_lock, get_db() as conn:
        conn.execute(
            """INSERT INTO governance_actions
               (trigger_hash, trigger_df, action_type, target_service, payload, response_status, success)
               VALUES (?,?,?,?,?,?,?)""",
            (
                trigger_hash,
                trigger_df,
                action_type,
                target_service,
                json.dumps(payload),
                response_status,
                1 if success else 0,
            ),
        )
        conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# Core Ingestion and Metrics Computation
# ─────────────────────────────────────────────────────────────────────────────
async def ingest_and_compute(trace_data: dict):
    """
    Store incoming trace data and recompute D(f) for the request_hash group.
    Then apply or release governance remediations as needed.
    """
    request_id = trace_data.get("request_id", str(time.time()))
    request_hash = trace_data.get("request_hash", "unknown")
    trace_id = trace_data.get("trace_id", "")
    nd_classes = trace_data.get("nd_classes", [])
    duration_ms = trace_data.get("duration_ms", 0.0)

    output_hash = build_output_hash(trace_data)
    execution_path = extract_execution_path(trace_data)

    ml = trace_data.get("ml_result", {})
    oracle = trace_data.get("oracle_result", {})
    worker = trace_data.get("worker_result", {})
    counter = worker.get("counter_result", {})

    with _db_lock, get_db() as conn:
        # Upsert request
        conn.execute(
            """INSERT OR IGNORE INTO requests
               (request_id, request_hash, trace_id, nd_classes, duration_ms, timestamp)
               VALUES (?,?,?,?,?,?)""",
            (
                request_id, request_hash, trace_id,
                json.dumps(nd_classes), duration_ms, time.time(),
            ),
        )

        # Insert trace
        conn.execute(
            """INSERT INTO traces
               (request_id, trace_id, worker_result, ml_result, oracle_result,
                output_hash, execution_order, lost_updates, fraud_score, fraud_variance, oracle_status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                request_id, trace_id,
                json.dumps(worker), json.dumps(ml), json.dumps(oracle),
                output_hash, execution_path,
                counter.get("lost_updates", 0),
                ml.get("fraud_score_mean"),
                ml.get("fraud_score_variance"),
                oracle.get("oracle_status", "unknown"),
            ),
        )
        conn.commit()

        # Fetch all traces for this hash for D(f) computation
        rows = conn.execute(
            """SELECT t.execution_order, t.output_hash, r.duration_ms
               FROM traces t
               JOIN requests r ON t.request_id = r.request_id
               WHERE r.request_hash = ?
               ORDER BY t.timestamp DESC
               LIMIT 100""",
            (request_hash,),
        ).fetchall()

    if len(rows) < MIN_SAMPLES_FOR_DF:
        return  # Not enough data yet

    orders = [r["execution_order"] for r in rows]
    out_hashes = [r["output_hash"] for r in rows]
    durations = [r["duration_ms"] for r in rows if r["duration_ms"]]

    p = compute_path_divergence(orders)
    o = compute_output_divergence(out_hashes)
    t = compute_timing_divergence(durations)
    df = compute_df(p, o, t)

    # Count ND class frequencies for this hash
    with _db_lock, get_db() as conn:
        class_rows = conn.execute(
            "SELECT nd_classes FROM requests WHERE request_hash = ?", (request_hash,)
        ).fetchall()

        cx = ct = cl = ci = ce = 0
        for row in class_rows:
            classes = json.loads(row["nd_classes"] or "[]")
            if "X" in classes: cx += 1
            if "T" in classes: ct += 1
            if "L" in classes: cl += 1
            if "I" in classes: ci += 1
            if "E" in classes: ce += 1

        mean_dur = statistics.mean(durations) if durations else 0
        std_dur = statistics.stdev(durations) if len(durations) > 1 else 0

        conn.execute(
            """INSERT OR REPLACE INTO metrics
               (request_hash, trace_count, degree_nondeterminism, path_divergence,
                output_divergence, timing_divergence, class_x_count, class_t_count,
                class_l_count, class_i_count, class_e_count, mean_duration_ms, std_duration_ms)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                request_hash, len(rows), df, p, o, t,
                cx, ct, cl, ci, ce, mean_dur, std_dur,
            ),
        )
        conn.commit()

    print(f"[Governance] D(f)={df:.3f} (P={p:.3f}, O={o:.3f}, T={t:.3f}) hash={request_hash}")

    # Active Governance policy
    if df > DF_REMEDIATION_THRESHOLD:
        await apply_remediation(request_hash, df)
    elif df < DF_HYSTERESIS_THRESHOLD:
        await release_remediation(request_hash, df)


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    tracer_provider.shutdown()


app = FastAPI(
    title="UREG Governance Monitor",
    description="Active Policy Engine — Carbon Credit Non-Determinism Governance",
    version="1.0.0",
    lifespan=lifespan,
)

FastAPIInstrumentor.instrument_app(app)


@app.post("/ingest")
async def ingest(request: Request):
    """Receive trace data from the API Gateway."""
    trace_data = await request.json()
    await ingest_and_compute(trace_data)
    return {"status": "ingested"}


@app.get("/metrics/summary")
async def metrics_summary():
    """Overall D(f) summary for dashboard."""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT
               COUNT(DISTINCT request_hash) as unique_inputs,
               COUNT(*) as total_requests,
               AVG(degree_nondeterminism) as avg_df,
               MAX(degree_nondeterminism) as max_df,
               SUM(class_x_count) as class_x,
               SUM(class_t_count) as class_t,
               SUM(class_l_count) as class_l,
               SUM(class_i_count) as class_i,
               SUM(class_e_count) as class_e
               FROM metrics"""
        ).fetchone()
        total_req = conn.execute("SELECT COUNT(*) as c FROM requests").fetchone()

    return {
        "total_requests": total_req["c"] if total_req else 0,
        "unique_inputs": rows["unique_inputs"] or 0,
        "avg_df": round(rows["avg_df"] or 0, 4),
        "max_df": round(rows["max_df"] or 0, 4),
        "class_frequencies": {
            "X": rows["class_x"] or 0,
            "T": rows["class_t"] or 0,
            "L": rows["class_l"] or 0,
            "I": rows["class_i"] or 0,
            "E": rows["class_e"] or 0,
        },
    }


@app.get("/metrics/timeseries")
async def metrics_timeseries(limit: int = 200):
    """D(f) values over time for dashboard chart."""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT request_hash, degree_nondeterminism, computed_at,
               path_divergence, output_divergence, timing_divergence
               FROM metrics
               ORDER BY computed_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


@app.get("/metrics/by_hash/{request_hash}")
async def metrics_by_hash(request_hash: str):
    """D(f) detail for a specific input hash."""
    with get_db() as conn:
        metric = conn.execute(
            "SELECT * FROM metrics WHERE request_hash = ?", (request_hash,)
        ).fetchone()
        traces = conn.execute(
            """SELECT t.*, r.duration_ms FROM traces t
               JOIN requests r ON t.request_id = r.request_id
               WHERE r.request_hash = ?
               ORDER BY t.timestamp DESC LIMIT 50""",
            (request_hash,),
        ).fetchall()
    if not metric:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    return {
        "metric": dict(metric),
        "traces": [dict(t) for t in traces],
    }


@app.get("/governance/actions")
async def get_governance_actions(limit: int = 50):
    """Recent auto-remediation actions."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM governance_actions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/governance/active_remediations")
async def active_remediations():
    return {"active": list(_active_remediations)}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ureg-governance"}
