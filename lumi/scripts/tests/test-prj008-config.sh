#!/bin/sh
# Exercise the PRJ008 profile with host binaries. No device or network access.
set -eu
bin=${1:?path to the streamer target/debug directory}
lumi=$(cd "$(dirname "$0")/../.." && pwd)
umask 077
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
profile="$lumi/board/t33gs-prj008/overlay/lumi/camera-profile.json"
mkdir -p "$root/lumi-voice"
cat >"$root/config.json" <<'JSON'
{"startup":{"http_lan":false,"rtsp_lan":false,"p2p_adaptive":false,"p2p_nack_cache_packets":250,"ai_port":19089,"box_score_percent":48,"gateway_workers":2,"ptz_pan_range":750},"connectors":{"p2p":{"P2P_RTSP_PORT":"19200","P2P_MAX_VIEWERS":"3"}}}
JSON
echo 'export LUVOX_BUFFER_GOAL_MS=240
export LUVOX_PLAYBACK_CAPACITY_MS=400
export LUVOX_DEVICE_SECRET=dummy-not-in-config
export LUVOX_INTERRUPT=true' >"$root/lumi-voice/voice.conf"
for pass in 1 2; do
 "$bin/lumi-config" init "$profile" "$root" "$root"
 if grep -q 'dummy-not-in-config' "$root/config.json" "$root/core.conf" "$root/ai.conf" "$root/lumi-boot-config.json"; then exit 3; fi
 "$bin/lumi-config" validate "$profile" "$root/config.json"
 python3 - "$root/config.json" <<'PYTHON'
import json, sys
from pathlib import Path
cfg = json.loads(Path(sys.argv[1]).read_bytes())
assert cfg["schema_version"] == 2
assert "startup" not in cfg and "connectors" not in cfg
assert cfg["ai"]["port"] == 19089 and cfg["ai"]["box_score_percent"] == 48
assert cfg["rtsp"] == {"lan": False, "port": 19200}
assert cfg["webrtc"]["adaptive"] is False
assert cfg["webrtc"]["max_viewers"] == 3
assert cfg["voice"]["wake_threshold"] == 0.9
assert cfg["voice"]["goal_ms"] == 240
assert cfg["voice"]["interrupt"] is True
assert cfg["ptz"]["pan_range"] == 750
assert "manual_mode" not in cfg["automation"]
assert "shared_fs2_side" not in cfg["ai"]
PYTHON
 set -a
 . "$root/lumi-voice/voice.conf"
 . "$root/core.conf"
 set +a
 [ "$LUVOX_BUFFER_GOAL_MS" = 240 ]
 [ "$LUMI_GATEWAY_RUNTIME_WORKERS" = 2 ]
 [ "$LUMI_AI_BOX_SCORE_PERCENT" = 48 ]
 [ "$LUMI_PTZ_PAN_RANGE" = 750 ]
 [ "$LUMI_RTSP_ADDR" = "127.0.0.1:19200" ]
 [ "$P2P_ADAPTIVE" = 0 ]
 [ "$P2P_NACK_CACHE_PACKETS" = 250 ]
 "$bin/ipc-stream-core" --check-config
 "$bin/ipc-stream-services" --check-config | grep -q 'max_viewers=3'
 [ "$(cat "$root/lumi-watchdog.seconds")" = '10 30' ]
 [ "$pass" != 1 ] || echo 'export LUVOX_BUFFER_GOAL_MS=300' >>"$root/lumi-voice/voice.conf"
done
