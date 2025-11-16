#!/usr/bin/env bash

# Simple deployment script for remote-mass-storage Pi
# Usage: ./send-file.sh path/to/file.gc

set -euo pipefail

PI_HOST="masso-sync.local"
PI_USER="pi"
PI_PATH="/home/pi/file_sync"

if [ $# -ne 1 ]; then
  echo "Usage: $0 <file-to-deploy>"
  exit 1
fi

FILE="$1"

if [ ! -f "$FILE" ]; then
  echo "Error: file '$FILE' not found."
  exit 1
fi

echo "⌁ Copying '$FILE' to $PI_USER@$PI_HOST:$PI_PATH ..."
scp "$FILE" "$PI_USER@$PI_HOST:$PI_PATH/"

echo "⌁ Triggering USB image refresh..."
ssh "$PI_USER@$PI_HOST" "sudo /usr/local/bin/update_usb_image.sh"

echo "✔ Done. MASSO should see the updated file."xr