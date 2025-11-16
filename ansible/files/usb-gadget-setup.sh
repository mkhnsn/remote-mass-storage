#!/bin/bash
set -euo pipefail

GADGET_DIR=/sys/kernel/config/usb_gadget/pi
IMG=/usbdrive.img

echo "[usb-gadget] Starting setup..."

# Ensure configfs is mounted
if ! mountpoint -q /sys/kernel/config; then
  echo "[usb-gadget] Mounting configfs..."
  mount -t configfs none /sys/kernel/config
fi

# Load libcomposite and dwc2 just in case
modprobe libcomposite || true
modprobe dwc2 || true

# If gadget already exists, clean it up
if [ -d "$GADGET_DIR" ]; then
  echo "[usb-gadget] Cleaning up existing gadget..."
  cd "$GADGET_DIR"

  # Unbind if bound
  if [ -f UDC ]; then
    echo "" > UDC || true
  fi

  # Remove function links
  if [ -d configs/c.1 ]; then
    if [ -L configs/c.1/mass_storage.usb0 ]; then
      rm -f configs/c.1/mass_storage.usb0 || true
    fi
  fi

  rm -rf functions/mass_storage.usb0 || true

  cd /sys/kernel/config/usb_gadget
  rmdir "$GADGET_DIR" || true
fi

echo "[usb-gadget] Creating gadget..."
mkdir -p "$GADGET_DIR"
cd "$GADGET_DIR"

echo 0x1d6b > idVendor     # Linux Foundation
echo 0x0104 > idProduct    # Multifunction Composite Gadget
echo 0x0200 > bcdUSB

mkdir -p strings/0x409
echo "RMS-0001"             > strings/0x409/serialnumber
echo "remote-mass-storage"  > strings/0x409/manufacturer
echo "File Sync Drive"       > strings/0x409/product

mkdir -p configs/c.1
mkdir -p functions/mass_storage.usb0

# Set backing file first
echo "[usb-gadget] Using image: $IMG"
echo "$IMG" > functions/mass_storage.usb0/lun.0/file

# Try to set read-only (not fatal if it fails)
if ! echo 1 > functions/mass_storage.usb0/ro 2>/dev/null; then
  echo "[usb-gadget] Warning: could not set ro, continuing..."
fi

ln -s functions/mass_storage.usb0 configs/c.1/

# Bind to the first available UDC explicitly
UDC_NAME=$(ls /sys/class/udc | head -n1 || true)

if [ -z "$UDC_NAME" ]; then
  echo "[usb-gadget] ERROR: No UDC found under /sys/class/udc"
  exit 1
fi

echo "[usb-gadget] Binding gadget to UDC: $UDC_NAME"
echo "$UDC_NAME" > UDC

echo "[usb-gadget] Final UDC value: $(cat UDC || echo '<empty>')"
echo "[usb-gadget] Setup complete."