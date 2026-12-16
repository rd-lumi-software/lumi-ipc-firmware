#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WDT="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-watchdog"
RST="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-factory-reset"
TTY="$ROOT/lumi/board/t33gs-prj008/overlay/lumi/bin/lumi-console-getty"
S50="$ROOT/lumi/board/t33gs-prj008/overlay/etc/init.d/S50dropbear"

/bin/sh -n "$WDT"
/bin/sh -n "$RST"
/bin/sh -n "$TTY"
/bin/sh -n "$S50"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Exercise only the settings reader. Never open the host watchdog.
sed -e 's|^settings=.*|settings=$1|' -e '/^if .*INHIBIT/,$d' "$WDT" > "$TMP/read-watchdog"
echo 'echo "$INTERVAL $TIMEOUT"' >> "$TMP/read-watchdog"
[[ $(sh "$TMP/read-watchdog" "$TMP/seconds") == '10 30' ]]
echo '5 20' > "$TMP/seconds"
[[ $(sh "$TMP/read-watchdog" "$TMP/seconds") == '5 20' ]]
for bad in '10 20' '0 30' '1 99' 'x 30' '2 20 extra'; do
  echo "$bad" > "$TMP/seconds"
  [[ $(sh "$TMP/read-watchdog" "$TMP/seconds") == '10 30' ]]
done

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

# Test production UART console lock (1.12).
touch "$TMP/prod-hardened"
set +e
LUMI_PROD_MARKER="$TMP/prod-hardened" LUMI_UART_UNLOCK="$TMP/no-unlock" \
  LUMI_CONSOLE_TEST_EXIT=1 "$TTY"
rc=$?
set -e
test "$rc" -eq 42

echo "PASS: lumi-watchdog, lumi-factory-reset, lumi-console-getty, and S50dropbear checks"
