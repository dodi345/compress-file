#!/usr/bin/env bash
# Ubah semua gambar di satu folder ke WebP lewat REST API tools (POST /api/v1/webp).
#
#   TOOLS_API_KEY=... scripts/webp-folder.sh <folder> [folder-hasil]
#
# Hasil default ke <folder>/webp. Hanya file di folder itu (tidak masuk subfolder); hasil yang sudah ada dilewati.
# Env opsional: TOOLS_URL (default https://tools.stackfolio.web.id), QUALITY (80), MAX_SIZE (sisi terpanjang, px).
set -euo pipefail

src=${1:?pakai: webp-folder.sh <folder> [folder-hasil]}
out=${2:-$src/webp}
: "${TOOLS_API_KEY:?isi TOOLS_API_KEY dulu}"
url=${TOOLS_URL:-https://tools.stackfolio.web.id}/api/v1/webp
[[ -d $src ]] || { echo "folder tidak ada: $src" >&2; exit 2; }
mkdir -p "$out"

ok=0 fail=0 skip=0
shopt -s nullglob nocaseglob
for f in "$src"/*.{jpg,jpeg,png,gif,bmp,tif,tiff,webp}; do
  base=$(basename "$f")
  name=${base%.*}.webp
  if [[ -e $out/$name ]]; then
    echo "lewati  $base ($name sudah ada)"; skip=$((skip + 1)); continue
  fi
  q=${f//\\/\\\\}; q=${q//\"/\\\"}   # nama file dengan koma/titik koma/kutip tetap aman di -F
  # Key lewat stdin (-H @-), jadi tidak terlihat di daftar proses.
  code=$(printf 'X-API-Key: %s\n' "$TOOLS_API_KEY" | curl -sS -H @- -o "$out/$name.part" -w '%{http_code}' \
    -F "file=@\"$q\"" -F "quality=${QUALITY:-80}" ${MAX_SIZE:+-F "max_size=$MAX_SIZE"} "$url") || code=000
  if [[ $code == 200 ]]; then
    mv "$out/$name.part" "$out/$name"; echo "ok      $base -> $name"; ok=$((ok + 1))
  else
    echo "GAGAL   $base (HTTP $code) $(cat "$out/$name.part" 2>/dev/null)"; rm -f "$out/$name.part"; fail=$((fail + 1))
  fi
done

echo "selesai: $ok berhasil, $fail gagal, $skip dilewati -> $out"
(( fail == 0 ))
