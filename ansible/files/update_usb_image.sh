#!/bin/bash
set -euo pipefail

IMG=/usbdrive.img
MNT=/mnt/file_sync_image
SRC=/home/pi/file_sync
GADGET=/sys/kernel/config/usb_gadget/pi
UDC_FILE="$GADGET/UDC"

echo "[update-usb] Starting update..."

sudo mkdir -p "$MNT"

# Read current UDC binding (if any)
CURRENT_UDC=""
if [ -f "$UDC_FILE" ]; then
  CURRENT_UDC=$(cat "$UDC_FILE" || true)
fi

echo "[update-usb] Current UDC: '${CURRENT_UDC}'"

# 1) Detach from host so we aren't double-mounting the filesystem
if [ -n "$CURRENT_UDC" ]; then
  echo "[update-usb] Unbinding gadget from UDC..."
  echo "" | sudo tee "$UDC_FILE" >/dev/null || true
fi

# 2) Mount the image locally
echo "[update-usb] Mounting image..."
sudo mount -o loop "$IMG" "$MNT"

# 3) Sync files into the image (no POSIX perms, it's FAT32)
echo "[update-usb] Syncing files from $SRC to $MNT ..."
sudo rsync -rt --delete --no-owner --no-group --no-perms "$SRC"/ "$MNT"/

sync

# 4) Unmount image
echo "[update-usb] Unmounting image..."
sudo umount "$MNT"

# 5) Re-bind gadget so the host sees a fresh "USB replug"
if [ -n "$CURRENT_UDC" ]; then
  echo "[update-usb] Rebinding gadget to UDC: ${CURRENT_UDC}"
  echo "$CURRENT_UDC" | sudo tee "$UDC_FILE" >/dev/null
fi

echo "[update-usb] Done."