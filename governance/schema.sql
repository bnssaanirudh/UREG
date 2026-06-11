-- UREG Governance Database Schema
-- Stores traces, requests, and computed D(f) metrics

CREATE TABLE IF NOT EXISTS requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id      TEXT    NOT NULL UNIQUE,
    request_hash    TEXT    NOT NULL,       -- SHA-256 of input (groups identical requests)
    trace_id        TEXT,
    user_id         TEXT,
    credit_amount   REAL,
    source_wallet   TEXT,
    destination_wallet TEXT,
    nd_classes      TEXT,                  -- JSON array: ["X","T","L","I","E"]
    duration_ms     REAL,
    timestamp       REAL    NOT NULL DEFAULT (strftime('%s', 'now')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS traces (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id      TEXT    NOT NULL,
    trace_id        TEXT,
    span_sequence   TEXT,                  -- JSON: ["gateway.predict","oracle.verify","mempool.validate","ml.fraud_detection_inference"]
    worker_result   TEXT,                  -- JSON blob
    ml_result       TEXT,                  -- JSON blob
    oracle_result   TEXT,                  -- JSON blob
    output_hash     TEXT,                  -- SHA-256 of outputs (for O divergence)
    execution_order TEXT,                  -- Recorded worker order e.g. "B->A->C"
    lost_updates    INTEGER DEFAULT 0,
    fraud_score     REAL,
    fraud_variance  REAL,
    oracle_status   TEXT,
    timestamp       REAL    NOT NULL DEFAULT (strftime('%s', 'now')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (request_id) REFERENCES requests(request_id)
);

CREATE TABLE IF NOT EXISTS metrics (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    request_hash            TEXT    NOT NULL,   -- Groups identical inputs
    trace_count             INTEGER DEFAULT 1,  -- Number of runs for this hash
    degree_nondeterminism   REAL,               -- D(f) = alpha*P + beta*O + gamma*T
    path_divergence         REAL,               -- P: path variation 0-1
    output_divergence       REAL,               -- O: output variation 0-1
    timing_divergence       REAL,               -- T: timing variance 0-1
    class_x_count           INTEGER DEFAULT 0,
    class_t_count           INTEGER DEFAULT 0,
    class_l_count           INTEGER DEFAULT 0,
    class_i_count           INTEGER DEFAULT 0,
    class_e_count           INTEGER DEFAULT 0,
    mean_duration_ms        REAL,
    std_duration_ms         REAL,
    computed_at             TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS governance_actions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger_hash    TEXT,                  -- Which request_hash triggered remediation
    trigger_df      REAL,                  -- D(f) value that triggered action
    action_type     TEXT    NOT NULL,      -- e.g. "tighten_timeout", "force_deterministic_ml"
    target_service  TEXT,                  -- e.g. "gateway", "ml-service"
    payload         TEXT,                  -- JSON of what was sent
    response_status INTEGER,
    success         INTEGER DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_requests_hash      ON requests(request_hash);
CREATE INDEX IF NOT EXISTS idx_traces_request_id  ON traces(request_id);
CREATE INDEX IF NOT EXISTS idx_metrics_hash       ON metrics(request_hash);
CREATE INDEX IF NOT EXISTS idx_metrics_computed   ON metrics(computed_at);
