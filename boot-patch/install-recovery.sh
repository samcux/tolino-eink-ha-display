#!/system/bin/sh
# Persistent ADB watchdog for Tolino Vision 2 (install to /system/etc/install-recovery.sh)
# Prevents Android 4.4 single-client adbd from hanging on stale/half-open TCP connections.
(
  STALE=0
  LAST_PEER=""
  while true; do
    sleep 60
    # 1. Restart if adbd process died
    if ! ps | grep -q '/sbin/adbd'; then
      start adbd
      STALE=0
      LAST_PEER=""
      continue
    fi
    # 2. Restart immediately if port 5555 (0x15B3) has a CLOSE_WAIT (08) socket
    if grep -q ':15B3 .* 08 ' /proc/net/tcp 2>/dev/null; then
      stop adbd
      sleep 1
      start adbd
      STALE=0
      LAST_PEER=""
      continue
    fi
    # 3. Reset stale ESTABLISHED (01) sockets on port 5555 (>15 min same peer)
    PEER=$(grep ':15B3 .* 01 ' /proc/net/tcp 2>/dev/null | head -n 1 | awk '{print $3}')
    if [ -n "$PEER" ]; then
      if [ "$PEER" = "$LAST_PEER" ]; then
        STALE=$((STALE + 1))
      else
        LAST_PEER="$PEER"
        STALE=1
      fi
      if [ "$STALE" -ge 15 ]; then
        stop adbd
        sleep 1
        start adbd
        STALE=0
        LAST_PEER=""
      fi
    else
      STALE=0
      LAST_PEER=""
    fi
  done
) </dev/null >/dev/null 2>&1 &
