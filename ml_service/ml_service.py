"""
SERVICE C — UREG ML Fraud Detection Service
================================================
Carbon Credit Transfer System — AI-based Transfer Fraud Detector

Injects Class I Non-Determinism:
  Monte Carlo Dropout via model.train() during inference.
  Identical inputs produce stochastically different fraud scores.

Active Governance:
  /mgmt/config endpoint allows Governance Layer to force
  deterministic mode (dropout_rate -> 0.0) at runtime.
"""

from __future__ import annotations

import os
import statistics
import uuid
from contextlib import asynccontextmanager
from typing import Any

import torch
import torch.nn as nn
import numpy as np
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from pydantic import BaseModel

# ─────────────────────────────────────────────────────────────────────────────
# OpenTelemetry Bootstrap
# ─────────────────────────────────────────────────────────────────────────────
OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")

resource = Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "ureg-ml")})
tracer_provider = TracerProvider(resource=resource)
exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT, insecure=True)
tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("ureg.ml")

# ─────────────────────────────────────────────────────────────────────────────
# Fraud Detection Neural Network (untrained, random weights intentional)
# ─────────────────────────────────────────────────────────────────────────────
class CarbonCreditFraudDetector(nn.Module):
    """
    Small MLP with Dropout for Monte Carlo inference.
    Weights are intentionally random (not trained) — for non-determinism demo.
    """

    def __init__(self, input_dim: int = 3, dropout_rate: float = 0.5):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, 32),
            nn.ReLU(),
            nn.Dropout(p=dropout_rate),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Dropout(p=dropout_rate),
            nn.Linear(16, 1),
            nn.Sigmoid(),
        )
        # Intentionally keep random weights
        torch.manual_seed(int.from_bytes(b"ureg-carbon-credit", "big") % (2**31))
        for layer in self.net:
            if isinstance(layer, nn.Linear):
                nn.init.xavier_normal_(layer.weight)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


# ─────────────────────────────────────────────────────────────────────────────
# Runtime Configuration (governed by Active Governance Layer)
# ─────────────────────────────────────────────────────────────────────────────
_runtime_config: dict[str, Any] = {
    "dropout_rate": 0.5,
    "mc_samples": 5,
    "chaos_class_i_enabled": os.getenv("CHAOS_CLASS_I", "on").lower() != "off",
    "force_deterministic": False,  # Governance sets to True to remediate
}

# Load model
_model = CarbonCreditFraudDetector(input_dim=3, dropout_rate=_runtime_config["dropout_rate"])


def rebuild_model():
    """Rebuild model with current dropout config — called after governance update."""
    global _model
    _model = CarbonCreditFraudDetector(
        input_dim=3,
        dropout_rate=_runtime_config["dropout_rate"],
    )


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    tracer_provider.shutdown()


app = FastAPI(
    title="UREG ML Service — Carbon Credit Fraud Detector",
    description="Monte Carlo Dropout inference demonstrating Class I non-determinism",
    version="1.0.0",
    lifespan=lifespan,
)

FastAPIInstrumentor.instrument_app(app)


class MLPredictRequest(BaseModel):
    request_id: str
    features: list[float]


@app.post("/predict")
async def predict(request: MLPredictRequest):
    """
    Run Monte Carlo Dropout inference on the fraud detection model.
    Returns stochastic fraud probability scores for identical inputs.
    """
    with tracer.start_as_current_span("ml.fraud_detection_inference") as span:
        span.set_attribute("nd.class", "I")
        span.set_attribute("ureg.domain", "blockchain_carbon_credit")
        span.set_attribute("ml.request_id", request.request_id)
        span.set_attribute("ml.mc_samples", _runtime_config["mc_samples"])
        span.set_attribute("ml.dropout_rate", _runtime_config["dropout_rate"])

        chaos_enabled = _runtime_config["chaos_class_i_enabled"]
        force_det = _runtime_config["force_deterministic"]

        features = torch.tensor([request.features[:3]], dtype=torch.float32)
        # Pad if fewer than 3 features
        while features.shape[1] < 3:
            features = torch.cat([features, torch.zeros(1, 1)], dim=1)

        scores: list[float] = []

        if chaos_enabled and not force_det:
            # Class I: Enable Monte Carlo Dropout (model.train() keeps dropout active)
            _model.train()
            span.set_attribute("nd.event", "monte_carlo_dropout_active")
            with torch.no_grad():
                for _ in range(_runtime_config["mc_samples"]):
                    output = _model(features)
                    scores.append(round(output.item(), 4))
        else:
            # Deterministic: model.eval() disables dropout
            _model.eval()
            span.set_attribute("nd.event", "deterministic_eval")
            with torch.no_grad():
                output = _model(features)
                score = round(output.item(), 4)
                scores = [score] * _runtime_config["mc_samples"]

        mean_score = round(statistics.mean(scores), 4)
        variance = round(statistics.variance(scores) if len(scores) > 1 else 0.0, 6)
        is_fraud = mean_score > 0.5

        span.set_attribute("ml.fraud_score_mean", mean_score)
        span.set_attribute("ml.fraud_score_variance", variance)
        span.set_attribute("ml.is_fraud", is_fraud)
        span.set_attribute("ml.scores", str(scores))

        return {
            "request_id": request.request_id,
            "fraud_scores": scores,
            "fraud_score_mean": mean_score,
            "fraud_score_variance": variance,
            "is_fraud": is_fraud,
            "mc_samples": _runtime_config["mc_samples"],
            "dropout_rate": _runtime_config["dropout_rate"],
            "force_deterministic": force_det,
            "nd_classes": ["I"] if (chaos_enabled and not force_det) else [],
            "chaos_i_enabled": chaos_enabled,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Management Endpoints
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/mgmt/config")
async def get_config():
    return _runtime_config


@app.post("/mgmt/config")
async def update_config(updates: dict):
    """
    Allow Governance Layer to force deterministic mode:
    POST {"force_deterministic": true, "dropout_rate": 0.0}
    """
    for key, value in updates.items():
        if key in _runtime_config:
            _runtime_config[key] = value
    if "dropout_rate" in updates:
        rebuild_model()
    return {"status": "ok", "config": _runtime_config}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ureg-ml"}
