#!/bin/sh
# Entrypoint: Start Governance Monitor API + Streamlit Dashboard concurrently

set -e

echo "Starting UREG Governance Monitor on :8002..."
uvicorn governance_monitor:app --host 0.0.0.0 --port 8002 --workers 1 &
MONITOR_PID=$!

echo "Starting UREG Streamlit Dashboard on :8501..."
streamlit run dashboard.py \
    --server.port=8501 \
    --server.address=0.0.0.0 \
    --server.headless=true \
    --server.enableCORS=false \
    --server.enableXsrfProtection=false \
    &
DASHBOARD_PID=$!

echo "Both services started. Monitor PID=$MONITOR_PID, Dashboard PID=$DASHBOARD_PID"

# Keep container alive; exit if either process dies
wait -n $MONITOR_PID $DASHBOARD_PID
echo "A process exited. Shutting down."
kill $MONITOR_PID $DASHBOARD_PID 2>/dev/null || true
