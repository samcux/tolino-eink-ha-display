#!/system/bin/sh
# Hardware battery charge limiter for Tolino Vision 2 (Ricoh RC5T619 PMIC)
# Storage-optimal 40-50% window:
#   >= 50% -> 0x20 (disables battery charging; PMIC runs via USB power-path bypass @ ~0.7W!)
#   <= 40% -> 0x23 (re-enables charging until 50%)
CHGCTL="/sys/bus/i2c/devices/2-0032/chgctl1"
CAP="/sys/class/power_supply/mc13892_bat/capacity"

while true; do
    if [ -r "$CAP" ] && [ -w "$CHGCTL" ]; then
        PCT=$(cat "$CAP" 2>/dev/null)
        if [ -n "$PCT" ]; then
            if [ "$PCT" -ge 50 ]; then
                echo 0x20 > "$CHGCTL"
            elif [ "$PCT" -le 40 ]; then
                echo 0x23 > "$CHGCTL"
            fi
        fi
    fi
    sleep 60
done
