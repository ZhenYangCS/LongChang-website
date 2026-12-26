#!/usr/bin/env bash
set -euo pipefail
site_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
for forbidden in downloads/longchang-source.zip downloads/replays/longchang; do
  if [[ -e "$site_root/$forbidden" ]]; then
    printf '%s\n' 'Refusing to publish a framework source download.' >&2
    exit 1
  fi
done
anonymous=false
if [[ "${1:-}" == '--anonymous' ]]; then
  anonymous=true
  shift
fi
pages_output="${1:-"$site_root/.pages-dist"}"
mkdir -p -- "$pages_output"
if [[ -n "$(find "$pages_output" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  printf '%s\n' 'Choose an empty output directory.' >&2
  exit 1
fi
for asset in index.html assets data judges .nojekyll; do
  cp -a -- "$site_root/$asset" "$pages_output/"
done
mkdir -p -- "$pages_output/downloads"
for file in "$site_root"/downloads/*; do
  if [[ "${file##*/}" != paper.pdf && "$file" != *.csv ]]; then
    cp -a -- "$file" "$pages_output/downloads/"
  fi
done
bash "$site_root/scripts/bundle_pages.sh" "$pages_output"
if [[ "$anonymous" == true ]]; then
  awk '
    /<div [^>]*id="author-block"/ {
      print "        <div class=\"hero-authors\" id=\"author-block\">Anonymous Authors</div>"
      skipping=1; blocks++; next
    }
    skipping && /<div class="hero-actions">/ { skipping=0 }
    !skipping { print }
    END { if (blocks != 1 || skipping) exit 1 }
  ' "$pages_output/index.html" > "$pages_output/index.html.tmp"
  mv -- "$pages_output/index.html.tmp" "$pages_output/index.html"
fi
for required in index.html data/scene-index.js assets/vendor/mujoco/mujoco.wasm; do
  test -f "$pages_output/$required"
done
pages_link="$(find "$pages_output" -type l -print -quit)"
if [[ -n "$pages_link" ]]; then
  printf 'The static site contains a symbolic link: %s\n' "$pages_link" >&2
  exit 1
fi
pages_large_file="$(find "$pages_output" -type f -size +104857600c -print -quit)"
if [[ -n "$pages_large_file" ]]; then
  printf 'A static file exceeds the GitHub 100 MiB limit: %s\n' "$pages_large_file" >&2
  exit 1
fi
pages_kib="$(du -sk "$pages_output" | cut -f1)"
if (( pages_kib > 950000 )); then
  printf '%s\n' 'The static site exceeds the GitHub Pages size budget.' >&2
  exit 1
fi
printf 'Static site ready: %s (%s MiB)\n' "$pages_output" "$((pages_kib / 1024))"
