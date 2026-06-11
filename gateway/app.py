"""
SERVICE A — UREG API Gateway
==============================================
Carbon Credit Transfer System — Off-Chain Oracle Communicator
Domain: Blockchain-based carbon credit transfers

Injects Class X Non-Determinism:
  - Simulates unpredictable latency when calling off-chain Oracle nodes
  - 70% normal, 15% latency spike, 10% high latency, 5% HTTP 504 timeout

Active Governance:
  - Accepts dynamic config updates at /mgmt/* endpoints
  - Timeout and behaviour modifiable at runtime by the Governance Layer
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import random
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from pydantic import BaseModel

# ─────────────────────────────────────────────────────────────────────────────
# OpenTelemetry Bootstrap
# ─────────────────────────────────────────────────────────────────────────────
OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")

resource = Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "ureg-gateway")})
tracer_provider = TracerProvider(resource=resource)
exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True)
tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("ureg.gateway")

HTTPXClientInstrumentor().instrument()

# ─────────────────────────────────────────────────────────────────────────────
# Dynamic Runtime Configuration (controlled by Governance Layer)
# ─────────────────────────────────────────────────────────────────────────────
_runtime_config: dict[str, Any] = {
    "oracle_timeout_seconds": 12.0,   # dynamically tightenable by governance
    "chaos_class_x_enabled": os.getenv("CHAOS_CLASS_X", "on").lower() != "off",
}

WORKER_URL = os.getenv("WORKER_URL", "http://worker:3000")
ML_URL = os.getenv("ML_URL", "http://ml-service:8001")
GOVERNANCE_URL = os.getenv("GOVERNANCE_URL", "http://governance:8002")


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(
    title="UREG API Gateway — Carbon Credit Oracle",
    description="Blockchain carbon credit transfer gateway with UREG non-determinism injection",
    version="1.0.0",
    lifespan=lifespan,
)

FastAPIInstrumentor.instrument_app(app)


# ─────────────────────────────────────────────────────────────────────────────
# Pydantic Models
# ─────────────────────────────────────────────────────────────────────────────
class CreditTransferRequest(BaseModel):
    user_id: str
    text: str  # credit transfer payload / description
    credit_amount: float = 100.0
    source_wallet: str = "0xDEADBEEF"
    destination_wallet: str = "0xC0FFEE00"


class TransferResponse(BaseModel):
    request_id: str
    worker_result: dict
    ml_result: dict
    oracle_result: dict
    timestamp: float
    trace_id: str
    nd_classes_triggered: list[str]


# ─────────────────────────────────────────────────────────────────────────────
# Class X: External Non-Determinism — Off-Chain Oracle Simulator
# ─────────────────────────────────────────────────────────────────────────────
async def external_oracle_provider(request_id: str, credit_amount: float) -> dict:
    """
    Simulates calling an off-chain Oracle node to verify carbon offset data.
    Randomly exhibits: normal, latency spike, high latency, or timeout.
    """
    with tracer.start_as_current_span("oracle.verify_carbon_offset") as span:
        span.set_attribute("nd.class", "X")
        span.set_attribute("ureg.domain", "blockchain_carbon_credit")
        span.set_attribute("oracle.request_id", request_id)
        span.set_attribute("oracle.credit_amount", credit_amount)

        chaos_enabled = _runtime_config["chaos_class_x_enabled"]
        timeout_s = _runtime_config["oracle_timeout_seconds"]

        roll = random.random()

        if not chaos_enabled or roll < 0.70:
            # Normal path
            span.set_attribute("nd.event", "normal")
            span.set_attribute("oracle.status", "verified")
            return {
                "oracle_status": "verified",
                "offset_certificate": f"CERT-{uuid.uuid4().hex[:8].upper()}",
                "latency_class": "normal",
                "chaos_enabled": chaos_enabled,
            }

        elif roll < 0.85:
            # 15%: latency spike (simulates congested Oracle network)
            delay = random.uniform(2.0, 5.0)
            span.set_attribute("nd.event", "latency_spike")
            span.set_attribute("oracle.delay_seconds", delay)
            await asyncio.sleep(delay)
            return {
                "oracle_status": "verified_slow",
                "offset_certificate": f"CERT-{uuid.uuid4().hex[:8].upper()}",
                "latency_class": "spike",
                "delay_seconds": round(delay, 3),
            }

        elif roll < 0.95:
            # 10%: very high latency (Oracle node under load)
            delay = random.uniform(5.0, 10.0)
            span.set_attribute("nd.event", "high_latency")
            span.set_attribute("oracle.delay_seconds", delay)
            await asyncio.sleep(min(delay, timeout_s - 0.5))
            return {
                "oracle_status": "verified_degraded",
                "offset_certificate": None,
                "latency_class": "high",
                "delay_seconds": round(delay, 3),
            }

        else:
            # 5%: timeout (Oracle unreachable)
            span.set_attribute("nd.event", "timeout")
            span.set_attribute("oracle.error", "gateway_timeout")
            span.set_attribute("error", True)
            raise HTTPException(
                status_code=504,
                detail={
                    "error": "Oracle Gateway Timeout",
                    "message": "Off-chain Oracle node did not respond in time",
                    "nd_class": "X",
                    "request_id": request_id,
                },
            )


# ─────────────────────────────────────────────────────────────────────────────
# Main Endpoint
# ─────────────────────────────────────────────────────────────────────────────
@app.post("/predict", response_model=TransferResponse)
async def predict(request: CreditTransferRequest, http_request: Request):
    """
    Accept a carbon credit transfer, run through oracle validation, mempool
    worker validation, and ML fraud detection. Aggregate and return results.
    """
    request_id = str(uuid.uuid4())
    start_time = time.time()
    nd_classes: list[str] = []

    with tracer.start_as_current_span("gateway.predict") as root_span:
        root_span.set_attribute("request.id", request_id)
        root_span.set_attribute("request.user_id", request.user_id)
        root_span.set_attribute("request.credit_amount", request.credit_amount)
        root_span.set_attribute("request.source_wallet", request.source_wallet)

        # Compute deterministic hash of the input for D(f) grouping
        payload_str = (
            f"{request.user_id}:{request.text}:{request.credit_amount}:"
            f"{request.source_wallet}:{request.destination_wallet}"
        )
        request_hash = hashlib.sha256(payload_str.encode()).hexdigest()[:16]
        root_span.set_attribute("request.hash", request_hash)

        # Retrieve current trace_id for cross-reference
        ctx = root_span.get_span_context()
        trace_id_hex = format(ctx.trace_id, "032x")

        async with httpx.AsyncClient(
            timeout=_runtime_config["oracle_timeout_seconds"]
        ) as client:

            # ── Class X: Oracle verification ──────────────────────────────
            try:
                oracle_result = await external_oracle_provider(request_id, request.credit_amount)
                nd_classes.append("X")
                root_span.set_attribute("nd.class_x.triggered", True)
            except HTTPException as exc:
                # Propagate Oracle timeout to caller
                oracle_result = {"oracle_status": "timeout", "error": str(exc.detail)}
                nd_classes.append("X")
                root_span.set_attribute("nd.class_x.timeout", True)

            # ── Service B: Mempool Validation (Class T + L) ───────────────
            try:
                worker_payload = {
                    "request_id": request_id,
                    "request_hash": request_hash,
                    "credit_amount": request.credit_amount,
                    "source_wallet": request.source_wallet,
                    "destination_wallet": request.destination_wallet,
                }
                worker_resp = await client.post(
                    f"{WORKER_URL}/validate", json=worker_payload
                )
                worker_result = worker_resp.json()
                if worker_result.get("nd_classes"):
                    nd_classes.extend(worker_result["nd_classes"])
            except Exception as exc:
                worker_result = {"error": str(exc), "worker_status": "unavailable"}

            # ── Service C: ML Fraud Detection (Class I) ───────────────────
            try:
                ml_payload = {
                    "request_id": request_id,
                    "features": [
                        request.credit_amount / 1000.0,
                        len(request.text) / 100.0,
                        hash(request.source_wallet) % 1000 / 1000.0,
                    ],
                }
                ml_resp = await client.post(
                    f"{ML_URL}/predict", json=ml_payload
                )
                ml_result = ml_resp.json()
                if ml_result.get("nd_classes"):
                    nd_classes.extend(ml_result["nd_classes"])
            except Exception as exc:
                ml_result = {"error": str(exc), "ml_status": "unavailable"}

        # ── Report to Governance Layer ─────────────────────────────────────
        try:
            governance_payload = {
                "request_id": request_id,
                "request_hash": request_hash,
                "trace_id": trace_id_hex,
                "nd_classes": list(set(nd_classes)),
                "worker_result": worker_result,
                "ml_result": ml_result,
                "oracle_result": oracle_result,
                "duration_ms": round((time.time() - start_time) * 1000, 2),
            }
            async with httpx.AsyncClient(timeout=2.0) as gov_client:
                await gov_client.post(
                    f"{GOVERNANCE_URL}/ingest", json=governance_payload
                )
        except Exception:
            pass  # Governance errors must never fail user requests

        return TransferResponse(
            request_id=request_id,
            worker_result=worker_result,
            ml_result=ml_result,
            oracle_result=oracle_result,
            timestamp=time.time(),
            trace_id=trace_id_hex,
            nd_classes_triggered=list(set(nd_classes)),
        )


# ─────────────────────────────────────────────────────────────────────────────
# Management Endpoints (called by Active Governance Layer)
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/mgmt/config")
async def get_config():
    """Return current runtime configuration."""
    return _runtime_config


@app.post("/mgmt/config")
async def update_config(updates: dict):
    """
    Allow Governance Layer to dynamically tighten/loosen config.
    Example: {"oracle_timeout_seconds": 3.0}
    """
    for key, value in updates.items():
        if key in _runtime_config:
            _runtime_config[key] = value
    return {"status": "ok", "config": _runtime_config}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ureg-gateway"}
