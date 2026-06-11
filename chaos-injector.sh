#!/usr/bin/env bash
# ============================================================================
# UREG Chaos Injector
# ============================================================================
# Interactive CLI for toggling UREG non-determinism taxonomy classes on/off
# via the service management endpoints.
#
# Usage:
#   bash chaos-injector.sh --enable class-x
#   bash chaos-injector.sh --disable class-i
#   bash chaos-injector.sh --status
#   bash chaos-injector.sh --reset
#   bash chaos-injector.sh --enable all
#   bash chaos-injector.sh --disable all
# ============================================================================

set -e

GATEWAY_URL="${GATEWAY_URL:-http://localhost:8000}"
WORKER_URL="${WORKER_URL:-http://localhost:3000}"
ML_URL="${ML_URL:-http://localhost:8001}"
GOVERNANCE_URL="${GOVERNANCE_URL:-http://localhost:8002}"

# ─── Colors ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GRN='\033[0;32m'
YLW='\033[1;33m'
CYN='\033[0;36m'
BLD='\033[1m'
RST='\033[0m'

UREG_LOGO="
${CYN}  ██╗   ██╗██████╗ ███████╗ ██████╗
  ██║   ██║██╔══██╗██╔════╝██╔════╝
  ██║   ██║██████╔╝█████╗  ██║  ███╗
  ██║   ██║██╔══██╗██╔══╝  ██║   ██║
  ╚██████╔╝██║  ██║███████╗╚██████╔╝
   ╚═════╝ ╚═╝  ╚═╝╚══════╝ ╚═════╝${RST}
  ${BLD}Chaos Injector — Carbon Credit Non-Determinism Control${RST}
"

# ─── Helpers ─────────────────────────────────────────────────────────────────
info()    { echo -e "${CYN}[INFO]${RST}  $*"; }
success() { echo -e "${GRN}[OK]${RST}    $*"; }
warn()    { echo -e "${YLW}[WARN]${RST}  $*"; }
error()   { echo -e "${RED}[ERROR]${RST} $*"; }

check_deps() {
    if ! command -v curl &> /dev/null; then
        error "curl is required. Please install curl."
        exit 1
    fi
}

http_post() {
    local url="$1"
    local payload="$2"
    local result
    result=$(curl -s -w "\n%{http_code}" -X POST "$url" \
        -H "Content-Type: application/json" \
        -d "$payload" \
        --connect-timeout 5 \
        --max-time 10 2>&1) || true
    local http_code
    http_code=$(echo "$result" | tail -n1)
    local body
    body=$(echo "$result" | head -n -1)
    echo "$http_code|$body"
}

http_get() {
    local url="$1"
    curl -s --connect-timeout 5 --max-time 10 "$url" 2>/dev/null || echo "{}"
}

post_and_report() {
    local service="$1"
    local url="$2"
    local payload="$3"
    local result
    result=$(http_post "$url" "$payload")
    local code
    code=$(echo "$result" | cut -d'|' -f1)
    if [[ "$code" =~ ^2 ]]; then
        success "$service config updated (HTTP $code)"
    else
        warn "$service update returned HTTP $code"
    fi
}

# ─── Class X (External — Oracle Latency & Timeouts) ──────────────────────────
enable_class_x() {
    info "Enabling Class X (External Non-Determinism — Oracle latency/timeouts)..."
    post_and_report "Gateway" "$GATEWAY_URL/mgmt/config" \
        '{"chaos_class_x_enabled": true, "oracle_timeout_seconds": 12.0}'
    success "Class X ENABLED ✓ (70% normal / 15% spike / 10% high / 5% timeout)"
}

disable_class_x() {
    info "Disabling Class X (External Non-Determinism)..."
    post_and_report "Gateway" "$GATEWAY_URL/mgmt/config" \
        '{"chaos_class_x_enabled": false, "oracle_timeout_seconds": 12.0}'
    success "Class X DISABLED ✓ (Oracle always returns normal)"
}

# ─── Class T (Temporal — Worker Execution Order) ─────────────────────────────
enable_class_t() {
    info "Enabling Class T (Temporal Non-Determinism — async worker race)..."
    post_and_report "Worker" "$WORKER_URL/mgmt/config" \
        '{"chaosClassTEnabled": true, "maxWorkerDelayMs": 500}'
    success "Class T ENABLED ✓ (async worker execution order is random)"
}

disable_class_t() {
    info "Disabling Class T (Temporal Non-Determinism)..."
    post_and_report "Worker" "$WORKER_URL/mgmt/config" \
        '{"chaosClassTEnabled": false}'
    success "Class T DISABLED ✓ (workers run in deterministic order A->B->C)"
}

# ─── Class L (Logical — Mempool Counter Data Race) ───────────────────────────
enable_class_l() {
    info "Enabling Class L (Logical Non-Determinism — mempool counter data race)..."
    post_and_report "Worker" "$WORKER_URL/mgmt/config" \
        '{"chaosClassLEnabled": true, "concurrentUpdates": 20}'
    success "Class L ENABLED ✓ (concurrent counter updates without locks → lost updates)"
}

disable_class_l() {
    info "Disabling Class L (Logical Non-Determinism)..."
    post_and_report "Worker" "$WORKER_URL/mgmt/config" \
        '{"chaosClassLEnabled": false}'
    success "Class L DISABLED ✓ (counter updates are deterministic)"
}

# ─── Class I (Intelligent — ML Monte Carlo Dropout) ──────────────────────────
enable_class_i() {
    info "Enabling Class I (Intelligent Non-Determinism — Monte Carlo Dropout)..."
    post_and_report "ML Service" "$ML_URL/mgmt/config" \
        '{"chaos_class_i_enabled": true, "force_deterministic": false, "dropout_rate": 0.5}'
    success "Class I ENABLED ✓ (ML runs in model.train() — stochastic fraud scores)"
}

disable_class_i() {
    info "Disabling Class I (Intelligent Non-Determinism)..."
    post_and_report "ML Service" "$ML_URL/mgmt/config" \
        '{"force_deterministic": true, "dropout_rate": 0.0}'
    success "Class I DISABLED ✓ (ML runs in model.eval() — deterministic outputs)"
}

# ─── Class E (Environmental — Stress CPU burst) ───────────────────────────────
enable_class_e() {
    info "Enabling Class E (Environmental Non-Determinism — CPU stress bursts)..."
    warn "Class E is controlled by the stress-injector Docker service."
    info "To enable, set CHAOS_CLASS_E=on in your environment and restart:"
    echo -e "      ${CYN}CHAOS_CLASS_E=on docker compose up -d stress-injector${RST}"
}

disable_class_e() {
    info "Disabling Class E (Environmental Non-Determinism)..."
    warn "To disable, stop the stress-injector container:"
    echo -e "      ${CYN}docker compose stop stress-injector${RST}"
    if docker compose stop stress-injector 2>/dev/null; then
        success "Class E DISABLED ✓ (stress-injector stopped)"
    else
        warn "Could not stop stress-injector automatically. Run manually."
    fi
}

# ─── Status ──────────────────────────────────────────────────────────────────
show_status() {
    echo -e "\n${BLD}Current UREG Chaos Injection Status${RST}"
    echo "────────────────────────────────────────"

    # Gateway
    local gw_cfg
    gw_cfg=$(http_get "$GATEWAY_URL/mgmt/config")
    echo -e "${CYN}Class X${RST} (External):"
    echo "  Gateway config: $gw_cfg"

    # Worker
    local wk_cfg
    wk_cfg=$(http_get "$WORKER_URL/mgmt/config")
    echo -e "${CYN}Class T${RST} (Temporal) / ${CYN}Class L${RST} (Logical):"
    echo "  Worker config: $wk_cfg"

    # ML
    local ml_cfg
    ml_cfg=$(http_get "$ML_URL/mgmt/config")
    echo -e "${CYN}Class I${RST} (Intelligent):"
    echo "  ML config: $ml_cfg"

    # Governance
    local gov_summary
    gov_summary=$(http_get "$GOVERNANCE_URL/metrics/summary")
    echo -e "${CYN}Governance${RST}:"
    echo "  $gov_summary"

    local active_rem
    active_rem=$(http_get "$GOVERNANCE_URL/governance/active_remediations")
    echo -e "${CYN}Active Remediations${RST}: $active_rem"

    echo "────────────────────────────────────────"
}

# ─── Reset to defaults ────────────────────────────────────────────────────────
reset_all() {
    info "Resetting all services to default (fully chaotic) state..."
    enable_class_x
    enable_class_t
    enable_class_l
    enable_class_i
    success "All UREG chaos classes restored to defaults ✓"
}

# ─── Main ─────────────────────────────────────────────────────────────────────
main() {
    check_deps
    echo -e "$UREG_LOGO"

    if [[ $# -lt 1 ]]; then
        echo -e "Usage: $0 ${YLW}--enable${RST}|${YLW}--disable${RST}|${YLW}--status${RST}|${YLW}--reset${RST} ${CYN}[class-x|class-t|class-l|class-i|class-e|all]${RST}"
        echo ""
        echo "Examples:"
        echo "  $0 --enable class-x     # Enable Oracle latency injection"
        echo "  $0 --disable class-i    # Force ML into deterministic mode"
        echo "  $0 --enable all         # Enable all UREG chaos classes"
        echo "  $0 --status             # Show current injection state"
        echo "  $0 --reset              # Reset everything to default chaotic state"
        exit 0
    fi

    local action="$1"
    local target="${2:-}"

    case "$action" in
        --status)
            show_status
            ;;
        --reset)
            reset_all
            ;;
        --enable)
            case "$target" in
                class-x) enable_class_x ;;
                class-t) enable_class_t ;;
                class-l) enable_class_l ;;
                class-i) enable_class_i ;;
                class-e) enable_class_e ;;
                all)
                    enable_class_x
                    enable_class_t
                    enable_class_l
                    enable_class_i
                    enable_class_e
                    ;;
                *) error "Unknown class: $target. Use class-x, class-t, class-l, class-i, class-e, or all."; exit 1 ;;
            esac
            ;;
        --disable)
            case "$target" in
                class-x) disable_class_x ;;
                class-t) disable_class_t ;;
                class-l) disable_class_l ;;
                class-i) disable_class_i ;;
                class-e) disable_class_e ;;
                all)
                    disable_class_x
                    disable_class_t
                    disable_class_l
                    disable_class_i
                    disable_class_e
                    ;;
                *) error "Unknown class: $target. Use class-x, class-t, class-l, class-i, class-e, or all."; exit 1 ;;
            esac
            ;;
        *)
            error "Unknown action: $action. Use --enable, --disable, --status, or --reset."
            exit 1
            ;;
    esac
}

main "$@"
