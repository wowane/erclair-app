#!/usr/bin/env bash
# Simulates a camera pushing photos over FTP into its chroot.
# JPEGs are real event photos (scripts/samples, CC0: see CREDITS.md) with random trailing bytes so each upload is unique.
# RAW files are small TIFF-based fakes (scripts/fake_raw.py) embedding a sample as preview,
# with Sony / Nikon / Canon / Leica metadata: the worker shows them like real RAW files.
# One Fujifilm RAF in the rotation only has valid magic bytes: it shows as "no preview".
#
# Usage: scripts/fake-camera.sh <ftp_user> <ftp_password> [count] [host] [port]
# (host and port: else CAMERA_FTP_HOST and CAMERA_FTP_PORT, else 127.0.0.1:2121)
set -euo pipefail

user=${1:?ftp user}; pass=${2:?ftp password}; count=${3:-6}
host=${4:-${CAMERA_FTP_HOST:-127.0.0.1}}; port=${5:-${CAMERA_FTP_PORT:-2121}}
# SAMPLES_DIR picks another folder of JPEGs (the screenshots use one per album: scripts/samples/<theme>).
samples_dir=${SAMPLES_DIR:-$(dirname "$0")/samples}
# Shuffled once, then walked in order: a run shows as many different photos as there are samples.
IFS=$'\n' read -r -d '' -a samples < <(ls "$samples_dir"/*.jpg | sort -R && printf '\0') || true
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT
folder="DCIM/100MSDCF"  # DCF layout, as found on camera cards

for i in $(seq 1 "$count"); do
  n=$(printf "%05d" $((RANDOM % 90000 + i)))
  case $((i % 4)) in
    0) # RAW, rotating through a few brands' formats
       sample="${samples[i % ${#samples[@]}]}"
       case $((i / 4 % 5)) in
         0) f="DSC$n.ARW";  python3 "$(dirname "$0")/fake_raw.py" "$sample" "$dir/$f" sony ;;
         1) f="DSC_$n.NEF"; python3 "$(dirname "$0")/fake_raw.py" "$sample" "$dir/$f" nikon ;;
         2) f="IMG_$n.CR2"; python3 "$(dirname "$0")/fake_raw.py" "$sample" "$dir/$f" canon ;;
         3) f="L$n.DNG";    python3 "$(dirname "$0")/fake_raw.py" "$sample" "$dir/$f" dng ;;
         4) f="DSCF$n.RAF"; printf 'FUJIFILMCCD-RAW ' >"$dir/$f"; head -c 300000 /dev/urandom >>"$dir/$f" ;;
       esac ;;
    *) f="DSC$n.JPG"; cp "${samples[i % ${#samples[@]}]}" "$dir/$f"; head -c 64 /dev/urandom >>"$dir/$f" ;;
  esac
  curl -sS --ftp-create-dirs -T "$dir/$f" "ftp://$user:$pass@$host:$port/$folder/$f"
  echo "📷 $folder/$f"
  sleep 1
done
