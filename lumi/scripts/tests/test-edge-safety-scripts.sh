#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WDT="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-watchdog"
RST="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-factory-reset"
BTN="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-reset-button"
S50="$ROOT/lumi/board/t33gs-prj008/overlay/etc/init.d/S50dropbear"

/bin/sh -n "$WDT"
/bin/sh -n "$RST"
/bin/sh -n "$BTN"
/bin/sh -n "$S50"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Test factory reset dry-run and OTA lock refusal.
mkdir -p "$TMP/overlay/lumi-gateway" "$TMP/overlay/dropbear" "$TMP/overlay/lumi-voice"
touch "$TMP/overlay/config.json" "$TMP/overlay/relay-key.json" "$TMP/overlay/network.env"
touch "$TMP/overlay/dropbear/authorized_keys" "$TMP/overlay/lumi-voice/ENABLED"

touch "$TMP/ota.lock"
if LUMI_RESET_OVERLAY="$TMP/overlay" LUMI_RESET_OTA_LOCK="$TMP/ota.lock" "$RST" --dry-run 2>/dev/null; then
  echo "FAIL: factory reset must refuse during OTA lock" >&2
  exit 1
fi
rm -f "$TMP/ota.lock"

out="$(LUMI_RESET_OVERLAY="$TMP/overlay" LUMI_RESET_OTA_LOCK="$TMP/ota.lock" "$RST" --dry-run)"
grep -q "dry-run: rm -rf $TMP/overlay/config.json" <<< "$out"
grep -q "dry-run: rm -rf $TMP/overlay/relay-key.json" <<< "$out"
grep -q "dry-run: rm -rf $TMP/overlay/network.env" <<< "$out"
# Dry-run must not delete files, and voice assets must never be targeted.
test -f "$TMP/overlay/config.json"
if grep -q "lumi-voice" <<< "$out"; then
  echo "FAIL: factory reset must not purge provisioned voice runtime" >&2
  exit 1
fi

# Test physical reset button watcher (gpio58 active-low): stuck-at-boot, OTA refusal, and continuous hold.
mkdir -p "$TMP/gpio/gpio58"
printf 'in\n' > "$TMP/gpio/gpio58/direction"
cat > "$TMP/mock-reset" <<'EOF'
#!/bin/sh
echo "TRIGGERED" >> "$MOCK_OUT"
EOF
chmod 0755 "$TMP/mock-reset"

# 1. Stuck button at boot (starts at 0) must NOT trigger factory reset.
printf '0\n' > "$TMP/gpio/gpio58/value"
MOCK_OUT="$TMP/triggered.log" LUMI_GPIO_ROOT="$TMP/gpio" LUMI_RESET_GPIO=58 \
  LUMI_RESET_HOLD_TICKS=3 LUMI_RESET_POLL_US=1000 LUMI_RESET_MAX_ITER=5 \
  LUMI_RESET_OTA_LOCK="$TMP/ota.lock" LUMI_RESET_CMD="$TMP/mock-reset" "$BTN"
if [ -s "$TMP/triggered.log" ]; then
  echo "FAIL: stuck reset button at boot must not fire" >&2
  exit 1
fi

# 2. OTA lock must block trigger even when held.
printf '1\n' > "$TMP/gpio/gpio58/value"
touch "$TMP/ota.lock"
(sleep 0.01; printf '0\n' > "$TMP/gpio/gpio58/value") &
MOCK_OUT="$TMP/triggered.log" LUMI_GPIO_ROOT="$TMP/gpio" LUMI_RESET_GPIO=58 \
  LUMI_RESET_HOLD_TICKS=2 LUMI_RESET_POLL_US=5000 LUMI_RESET_MAX_ITER=8 \
  LUMI_RESET_OTA_LOCK="$TMP/ota.lock" LUMI_RESET_CMD="$TMP/mock-reset" "$BTN"
wait
rm -f "$TMP/ota.lock"
if [ -s "$TMP/triggered.log" ]; then
  echo "FAIL: reset button must not fire during OTA lock" >&2
  exit 1
fi

# 3. Idle=1 -> continuous hold=0 for >= HOLD_TICKS must trigger reset command.
printf '1\n' > "$TMP/gpio/gpio58/value"
(sleep 0.01; printf '0\n' > "$TMP/gpio/gpio58/value") &
MOCK_OUT="$TMP/triggered.log" LUMI_GPIO_ROOT="$TMP/gpio" LUMI_RESET_GPIO=58 \
  LUMI_RESET_HOLD_TICKS=2 LUMI_RESET_POLL_US=5000 LUMI_RESET_MAX_ITER=20 \
  LUMI_RESET_OTA_LOCK="$TMP/ota.lock" LUMI_RESET_CMD="$TMP/mock-reset" "$BTN"
wait
grep -qx "TRIGGERED" "$TMP/triggered.log"

echo "PASS: lumi-watchdog, lumi-factory-reset, lumi-reset-button, and S50dropbear checks"
