FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY governance_monitor.py .
COPY dashboard.py .
COPY schema.sql .

# Start both governance monitor (port 8002) and Streamlit (port 8501)
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

EXPOSE 8002 8501

ENTRYPOINT ["./entrypoint.sh"]
