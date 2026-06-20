# UREG Benchmark Directory

This directory contains all materials needed to reproduce controlled
non-determinism experiments against the UREG platform.

> **Baseline artifact**: `v0.1-poc-frozen` (commit `e044a1b`)  
> **Platform repository**: https://github.com/bnssaanirudh/UREG

---

## Directory Structure

```
benchmark/
├── conditions/             # One YAML file per experimental condition
│   ├── baseline.yaml
│   ├── temporal.yaml
│   ├── environmental.yaml
│   ├── logical.yaml
│   ├── external.yaml
│   ├── intelligent.yaml
│   ├── temporal_environmental.yaml
│   ├── temporal_external.yaml
│   └── intelligent_external.yaml
│
├── workloads/              # Load profiles used across all runs
│   └── fixed_load_v1.yaml
│
├── manifests/              # Docker Compose overrides / K8s manifests per run
│
├── run_metadata/           # Per-run manifest files (one per benchmark run)
│   └── run_manifest_template.yaml
│
├── scripts/                # Automation scripts (run orchestration, export, etc.)
│
├── raw_traces/             # Trace metadata & checksums only — large archives go to Zenodo
│
└── processed_traces/       # Aggregated, analysis-ready data derived from raw traces
```

---

## How to Run an Experiment

1. **Ensure the platform is frozen** at the correct tag:
   ```bash
   git checkout v0.1-poc-frozen
   ```

2. **Copy the run manifest template** and fill in all fields:
   ```bash
   cp benchmark/run_metadata/run_manifest_template.yaml \
      benchmark/run_metadata/B-<NNNN>-<condition>.yaml
   ```

3. **Apply the condition** using the chaos injector or mgmt APIs (see condition YAML).

4. **Run the load generator** according to `workloads/fixed_load_v1.yaml`.

5. **Export traces and logs**; record the export path / Zenodo DOI in the manifest.

6. **Mark the manifest** `status: complete` and commit it.

---

## Data Storage Policy

| Artifact | Location |
|---|---|
| Condition YAMLs | Git (`benchmark/conditions/`) |
| Workload profiles | Git (`benchmark/workloads/`) |
| Run manifests | Git (`benchmark/run_metadata/`) |
| Raw trace archives | **Zenodo / object store** — NOT Git |
| Checksums of raw traces | Git (`benchmark/raw_traces/*.sha256`) |
| Processed/aggregated data | Git or Zenodo depending on size |

Large raw trace archives must never be committed to Git.
The `benchmark/raw_traces/.gitignore` enforces this for common formats.

---

## Conditions Summary

| Condition ID | Classes Active | Primary Signal |
|---|---|---|
| `baseline` | none | control arm — D(f) ≈ 0 |
| `temporal` | T | path_variations |
| `environmental` | E | timing CV |
| `logical` | L | output_variations |
| `external` | X | path + timing divergence |
| `intelligent` | I | output_variations (ML) |
| `temporal_environmental` | T + E | interaction |
| `temporal_external` | T + X | interaction |
| `intelligent_external` | I + X | interaction |
