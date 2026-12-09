#!/usr/bin/env bash
# 하드웨어 없이 돌리는 검증 묶음. --firmware면 TX/RX 빌드(TEST-05)도 한다.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}

echo "== selftest (TEST-01, TEST-02)"
$PY pc/csi_receiver.py --selftest

echo "== pc/tests (TEST-03, TEST-04, sim e2e)"
$PY -m unittest discover -s pc/tests

if compgen -G "tracker/tests/test_*.py" >/dev/null; then
    echo "== tracker/tests"
    PYTHONPATH=tracker $PY -m unittest discover -s tracker/tests
fi

if [[ "${1:-}" == "--firmware" ]]; then
    IDF=${IDF_PATH:-$HOME/esp/esp-idf}
    [[ -f "$IDF/export.sh" ]] || { echo "ESP-IDF not found at $IDF" >&2; exit 1; }
    # shellcheck disable=SC1091
    . "$IDF/export.sh" >/dev/null
    cd firmware/csi_node
    mkdir -p build_rx build_tx
    echo "== firmware RX"
    idf.py -B build_rx -D SDKCONFIG=build_rx/sdkconfig build >build_rx/check.log 2>&1 \
        || { tail -40 build_rx/check.log >&2; exit 1; }
    echo "== firmware TX"
    idf.py -B build_tx -D SDKCONFIG=build_tx/sdkconfig \
        -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.tx" build >build_tx/check.log 2>&1 \
        || { tail -40 build_tx/check.log >&2; exit 1; }
    grep -h "main\.c.*warning" build_rx/check.log build_tx/check.log >&2 && { echo "main.c warnings" >&2; exit 1; }
    cd ../..
fi
echo "check ok"
