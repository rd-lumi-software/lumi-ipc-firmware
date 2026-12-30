#!/usr/bin/env bash
set -euo pipefail
bundle=$(realpath "${1:?Set LUMI_T33_AI_BUNDLE to the AI bundle directory}")
target=${2:?Missing target directory}
dir=$(dirname "$0")
(
    cd "$bundle"
    sha256sum -c SHA256SUMS
    readelf -A bin/lumi-ai-detect | grep -F 'FP ABI: Hard float' >/dev/null
)
dest="$target/lumi/ai"
# Remove legacy Uranus shared libraries and embedded models when upgrading.
rm -rf "$dest/lib" "$dest/model" "$dest/model.sha256"
install -Dm755 "$bundle/bin/lumi-ai-detect" "$dest/bin/lumi-ai-detect"
for file in THIRD_PARTY_NOTICES.md licenses.tar.gz; do
    if [ -f "$bundle/$file" ]; then
        install -Dm644 "$bundle/$file" "$dest/$file"
    fi
done
install -Dm755 "$dir/S62lumi-ai" "$target/etc/init.d/S62lumi-ai"
