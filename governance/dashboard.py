"""
UREG Governance Dashboard
==========================
Streamlit dashboard for real-time observability of the UREG Carbon Credit System.

Displays:
  - Live summary metrics (Total Requests, Unique Inputs, Avg D(f), Max D(f))
  - D(f) over time chart (with P, O, T component breakdown)
  - Non-determinism class frequency chart (X, T, L, I, E)
  - Active Governance Remediations
  - Trace Explorer (search by request_id or trace_id)
"""

import json
import sqlite3
import time
from pathlib import Path

import pandas as pd
import streamlit as st

# ─────────────────────────────────────────────────────────────────────────────
# Page Config
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="UREG Governance Dashboard",
    page_icon="⛓️",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = "/data/ureg.db"

# ─────────────────────────────────────────────────────────────────────────────
# Custom CSS
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .main { background: #0a0e1a; }
    .stApp { background: linear-gradient(135deg, #0a0e1a 0%, #0d1525 50%, #0a1220 100%); }

    .metric-card {
        background: linear-gradient(145deg, rgba(20,30,50,0.95), rgba(15,25,45,0.9));
        border: 1px solid rgba(0,200,255,0.2);
        border-radius: 16px;
        padding: 20px 24px;
        text-align: center;
        box-shadow: 0 4px 24px rgba(0,200,255,0.08);
    }
    .metric-card h3 { color: #8ba3c7; font-size: 0.8rem; font-weight: 600;
                       text-transform: uppercase; letter-spacing: 1.5px; margin: 0 0 8px; }
    .metric-card .value { color: #00e5ff; font-size: 2.4rem; font-weight: 700; line-height: 1; }
    .metric-card .sub { color: #4a6fa5; font-size: 0.75rem; margin-top: 4px; }

    .df-high { color: #ff4757 !important; }
    .df-med  { color: #ffa502 !important; }
    .df-low  { color: #2ed573 !important; }

    .section-title {
        color: #00e5ff; font-size: 1.1rem; font-weight: 700;
        text-transform: uppercase; letter-spacing: 2px;
        border-bottom: 1px solid rgba(0,200,255,0.2);
        padding-bottom: 8px; margin: 24px 0 16px;
    }

    .remediation-badge {
        display: inline-block; padding: 3px 10px; border-radius: 20px;
        font-size: 0.7rem; font-weight: 600; text-transform: uppercase;
        background: rgba(255,71,87,0.15); color: #ff4757;
        border: 1px solid rgba(255,71,87,0.4);
    }
    .ok-badge {
        background: rgba(46,213,115,0.15); color: #2ed573;
        border: 1px solid rgba(46,213,115,0.4);
    }

    .trace-card {
        background: rgba(15,25,45,0.6); border: 1px solid rgba(0,200,255,0.1);
        border-radius: 12px; padding: 12px 16px; margin: 6px 0;
        font-family: 'JetBrains Mono', monospace; font-size: 0.78rem;
    }
    .stButton > button {
        background: linear-gradient(135deg, #0080ff, #00c8ff);
        color: white; border: none; border-radius: 8px;
        font-weight: 600; padding: 8px 20px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# DB Helpers
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_resource
def get_connection():
    db = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=5.0)
    db.row_factory = sqlite3.Row
    return db


def query(sql: str, params: tuple = ()) -> list[dict]:
    try:
        conn = get_connection()
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        return []


def query_one(sql: str, params: tuple = ()) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None


# ─────────────────────────────────────────────────────────────────────────────
# Header
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div style="text-align:center; padding: 32px 0 16px;">
      <h1 style="background: linear-gradient(135deg, #00e5ff, #0080ff, #7c3aed);
                 -webkit-background-clip: text; -webkit-text-fill-color: transparent;
                 font-size: 2.4rem; font-weight: 800; letter-spacing: -0.5px; margin:0;">
        ⛓️ UREG Governance Dashboard
      </h1>
      <p style="color: #4a6fa5; margin-top: 8px; font-size: 0.9rem;">
        Carbon Credit Transfer System · Non-Determinism Observatory
      </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# Sidebar Controls
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Dashboard Controls")
    refresh_rate = st.slider("Auto-refresh (seconds)", 5, 60, 10)
    show_raw = st.checkbox("Show raw trace data", value=False)
    chart_limit = st.slider("Time series points", 50, 500, 200)

    st.markdown("---")
    st.markdown("### 🔍 Trace Explorer")
    search_input = st.text_input("Search request_id / trace_id", placeholder="Enter ID...")

    st.markdown("---")
    st.markdown(
        "<small style='color:#4a6fa5'>UREG Framework v1.0 · Carbon Credit Domain</small>",
        unsafe_allow_html=True,
    )

# ─────────────────────────────────────────────────────────────────────────────
# Summary Metrics
# ─────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📊 Live Metrics</div>', unsafe_allow_html=True)

summary_row = query_one(
    """SELECT
       COUNT(DISTINCT request_hash) as unique_inputs,
       AVG(degree_nondeterminism) as avg_df,
       MAX(degree_nondeterminism) as max_df,
       SUM(class_x_count) as cx, SUM(class_t_count) as ct,
       SUM(class_l_count) as cl, SUM(class_i_count) as ci, SUM(class_e_count) as ce
       FROM metrics"""
)
total_req = query_one("SELECT COUNT(*) as c FROM requests")
gov_actions = query_one("SELECT COUNT(*) as c FROM governance_actions WHERE success=1")

total = total_req["c"] if total_req else 0
unique = summary_row["unique_inputs"] if summary_row else 0
avg_df = round(summary_row["avg_df"] or 0, 3) if summary_row else 0
max_df = round(summary_row["max_df"] or 0, 3) if summary_row else 0
remediations = gov_actions["c"] if gov_actions else 0

df_class = "df-high" if avg_df > 0.65 else ("df-med" if avg_df > 0.35 else "df-low")

col1, col2, col3, col4, col5 = st.columns(5)
with col1:
    st.markdown(f'<div class="metric-card"><h3>Total Requests</h3><div class="value">{total}</div></div>', unsafe_allow_html=True)
with col2:
    st.markdown(f'<div class="metric-card"><h3>Unique Inputs</h3><div class="value">{unique}</div></div>', unsafe_allow_html=True)
with col3:
    st.markdown(f'<div class="metric-card"><h3>Avg D(f)</h3><div class="value {df_class}">{avg_df:.3f}</div><div class="sub">α·P + β·O + γ·T</div></div>', unsafe_allow_html=True)
with col4:
    st.markdown(f'<div class="metric-card"><h3>Max D(f)</h3><div class="value df-high">{max_df:.3f}</div></div>', unsafe_allow_html=True)
with col5:
    st.markdown(f'<div class="metric-card"><h3>Remediations</h3><div class="value" style="color:#ffa502">{remediations}</div></div>', unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# Charts Row
# ─────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📈 Analysis</div>', unsafe_allow_html=True)
chart_col1, chart_col2 = st.columns([3, 2])

# D(f) over time
with chart_col1:
    st.markdown("**D(f) Degree of Non-Determinism Over Time**")
    ts_rows = query(
        """SELECT degree_nondeterminism, path_divergence, output_divergence, timing_divergence, computed_at
           FROM metrics ORDER BY computed_at DESC LIMIT ?""",
        (chart_limit,),
    )
    if ts_rows:
        df_ts = pd.DataFrame(ts_rows)
        df_ts = df_ts.sort_values("computed_at").reset_index(drop=True)
        df_ts.index.name = "sample"
        st.line_chart(
            df_ts[["degree_nondeterminism", "path_divergence", "output_divergence", "timing_divergence"]],
            color=["#ff4757", "#00c8ff", "#ffa502", "#2ed573"],
        )
    else:
        st.info("No D(f) data yet. Run the load generator to populate.")

# ND class frequency
with chart_col2:
    st.markdown("**Non-Determinism Class Frequency**")
    if summary_row:
        classes_df = pd.DataFrame(
            {
                "Class": ["X (External)", "T (Temporal)", "L (Logical)", "I (Intelligent)", "E (Environmental)"],
                "Count": [
                    summary_row.get("cx") or 0,
                    summary_row.get("ct") or 0,
                    summary_row.get("cl") or 0,
                    summary_row.get("ci") or 0,
                    summary_row.get("ce") or 0,
                ],
            }
        ).set_index("Class")
        st.bar_chart(classes_df)
    else:
        st.info("No class data yet.")

# ─────────────────────────────────────────────────────────────────────────────
# Active Governance Remediations
# ─────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🛡️ Active Governance Actions</div>', unsafe_allow_html=True)
actions = query(
    "SELECT * FROM governance_actions ORDER BY created_at DESC LIMIT 20"
)
if actions:
    for action in actions:
        badge = "ok-badge" if action.get("success") else "remediation-badge"
        label = "✅ SUCCESS" if action.get("success") else "❌ FAILED"
        st.markdown(
            f"""<div class="trace-card">
            <span class="remediation-badge {badge}">{label}</span>
            &nbsp; <b>{action['action_type']}</b> → <b>{action['target_service']}</b>
            &nbsp; | D(f) trigger: <b>{action.get('trigger_df', 0):.3f}</b>
            &nbsp; | {action['created_at']}
            </div>""",
            unsafe_allow_html=True,
        )
else:
    st.markdown(
        '<div class="trace-card" style="color:#4a6fa5">No governance actions yet. D(f) must exceed 0.65 to trigger remediation.</div>',
        unsafe_allow_html=True,
    )

# ─────────────────────────────────────────────────────────────────────────────
# Trace Explorer
# ─────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🔎 Trace Explorer</div>', unsafe_allow_html=True)

if search_input:
    traces = query(
        """SELECT t.*, r.request_hash, r.nd_classes, r.duration_ms, r.created_at as req_time
           FROM traces t JOIN requests r ON t.request_id = r.request_id
           WHERE t.request_id LIKE ? OR t.trace_id LIKE ?
           LIMIT 20""",
        (f"%{search_input}%", f"%{search_input}%"),
    )
    if traces:
        for t in traces:
            nd = json.loads(t.get("nd_classes") or "[]")
            nd_str = " ".join([f"Class {c}" for c in nd])
            st.markdown(
                f"""<div class="trace-card">
                <b>request_id:</b> {t['request_id']}<br>
                <b>trace_id:</b> {t.get('trace_id','—')}<br>
                <b>hash:</b> {t['request_hash']} &nbsp;
                <b>exec_order:</b> {t.get('execution_order','—')} &nbsp;
                <b>oracle:</b> {t.get('oracle_status','—')} &nbsp;
                <b>fraud_score:</b> {t.get('fraud_score','—')} &nbsp;
                <b>lost_updates:</b> {t.get('lost_updates',0)}<br>
                <b>ND Classes:</b> {nd_str or '—'} &nbsp;
                <b>duration_ms:</b> {t.get('duration_ms','—')}<br>
                <b>time:</b> {t.get('req_time','—')}
                </div>""",
                unsafe_allow_html=True,
            )
            if show_raw:
                with st.expander("Raw data"):
                    st.json(t)
    else:
        st.warning(f"No traces found matching '{search_input}'")
else:
    # Show recent traces
    recent = query(
        """SELECT t.request_id, t.trace_id, r.request_hash, t.execution_order,
           t.oracle_status, t.fraud_score, t.lost_updates, r.duration_ms, r.created_at
           FROM traces t JOIN requests r ON t.request_id = r.request_id
           ORDER BY t.timestamp DESC LIMIT 15""",
    )
    if recent:
        st.markdown("**Recent Traces**")
        df_recent = pd.DataFrame(recent)
        st.dataframe(df_recent, use_container_width=True)
    else:
        st.info("No traces yet. Send requests to POST /predict on the gateway.")

# ─────────────────────────────────────────────────────────────────────────────
# Auto-refresh
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    f"<div style='text-align:right;color:#2a3a5c;font-size:0.72rem;margin-top:32px;'>"
    f"Auto-refreshing every {refresh_rate}s · Last update: {time.strftime('%H:%M:%S')}"
    f"</div>",
    unsafe_allow_html=True,
)
time.sleep(refresh_rate)
st.rerun()
