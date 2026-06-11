/**
 * SERVICE B — UREG Mempool Validator (Node.js / Express)
 * ========================================================
 * Carbon Credit Transfer System — Local Mempool Validation
 *
 * Injects:
 *   Class T — Temporal Non-Determinism
 *     Async workers (A, B, C) with random delays; execution order varies.
 *   Class L — Logical Non-Determinism
 *     Shared counter updated concurrently without locks; produces data races
 *     simulating mempool state corruption.
 */

"use strict";

// ─────────────────────────────────────────────────────────────────────────────
// OpenTelemetry Bootstrap (must be first)
// ─────────────────────────────────────────────────────────────────────────────
const { NodeSDK } = require("@opentelemetry/sdk-node");
const { OTLPTraceExporter } = require("@opentelemetry/exporter-trace-otlp-http");
const { Resource } = require("@opentelemetry/resources");
const { SemanticResourceAttributes } = require("@opentelemetry/semantic-conventions");
const { HttpInstrumentation } = require("@opentelemetry/instrumentation-http");
const { ExpressInstrumentation } = require("@opentelemetry/instrumentation-express");
const { trace, context, SpanStatusCode } = require("@opentelemetry/api");

const OTEL_ENDPOINT = process.env.OTEL_EXPORTER_OTLP_ENDPOINT || "http://otel-collector:4318";

const sdk = new NodeSDK({
  resource: new Resource({
    [SemanticResourceAttributes.SERVICE_NAME]:
      process.env.OTEL_SERVICE_NAME || "ureg-worker",
  }),
  traceExporter: new OTLPTraceExporter({
    url: `${OTEL_ENDPOINT}/v1/traces`,
  }),
  instrumentations: [new HttpInstrumentation(), new ExpressInstrumentation()],
});

sdk.start();

process.on("SIGTERM", () => sdk.shutdown().finally(() => process.exit(0)));

// ─────────────────────────────────────────────────────────────────────────────
// App Setup
// ─────────────────────────────────────────────────────────────────────────────
const express = require("express");
const app = express();
app.use(express.json());

const PORT = parseInt(process.env.PORT || "3000", 10);
const CHAOS_CLASS_T = (process.env.CHAOS_CLASS_T || "on").toLowerCase() !== "off";
const CHAOS_CLASS_L = (process.env.CHAOS_CLASS_L || "on").toLowerCase() !== "off";

const tracer = trace.getTracer("ureg.worker");

// ─────────────────────────────────────────────────────────────────────────────
// Runtime Config (modifiable by Governance Layer via /mgmt/config)
// ─────────────────────────────────────────────────────────────────────────────
const runtimeConfig = {
  chaosClassTEnabled: CHAOS_CLASS_T,
  chaosClassLEnabled: CHAOS_CLASS_L,
  maxWorkerDelayMs: 500,
  concurrentUpdates: 20,
};

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const randomDelay = (maxMs = 500) =>
  Math.floor(Math.random() * maxMs) + 10;

// ─────────────────────────────────────────────────────────────────────────────
// Class T — Temporal Non-Determinism
// Async mempool validation workers with non-deterministic completion order
// ─────────────────────────────────────────────────────────────────────────────
async function mempoolWorkerA(span, creditAmount) {
  const delay = randomDelay(runtimeConfig.maxWorkerDelayMs);
  await sleep(delay);
  span.addEvent("worker_a_complete", {
    "worker.id": "A",
    "worker.delay_ms": delay,
    "worker.check": "balance_verification",
    "worker.credit_amount": creditAmount,
  });
  return { worker: "A", check: "balance_verification", valid: creditAmount > 0, delay_ms: delay };
}

async function mempoolWorkerB(span, sourceWallet) {
  const delay = randomDelay(runtimeConfig.maxWorkerDelayMs);
  await sleep(delay);
  span.addEvent("worker_b_complete", {
    "worker.id": "B",
    "worker.delay_ms": delay,
    "worker.check": "wallet_signature",
    "worker.wallet": sourceWallet,
  });
  return {
    worker: "B",
    check: "wallet_signature",
    valid: sourceWallet.startsWith("0x"),
    delay_ms: delay,
  };
}

async function mempoolWorkerC(span, destinationWallet) {
  const delay = randomDelay(runtimeConfig.maxWorkerDelayMs);
  await sleep(delay);
  span.addEvent("worker_c_complete", {
    "worker.id": "C",
    "worker.delay_ms": delay,
    "worker.check": "duplicate_detection",
    "worker.wallet": destinationWallet,
  });
  return {
    worker: "C",
    check: "duplicate_detection",
    valid: Math.random() > 0.05, // 5% chance of flagging duplicate
    delay_ms: delay,
  };
}

async function runMempoolValidation(requestId, creditAmount, sourceWallet, destinationWallet) {
  return tracer.startActiveSpan("mempool.validate_transfer", async (span) => {
    span.setAttribute("nd.class", "T");
    span.setAttribute("ureg.domain", "blockchain_carbon_credit");
    span.setAttribute("mempool.request_id", requestId);

    const executionOrder = [];
    const results = {};

    if (!runtimeConfig.chaosClassTEnabled) {
      // Deterministic fallback: run in order
      results["A"] = await mempoolWorkerA(span, creditAmount);
      executionOrder.push("A");
      results["B"] = await mempoolWorkerB(span, sourceWallet);
      executionOrder.push("B");
      results["C"] = await mempoolWorkerC(span, destinationWallet);
      executionOrder.push("C");
    } else {
      // Non-deterministic: Promise.allSettled with race observer
      const workerPromises = [
        mempoolWorkerA(span, creditAmount).then((r) => {
          executionOrder.push("A");
          results["A"] = r;
          return r;
        }),
        mempoolWorkerB(span, sourceWallet).then((r) => {
          executionOrder.push("B");
          results["B"] = r;
          return r;
        }),
        mempoolWorkerC(span, destinationWallet).then((r) => {
          executionOrder.push("C");
          results["C"] = r;
          return r;
        }),
      ];

      await Promise.allSettled(workerPromises);
    }

    span.setAttribute("nd.execution_order", executionOrder.join("->"));
    span.setAttribute("nd.event", "worker_order_recorded");
    span.end();

    return { executionOrder, results };
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// Class L — Logical Non-Determinism
// Shared mempool counter updated concurrently without synchronisation
// Simulates: data races in mempool state during concurrent transfer validation
// ─────────────────────────────────────────────────────────────────────────────
async function runMempoolCounterRace(requestId) {
  return tracer.startActiveSpan("mempool.concurrent_state_update", async (span) => {
    span.setAttribute("nd.class", "L");
    span.setAttribute("ureg.domain", "blockchain_carbon_credit");
    span.setAttribute("mempool.request_id", requestId);

    let sharedMempoolCounter = 0;
    const expectedUpdates = runtimeConfig.concurrentUpdates;

    if (!runtimeConfig.chaosClassLEnabled) {
      // Deterministic fallback
      sharedMempoolCounter = expectedUpdates;
    } else {
      // Deliberately racy concurrent updates — no mutex
      const updates = Array.from({ length: expectedUpdates }, (_, i) =>
        (async () => {
          const jitter = randomDelay(30);
          await sleep(jitter);
          // Data race: read-modify-write without lock
          const current = sharedMempoolCounter;
          await sleep(randomDelay(5));
          sharedMempoolCounter = current + 1; // Lost update is possible
        })()
      );
      await Promise.all(updates);
    }

    const lost_updates = expectedUpdates - sharedMempoolCounter;

    span.setAttribute("nd.event", "mempool_counter_race");
    span.setAttribute("mempool.expected_count", expectedUpdates);
    span.setAttribute("mempool.actual_count", sharedMempoolCounter);
    span.setAttribute("mempool.lost_updates", lost_updates);
    span.end();

    return {
      expected_count: expectedUpdates,
      actual_count: sharedMempoolCounter,
      lost_updates: lost_updates,
      race_detected: lost_updates > 0,
    };
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// Routes
// ─────────────────────────────────────────────────────────────────────────────
app.post("/validate", async (req, res) => {
  const {
    request_id = "unknown",
    credit_amount = 100.0,
    source_wallet = "0xDEADBEEF",
    destination_wallet = "0xC0FFEE00",
  } = req.body;

  try {
    const [mempoolResult, counterResult] = await Promise.all([
      runMempoolValidation(request_id, credit_amount, source_wallet, destination_wallet),
      runMempoolCounterRace(request_id),
    ]);

    const ndClasses = [];
    if (runtimeConfig.chaosClassTEnabled) ndClasses.push("T");
    if (runtimeConfig.chaosClassLEnabled) ndClasses.push("L");

    res.json({
      status: "validated",
      request_id,
      mempool_validation: mempoolResult,
      counter_result: counterResult,
      nd_classes: ndClasses,
      chaos_t_enabled: runtimeConfig.chaosClassTEnabled,
      chaos_l_enabled: runtimeConfig.chaosClassLEnabled,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Management endpoints
app.get("/mgmt/config", (req, res) => res.json(runtimeConfig));
app.post("/mgmt/config", (req, res) => {
  Object.assign(runtimeConfig, req.body);
  res.json({ status: "ok", config: runtimeConfig });
});

app.get("/health", (req, res) =>
  res.json({ status: "ok", service: "ureg-worker" })
);

// ─────────────────────────────────────────────────────────────────────────────
// Start
// ─────────────────────────────────────────────────────────────────────────────
app.listen(PORT, () => {
  console.log(`UREG Worker (Mempool Validator) listening on :${PORT}`);
  console.log(`  Class T chaos: ${runtimeConfig.chaosClassTEnabled}`);
  console.log(`  Class L chaos: ${runtimeConfig.chaosClassLEnabled}`);
});
