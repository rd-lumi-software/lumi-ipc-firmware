#!/usr/bin/env bash
set -euo pipefail
bundle=$(realpath "${1:?Set LUMI_T33_AI_BUNDLE to the AI bundle directory}")
target=${2:?Missing target directory}
dir=$(dirname "$0")
read -r model hash < <(python3 - "$bundle/MODEL_MANIFEST.json" <<'PY'
import json
from pathlib import Path
import sys

manifest = json.loads(Path(sys.argv[1]).read_text())
entry = manifest.get("active_model")
if entry is None:
    live_id = manifest["live_model_id"]
    entry, = (m for m in manifest["supported_models"] if m["id"] == live_id)
print(Path(entry["mgk"]["path"]).name, entry["mgk"]["sha256"])
PY
)
(
    cd "$bundle"
    sha256sum -c SHA256SUMS
    echo "$hash  model/$model" | sha256sum -c -
    readelf -A bin/lumi-ai-detect | grep -F 'FP ABI: Hard float' >/dev/null
)
dest="$target/lumi/ai"
install -Dm755 "$bundle/bin/lumi-ai-detect" "$dest/bin/lumi-ai-detect"
for lib in libaie liburanus_core liburanus_extend liburanus_tensor; do
    install -Dm755 "$bundle/lib/$lib.so" "$dest/lib/$lib.so"
done
for file in MODEL_MANIFEST.json THIRD_PARTY_NOTICES.md licenses.tar.gz; do
    install -Dm644 "$bundle/$file" "$dest/$file"
done
mkdir -p "$dest/model"
if [ "${LUMI_T33_AI_EMBED_MODEL:-0}" = 1 ]; then
    install -Dm644 "$bundle/model/$model" "$dest/model/$model"
fi
echo "$hash  /lumi/ai/model/$model" > "$dest/model.sha256"
if [ -n "${LUMI_T33_AI_OVERLAY_OUT:-}" ]; then
    install -Dm644 "$bundle/model/$model" "$LUMI_T33_AI_OVERLAY_OUT/lumi/ai/model/$model"
    echo "$hash  /lumi/ai/model/$model" > "$LUMI_T33_AI_OVERLAY_OUT/lumi/ai/model.sha256"
fi
install -Dm755 "$dir/S62lumi-ai" "$target/etc/init.d/S62lumi-ai"
