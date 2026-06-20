# UREG Framework — Proof of Concept

> **Unified Reasoning and Engineering Governance Framework**  
> *A research-grade testbed for measuring non-determinism in AI-native distributed systems.*  
> Domain: **Blockchain-based Carbon Credit Transfer System**

---

## 🧬 What Is This?

UREG is a controlled proof-of-concept testbed for injecting, observing, and measuring selected sources of non-deterministic behaviour in an AI-native distributed microservice architecture.

The platform is designed to support controlled experiments. It does not by itself establish prevalence, causal generality, or real-world effectiveness of UREG without the accompanying empirical study.

The Governance Layer measures observed divergence and computes a quantitative **Degree of Non-Determinism** score:

$$D(f) = \alpha \cdot P + \beta \cdot O + \gamma \cdot T \quad (0 \leq D(f) \leq 1)$$

---

## 🏗️ Architecture

```
                    CLIENT (load_generator.py)
                           |
                           v
              ┌────────────────────────────┐
              │   API GATEWAY (FastAPI)    │  :8000
              │   Service A — Oracle Comm  │
              └─────────┬──────────┬───────┘
                        │          │
              ┌─────────▼──┐  ┌────▼──────────────┐
              │  MEMPOOL    │  │  ML FRAUD DETECTOR │
              │  VALIDATOR  │  │  Service C (PyTorch│  :8001
              │  Service B  │  │  Monte Carlo Drop) │
              │  (Node.js)  │  └────────────────────┘
              │  :3000      │
              └─────────────┘
                        │
              ┌─────────▼──────────────────┐
              │  OTel Collector             │  :4317/:4318
              └─────────┬──────────────────┘
                        │
              ┌─────────▼──────────────────┐
              │  Jaeger Trace Visualiser    │  :16686
              └─────────────────────────────┘
                        │
              ┌─────────▼──────────────────┐
              │  Governance Monitor         │  :8002
              │  Active Policy Engine       │
              │  SQLite D(f) Metrics DB     │
              └─────────┬──────────────────┘
                        │
              ┌─────────▼──────────────────┐
              │  Streamlit Dashboard        │  :8501
              └─────────────────────────────┘
```

---

## 🎭 Non-Determinism Classes

| Class | Name | Where | What Happens |
|-------|------|--------|--------------|
| **X** | External | Service A (Oracle) | Random latency spikes, high latency, HTTP 504 timeouts |
| **T** | Temporal | Service B (Mempool) | Async workers (A, B, C) complete in random order |
| **L** | Logical | Service B (Mempool) | Concurrent counter updates without locks → lost updates |
| **I** | Intelligent | Service C (ML) | Monte Carlo Dropout → stochastic fraud scores |
| **E** | Environmental | stress-injector | CPU bursts cause container contention |

---

## 📐 D(f) Formula

$$D(f) = \underbrace{0.4 \cdot P}_{\text{path divergence}} + \underbrace{0.4 \cdot O}_{\text{output divergence}} + \underbrace{0.2 \cdot T}_{\text{timing divergence}}$$

- **P** — fraction of unique execution paths across identical requests  
- **O** — fraction of unique output hashes across identical requests  
- **T** — normalised coefficient of variation of execution durations  

> **Note:** The current score is an experimental prototype metric used for controlled benchmark analysis. Its calibration, sensitivity, and limitations will be evaluated empirically before it is presented as a validated determinism index.

> **Note:** The 0.65 threshold is a configurable experimental policy setting, not a validated universal threshold. When `D(f) > 0.65`, the **Active Governance Engine** automatically remediates by tightening Oracle timeouts and forcing the ML model into deterministic mode.

---

## 🚀 Quick Start

### Prerequisites
- Docker Desktop (with Compose V2)
- At least 4 GB RAM available for Docker
- Ports 8000, 8001, 8002, 3000, 8501, 16686, 4317, 4318, 8888 free

### 1. Build and Start All Services

```bash
cd ureg-poc
docker compose up --build
```

Wait ~60 seconds for all services to be healthy.

### 2. Verify Services Are Up

```bash
curl http://localhost:8000/health          # API Gateway
curl http://localhost:3000/health          # Worker
curl http://localhost:8001/health          # ML Service
curl http://localhost:8002/health          # Governance Monitor
```

### 3. Send a Single Request

```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "researcher-001",
    "text": "Transfer 500 carbon credits from Acme Corp to GreenFutures LLC",
    "credit_amount": 500.0,
    "source_wallet": "0xDEADBEEF",
    "destination_wallet": "0xC0FFEE00"
  }'
```

Run this command multiple times — observe that `oracle_result`, `worker_result`, `ml_result`, and `nd_classes_triggered` all vary.

### 4. Run Load Test (1000 Requests)

```bash
pip install httpx
python testing/load_generator.py
```

### 5. Open the Dashboard

| Interface | URL |
|-----------|-----|
| **Streamlit Dashboard** | http://localhost:8501 |
| **Jaeger Trace UI** | http://localhost:16686 |
| **Governance API** | http://localhost:8002/metrics/summary |
| **API Gateway Docs** | http://localhost:8000/docs |

---

## 🎮 Chaos Injector

Interactively toggle non-determinism classes:

```bash
# On Linux/macOS:
chmod +x chaos-injector.sh

bash chaos-injector.sh --status              # Check current state
bash chaos-injector.sh --enable class-x     # Enable Oracle latency chaos
bash chaos-injector.sh --disable class-i    # Force ML to deterministic mode
bash chaos-injector.sh --enable all         # Enable all UREG classes
bash chaos-injector.sh --disable all        # Disable all (fully deterministic)
bash chaos-injector.sh --reset              # Restore default chaotic state
```

**On Windows (PowerShell), use WSL or Git Bash to run the script**, or call the management APIs directly:

```powershell
# Example: Disable Class I (ML becomes deterministic)
Invoke-RestMethod -Uri "http://localhost:8001/mgmt/config" `
  -Method POST -ContentType "application/json" `
  -Body '{"force_deterministic": true, "dropout_rate": 0.0}'
```

---

## 📊 Understanding the Output

A typical request response:

```json
{
  "request_id": "a3f2...",
  "oracle_result": {
    "oracle_status": "verified_slow",
    "latency_class": "spike",
    "delay_seconds": 3.42
  },
  "worker_result": {
    "mempool_validation": {
      "executionOrder": ["C", "A", "B"],
      "results": { "A": {...}, "B": {...}, "C": {...} }
    },
    "counter_result": {
      "expected_count": 20,
      "actual_count": 17,
      "lost_updates": 3,
      "race_detected": true
    }
  },
  "ml_result": {
    "fraud_scores": [0.81, 0.79, 0.84, 0.77, 0.82],
    "fraud_score_mean": 0.806,
    "fraud_score_variance": 0.000623,
    "is_fraud": true
  },
  "nd_classes_triggered": ["X", "T", "L", "I"]
}
```

---

## 🛡️ Active Governance

The Governance Monitor continuously monitors D(f). When it exceeds the configurable **0.65** threshold (an experimental policy setting, not a validated universal threshold):

1. **Tightens the API Gateway oracle timeout** from 12s → 3s (reduces Class X severity)
2. **Forces ML into `model.eval()` mode** with `dropout_rate=0.0` (eliminates Class I)

When D(f) falls below **0.35**, constraints are automatically released.

View governance actions:
```bash
curl http://localhost:8002/governance/actions
curl http://localhost:8002/governance/active_remediations
```

---

## 📁 Project Structure

```
ureg-poc/
├── docker-compose.yml              # Full Docker Compose configuration
├── chaos-injector.sh               # Interactive chaos injection CLI
├── README.md                       # This file
│
├── gateway/                        # Service A — API Gateway (FastAPI)
│   ├── app.py                      # Class X injection + orchestration
│   ├── requirements.txt
│   └── Dockerfile
│
├── worker/                         # Service B — Mempool Validator (Node.js)
│   ├── worker.js                   # Class T (async race) + Class L (data race)
│   ├── package.json
│   └── Dockerfile
│
├── ml_service/                     # Service C — Fraud Detector (PyTorch)
│   ├── ml_service.py               # Class I (Monte Carlo Dropout)
│   ├── requirements.txt
│   └── Dockerfile
│
├── governance/                     # Governance Monitor + Dashboard
│   ├── governance_monitor.py       # D(f) computation + active policy engine
│   ├── dashboard.py                # Streamlit observability dashboard
│   ├── schema.sql                  # SQLite schema
│   ├── entrypoint.sh               # Starts monitor + dashboard
│   ├── requirements.txt
│   └── Dockerfile
│
├── telemetry/
│   └── otel-collector-config.yaml  # OTel Collector → Jaeger + Governance
│
└── testing/
    └── load_generator.py           # 1000-request load test + report
```

---

## 🧪 Research Verification Checklist

- [ ] `curl /predict` multiple times → observe different `nd_classes_triggered`
- [ ] Jaeger UI → search "ureg-gateway" → compare spans across traces
- [ ] Dashboard → watch D(f) chart rise and fall
- [ ] Run load generator → see `path_variations > 1` and `output_variations > 1`
- [ ] Let D(f) exceed 0.65 → observe governance_actions table fill up
- [ ] `bash chaos-injector.sh --disable class-i` → ML scores become identical
- [ ] `bash chaos-injector.sh --disable all` → D(f) approaches 0

---

## 📜 License

MIT — Research use encouraged. Cite as: *UREG Framework PoC, 2024.*
