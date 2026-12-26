#!/usr/bin/env bash
# Patches a stock Tolino Vision 2 (ntx_6sl) boot.img with:
#   1. Root-capable static adbd (extracted from TWRP for ntx_6sl)
#   2. Automatic persistent Wireless ADB on TCP port 5555 on boot
#   3. Hardware 40-50% battery charge limiter (Ricoh RC5T619 PMIC bypass)
#
# Usage:
#   ./patch_boot.sh boot_stock.img twrp.img boot_patched.img
set -euo pipefail

if [ "$#" -lt 3 ]; then
  echo "Usage: $0 <boot_stock.img> <twrp.img> <boot_patched.img>"
  exit 1
fi

BOOT_IN="$(realpath "$1")"
TWRP_IN="$(realpath "$2")"
BOOT_OUT="$(realpath -m "$3")"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORK="$SCRIPT_DIR/work"

rm -rf "$WORK" && mkdir -p "$WORK/boot/ramdisk" "$WORK/twrp/ramdisk"

# 1. Extract static root adbd from TWRP
cd "$WORK/twrp"
abootimg -x "$TWRP_IN" >/dev/null
cd ramdisk
gzip -dc ../initrd.img | cpio -idmu sbin/adbd 2>/dev/null

# 2. Unpack stock boot.img
cd "$WORK/boot"
abootimg -x "$BOOT_IN" >/dev/null
cd ramdisk
gzip -dc ../initrd.img | cpio -idmu 2>/dev/null

# 3. Patch default.prop
sed -i 's/^ro\.secure=.*/ro.secure=0/' default.prop
sed -i 's/^ro\.debuggable=.*/ro.debuggable=1/' default.prop
sed -i 's/^persist\.sys\.usb\.config=.*/persist.sys.usb.config=mass_storage,adb/' default.prop
grep -q '^ro\.adb\.secure=' default.prop || echo 'ro.adb.secure=0' >> default.prop
grep -q '^service\.adb\.tcp\.port=' default.prop || echo 'service.adb.tcp.port=5555' >> default.prop

# 4. Patch init.rc (disable adb auth, start wireless adbd + charge_limit on boot_completed)
sed -i 's/setprop ro\.adb\.secure 1/setprop ro.adb.secure 0/' init.rc
python3 - <<'PY'
from pathlib import Path
rc = Path("init.rc").read_text(encoding="utf-8")
if "service charge_limit" not in rc:
    rc = rc.replace(
        "on property:sys.boot_completed=1\n",
        "on property:sys.boot_completed=1\n"
        "    setprop service.adb.tcp.port 5555\n"
        "    stop adbd\n"
        "    start adbd\n"
        "    start charge_limit\n",
        1,
    )
    rc += (
        "\nservice charge_limit /system/bin/sh /sbin/charge_limit.sh\n"
        "    class late_start\n"
        "    user root\n"
        "    group root\n"
        "    disabled\n"
    )
    Path("init.rc").write_text(rc, encoding="utf-8")
PY

# 5. Install root adbd and charge_limit.sh
cp "$WORK/twrp/ramdisk/sbin/adbd" sbin/adbd
chmod 0750 sbin/adbd
cp "$SCRIPT_DIR/charge_limit.sh" sbin/charge_limit.sh
chmod 0755 sbin/charge_limit.sh

# 6. Repack ramdisk & boot.img
find . | cpio -o -H newc 2>/dev/null | gzip -9 > ../initrd_patched.img
cd "$WORK/boot"
grep -v "^bootsize" bootimg.cfg > bootimg_clean.cfg
abootimg --create "$BOOT_OUT" -f bootimg_clean.cfg -k zImage -r initrd_patched.img

echo "Successfully built $BOOT_OUT"
abootimg -i "$BOOT_OUT"
