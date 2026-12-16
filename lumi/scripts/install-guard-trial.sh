#!/bin/bash
# Opt-in only, after installing the embedded PRJ008 Core and AI into a staging root.
set -euo pipefail
root=$(realpath -e "${1:?staged rootfs}")
streamer=$(realpath -e "${2:?streamer source}")
guard=${3:?stripped T33GS guard}
fw=$(realpath "$(dirname "$0")/..")
bin=$root/lumi/bin
init=$root/etc/init.d
[[ "$root" != / && ! -L "$bin" && ! -L "$init" ]]
test -f "$bin/embedded-workers-v1"
test -x "$bin/ipc-stream-core"
test -x "$root/lumi/ai/bin/lumi-ai-detect"
test -x "$bin/relay-agent.t33gs"
if [[ "$guard" == multicall ]]; then
    guard=$bin/ipc-stream-core
    grep -aFq 'guard-manager-v1' "$guard"
fi
test -x "$guard"
grep -aFq -- '--manage' "$guard"
for key in board_defaults schema_version LUMI_AI_PORT LUMI_AI_BOX_SCORE_PERCENT LUMI_MOTOR_MAX_RATE LUMI_GUARD_SOCKET LUMI_GUARD_MAX_REBOOTS LUMI_GUARD_HEALTHY_RESET_S LUMI_GUARD_STOP_MS LUMI_GUARD_STARTUP_MS; do
    grep -aFq "$key" "$bin/ipc-stream-core" || { echo "Core lacks $key" >&2; exit 1; }
done
grep -aFq 'LUMI_AI_BOX_SCORE_PERCENT' "$root/lumi/ai/bin/lumi-ai-detect"
grep -aFq 'LUMI_GUARD_SOCKET' "$root/lumi/ai/bin/lumi-ai-detect"
info=$(LC_ALL=C readelf -hlA "$guard")
grep -q 'FP ABI: Hard float' <<<"$info"
grep -q 'little endian' <<<"$info"
grep -q 'Requesting program interpreter: /opt/ingenic-t33/lib/ld-uClibc-0.9.33.2.so' <<<"$info"
if [[ "$guard" == "$bin/ipc-stream-core" ]]; then
    ln -sfn ipc-stream-core "$bin/lumi-guard"
else
    rm -f "$bin/lumi-guard"
    install -m755 "$guard" "$bin/lumi-guard"
fi
install -m755 "$streamer/deploy/t33gs/lumi-t33gs-relay-agent" "$bin/"
install -m755 "$streamer/scripts/runtime/lumi-gateway-permissions" "$bin/"
install -m644 "$fw/board/t33gs-prj008/overlay/lumi/camera-profile.json" "$root/lumi/"
install -m755 "$fw/board/t33gs-prj008/overlay/lumi/bin/lumi-watchdog" "$bin/"
install -m755 "$fw/board/t33gs-prj008/overlay/etc/init.d/"S6[01]lumi-streamer* "$init/"
install -m755 "$fw/package/lumi-t33-ai/S62lumi-ai" "$init/"
for script in "$bin/lumi-watchdog" "$init"/S6[01]lumi-streamer* "$init/S62lumi-ai" "$bin/lumi-t33gs-relay-agent"; do
    sh -n "$script"
done
grep -q 'guard-run)' "$bin/lumi-t33gs-relay-agent"
printf '%s\n' phase3 > "$bin/guard-manager-v1"
rm -f "$bin/ipc-stream-supervisor"
