# ============================================================
# UREG Framework — Makefile
# ============================================================

.PHONY: up down build restart logs status test load-test \
        chaos-enable-all chaos-disable-all chaos-status \
        open-dashboard open-jaeger open-gateway shell-gateway \
        clean help

# Default target
help:
	@echo ""
	@echo "  ⛓️  UREG Framework — Command Reference"
	@echo "  ─────────────────────────────────────────────────"
	@echo "  make up              Build and start all services"
	@echo "  make down            Stop and remove containers"
	@echo "  make build           Rebuild all images"
	@echo "  make restart         Restart all services"
	@echo "  make logs            Follow all service logs"
	@echo "  make status          Show service health status"
	@echo ""
	@echo "  make test            Send 1 test request"
	@echo "  make load-test       Run 1000-request load test"
	@echo ""
	@echo "  make chaos-enable-all   Enable all UREG classes"
	@echo "  make chaos-disable-all  Disable all UREG classes"
	@echo "  make chaos-status       Show chaos injection state"
	@echo ""
	@echo "  make open-dashboard  Open Streamlit dashboard"
	@echo "  make open-jaeger     Open Jaeger trace UI"
	@echo "  make clean           Remove volumes and images"
	@echo "  ─────────────────────────────────────────────────"

# ── Core Docker operations ─────────────────────────────────
up:
	cp -n .env.example .env 2>/dev/null || true
	docker compose up --build -d
	@echo ""
	@echo "  ✅ UREG is running!"
	@echo "  Dashboard:  http://localhost:8501"
	@echo "  Jaeger:     http://localhost:16686"
	@echo "  Gateway:    http://localhost:8000/docs"

down:
	docker compose down

build:
	docker compose build --no-cache

restart:
	docker compose restart

logs:
	docker compose logs -f --tail=100

status:
	@echo "Service Status:"
	@curl -sf http://localhost:8000/health && echo "  Gateway   ✅" || echo "  Gateway   ❌"
	@curl -sf http://localhost:3000/health && echo "  Worker    ✅" || echo "  Worker    ❌"
	@curl -sf http://localhost:8001/health && echo "  ML        ✅" || echo "  ML        ❌"
	@curl -sf http://localhost:8002/health && echo "  Governance✅" || echo "  Governance❌"

# ── Testing ────────────────────────────────────────────────
test:
	curl -s -X POST http://localhost:8000/predict \
	  -H "Content-Type: application/json" \
	  -d '{"user_id":"researcher-001","text":"Transfer 500 carbon credits","credit_amount":500.0,"source_wallet":"0xDEADBEEF","destination_wallet":"0xC0FFEE00"}' \
	  | python -m json.tool

load-test:
	python testing/load_generator.py

# ── Chaos Injector shortcuts ───────────────────────────────
chaos-enable-all:
	bash chaos-injector.sh --enable all

chaos-disable-all:
	bash chaos-injector.sh --disable all

chaos-status:
	bash chaos-injector.sh --status

# ── Open URLs ─────────────────────────────────────────────
open-dashboard:
	@python -c "import webbrowser; webbrowser.open('http://localhost:8501')" 2>/dev/null || \
	  echo "Open: http://localhost:8501"

open-jaeger:
	@python -c "import webbrowser; webbrowser.open('http://localhost:16686')" 2>/dev/null || \
	  echo "Open: http://localhost:16686"

open-gateway:
	@python -c "import webbrowser; webbrowser.open('http://localhost:8000/docs')" 2>/dev/null || \
	  echo "Open: http://localhost:8000/docs"

# ── Cleanup ────────────────────────────────────────────────
clean:
	docker compose down -v --remove-orphans
	docker image prune -f

# ── Shell access ───────────────────────────────────────────
shell-gateway:
	docker exec -it ureg-gateway bash

shell-worker:
	docker exec -it ureg-worker sh

shell-ml:
	docker exec -it ureg-ml bash
