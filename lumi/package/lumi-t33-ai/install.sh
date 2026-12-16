#!/usr/bin/env bash
set -euo pipefail
bundle=$(realpath "${1:?Set LUMI_T33_AI_BUNDLE to the compact Person 320 bundle}")
target=${2:?Missing target directory}
dir=$(dirname "$0")
model=yolov5s_person_fqat_nv12_320_t33_uclibc.mgk
hash=2c698035440649984b096129485d9cbc3469d67689d4bfb1e7ec08ab5cf325e8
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
install -Dm644 "$bundle/model/$model" "$dest/model/$model"
echo "$hash  /lumi/ai/model/$model" > "$dest/model.sha256"
install -Dm755 "$dir/S62lumi-ai" "$target/etc/init.d/S62lumi-ai"
