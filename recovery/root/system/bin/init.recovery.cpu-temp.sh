#!/system/bin/sh

# The CPU thermal zone number can differ between Android and recovery.
thermal_root=${1:-/sys/class/thermal}
temp_link=${2:-/dev/twrp-cpu-temp}

for zone in "$thermal_root"/thermal_zone*; do
    [ -r "$zone/type" ] || continue
    read -r sensor < "$zone/type"
    [ "$sensor" = mtktscpu ] || continue
    [ -r "$zone/temp" ] || continue
    ln -sf "$zone/temp" "$temp_link"
    exit $?
done

echo "dew CPU temperature sensor mtktscpu is unavailable" >&2
exit 1
