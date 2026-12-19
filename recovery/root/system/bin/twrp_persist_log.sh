#!/system/bin/sh
# Early boot logger for TWRP on Xiaomi dew (MT6768).
#
# Purpose: when TWRP fails before the UI appears, persist the earliest
# userspace logs on the unencrypted persist partition. The logs survive a
# reboot and can be read from rooted stock Android at
# /mnt/vendor/persist/twrp_logs without decrypting /data.
#
# The partition is mounted at a private mount point (/mnt/twrp_persist) so
# init.microtrust.rc's restorecon runs on /persist are not applied to the
# real persist filesystem.

PATH=/system/bin:/system/xbin:/vendor/bin:/sbin:/bin
export PATH

PERSIST_MNT=/mnt/twrp_persist
LOG_NAME=twrp_logs

DMESG_MAX=524288          # 512 KiB
RECOVERY_LOG_MAX=1048576  # 1 MiB
LOGCAT_MAX=524288         # 512 KiB
PSTORE_MAX=524288         # 512 KiB per pstore file
MIN_FREE_KB=1024          # keep at least 1 MiB free on persist

ROOT=
INITIALIZED=0
CHANGED=0
HAVE_CMP=0
iter=0

if command -v cmp >/dev/null 2>&1; then
    HAVE_CMP=1
fi

is_mounted_at() {
    _want=$1
    while read -r _src _mp _rest; do
        if [ "$_mp" = "$_want" ]; then
            return 0
        fi
    done < /proc/mounts
    return 1
}

find_persist_dev() {
    for _p in \
        /dev/block/by-name/persist \
        /dev/block/platform/bootdevice/by-name/persist \
        /dev/block/platform/soc/by-name/persist \
        /dev/block/platform/soc/1b500000.mmc/by-name/persist \
        /dev/block/platform/*/by-name/persist \
        /dev/block/platform/*/*/by-name/persist; do
        if [ -e "$_p" ]; then
            echo "$_p"
            return 0
        fi
    done
    return 1
}

get_free_kb() {
    _line=$(df -k "$1" 2>/dev/null | tail -n 1)
    set -- $_line
    if [ "$#" -ge 4 ]; then
        echo "$4"
    else
        echo 0
    fi
}

ensure_persist_mount() {
    # If TWRP mounted /persist, use that mount and avoid a duplicate mount.
    if is_mounted_at /persist; then
        if is_mounted_at "$PERSIST_MNT"; then
            umount "$PERSIST_MNT" 2>/dev/null
        fi
        ROOT=/persist/$LOG_NAME
        return 0
    fi

    if ! is_mounted_at "$PERSIST_MNT"; then
        _dev=$(find_persist_dev) || return 1
        mkdir -p "$PERSIST_MNT" 2>/dev/null
        mount -t ext4 -o rw,noatime,nosuid,nodev "$_dev" "$PERSIST_MNT" 2>/dev/null || \
            mount -t auto -o rw,noatime,nosuid,nodev "$_dev" "$PERSIST_MNT" 2>/dev/null || \
            return 1
    fi
    ROOT=$PERSIST_MNT/$LOG_NAME
    return 0
}

install_if_changed() {
    _src=$1
    _dest=$2
    [ -f "$_src" ] || return 1

    if [ -f "$_dest" ]; then
        if [ "$HAVE_CMP" = 1 ]; then
            if cmp -s "$_src" "$_dest" 2>/dev/null; then
                return 0
            fi
        else
            _old_size=$(wc -c < "$_dest" 2>/dev/null)
            _new_size=$(wc -c < "$_src" 2>/dev/null)
            if [ -n "$_old_size" ] && [ "$_old_size" = "$_new_size" ]; then
                return 0
            fi
        fi
    fi

    _size=$(wc -c < "$_src" 2>/dev/null)
    [ -n "$_size" ] || _size=0
    _need_kb=$(( (_size + 1023) / 1024 + MIN_FREE_KB ))
    _free_kb=$(get_free_kb "$ROOT")
    if [ "$_free_kb" -lt "$_need_kb" ] 2>/dev/null; then
        return 1
    fi

    cp "$_src" "$_dest.tmp" 2>/dev/null || {
        rm -f "$_dest.tmp" 2>/dev/null
        return 1
    }
    mv -f "$_dest.tmp" "$_dest" 2>/dev/null || {
        rm -f "$_dest.tmp" 2>/dev/null
        return 1
    }
    chmod 0644 "$_dest" 2>/dev/null
    CHANGED=1
    return 0
}

snapshot_simple() {
    _src=$1
    _dest=$2
    _max=$3
    [ -r "$_src" ] || return 0
    cat "$_src" > /tmp/.twrp_cat 2>/dev/null || return 0
    if [ "$_max" -gt 0 ]; then
        tail -c "$_max" /tmp/.twrp_cat > /tmp/.twrp_snap 2>/dev/null || {
            rm -f /tmp/.twrp_cat 2>/dev/null
            return 0
        }
    else
        cp /tmp/.twrp_cat /tmp/.twrp_snap 2>/dev/null || {
            rm -f /tmp/.twrp_cat 2>/dev/null
            return 0
        }
    fi
    install_if_changed /tmp/.twrp_snap "$_dest"
    rm -f /tmp/.twrp_cat /tmp/.twrp_snap 2>/dev/null
}

snapshot_dmesg() {
    dmesg > /tmp/.twrp_dmesg 2>/dev/null || return 0
    [ -s /tmp/.twrp_dmesg ] || {
        rm -f /tmp/.twrp_dmesg 2>/dev/null
        return 0
    }
    tail -c "$DMESG_MAX" /tmp/.twrp_dmesg > /tmp/.twrp_snap 2>/dev/null
    install_if_changed /tmp/.twrp_snap "$ROOT/current/dmesg.log"
    rm -f /tmp/.twrp_dmesg /tmp/.twrp_snap 2>/dev/null
}

snapshot_recovery_log() {
    [ -r /tmp/recovery.log ] || return 0
    tail -c "$RECOVERY_LOG_MAX" /tmp/recovery.log > /tmp/.twrp_snap 2>/dev/null
    install_if_changed /tmp/.twrp_snap "$ROOT/current/recovery.log"
    rm -f /tmp/.twrp_snap 2>/dev/null
}

snapshot_logcat() {
    command -v logcat >/dev/null 2>&1 || return 0
    if command -v timeout >/dev/null 2>&1; then
        timeout 3 logcat -d -t 4000 -v threadtime > /tmp/.twrp_logcat 2>/dev/null
    else
        logcat -d -t 4000 -v threadtime > /tmp/.twrp_logcat 2>/dev/null
    fi
    [ -s /tmp/.twrp_logcat ] || {
        rm -f /tmp/.twrp_logcat 2>/dev/null
        return 0
    }
    tail -c "$LOGCAT_MAX" /tmp/.twrp_logcat > /tmp/.twrp_snap 2>/dev/null
    install_if_changed /tmp/.twrp_snap "$ROOT/current/logcat.log"
    rm -f /tmp/.twrp_logcat /tmp/.twrp_snap 2>/dev/null
}

snapshot_pstore() {
    for _f in /sys/fs/pstore/*; do
        [ -f "$_f" ] || continue
        _base=${_f##*/}
        cat "$_f" > /tmp/.twrp_cat 2>/dev/null || continue
        tail -c "$PSTORE_MAX" /tmp/.twrp_cat > /tmp/.twrp_snap 2>/dev/null || continue
        install_if_changed /tmp/.twrp_snap "$ROOT/pstore/$_base"
    done
    rm -f /tmp/.twrp_cat /tmp/.twrp_snap 2>/dev/null
}

write_readme() {
    cat > /tmp/.twrp_readme <<'EOF'
TWRP early boot logs for Xiaomi dew (Redmi 15C / POCO C85)
===========================================================

These files are written by /system/bin/twrp_persist_log.sh onto the
unencrypted persist partition (root of the partition: /twrp_logs). They
survive TWRP bootloops/reboots and do not require /data decryption.

From rooted stock Android the partition is mounted at /mnt/vendor/persist:

  su -c 'ls -l /mnt/vendor/persist/twrp_logs'
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/dmesg.log' > dmesg.log
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/recovery.log' > recovery.log
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/logcat.log' > logcat.log
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/boot_info.txt'
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/props.txt'
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/mounts.txt'
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/input_devices.txt'
  su -c 'ls -l /mnt/vendor/persist/twrp_logs/pstore'
  su -c 'cat /mnt/vendor/persist/twrp_logs/current/last_kmsg.log'

You can also copy them out from a root shell/file manager, for example:

  su -c 'cp -r /mnt/vendor/persist/twrp_logs /sdcard/Download/'

Meaning of the folders:
  current  = logs from the most recent TWRP boot (may end abruptly on crash)
  previous = logs from the TWRP boot before that (rotated each boot)
  pstore   = copies of /sys/fs/pstore crash files (ramoops) if the kernel
             saved any panic/oops/console data across the reboot

Do not wipe/flash the persist partition or factory reset before copying the
logs. Flashing stock boot/vendor_boot does not touch persist.
EOF
    install_if_changed /tmp/.twrp_readme "$ROOT/README.txt"
    rm -f /tmp/.twrp_readme 2>/dev/null
}

write_boot_info() {
    {
        echo "timestamp=$(date 2>/dev/null)"
        echo "uptime_at_start=$(cat /proc/uptime 2>/dev/null)"
        echo "kernel_version=$(cat /proc/version 2>/dev/null)"
        echo "cmdline=$(cat /proc/cmdline 2>/dev/null)"
        echo "bootreason=$(getprop ro.boot.bootreason 2>/dev/null)"
        echo "bootmode=$(getprop ro.bootmode 2>/dev/null)"
        echo "slot=$(getprop ro.boot.slot_suffix 2>/dev/null)"
        echo "hardware=$(getprop ro.hardware 2>/dev/null)"
        echo "verifiedbootstate=$(getprop ro.boot.verifiedbootstate 2>/dev/null)"
        echo "bootloader=$(getprop ro.bootloader 2>/dev/null)"
        echo "serialno=$(getprop ro.serialno 2>/dev/null)"
    } > /tmp/.twrp_bootinfo 2>/dev/null
    install_if_changed /tmp/.twrp_bootinfo "$ROOT/current/boot_info.txt"
    rm -f /tmp/.twrp_bootinfo 2>/dev/null
}

init_log_store() {
    mkdir -p "$ROOT" 2>/dev/null
    if [ -d "$ROOT/current" ]; then
        rm -rf "$ROOT/previous" 2>/dev/null
        mv "$ROOT/current" "$ROOT/previous" 2>/dev/null
    fi
    mkdir -p "$ROOT/current" "$ROOT/pstore" 2>/dev/null
    chmod 0755 "$ROOT" "$ROOT/current" "$ROOT/pstore" 2>/dev/null

    write_readme
    write_boot_info
    snapshot_pstore
    snapshot_simple /proc/bus/input/devices "$ROOT/current/input_devices.txt" 0
    CHANGED=1
    sync
    CHANGED=0
}

mkdir -p /tmp 2>/dev/null

while :; do
    if ! ensure_persist_mount; then
        sleep 1
        iter=$((iter + 1))
        continue
    fi

    if [ "$INITIALIZED" = 0 ]; then
        init_log_store
        INITIALIZED=1
    fi

    snapshot_dmesg
    snapshot_pstore
    snapshot_simple /proc/bus/input/devices "$ROOT/current/input_devices.txt" 0
    snapshot_simple /proc/mounts "$ROOT/current/mounts.txt" 0
    snapshot_simple /proc/last_kmsg "$ROOT/current/last_kmsg.log" 524288

    # Capture properties only while they are still settling (tiny file).
    if [ "$iter" -lt 60 ]; then
        getprop > /tmp/.twrp_props 2>/dev/null
        if [ -s /tmp/.twrp_props ]; then
            install_if_changed /tmp/.twrp_props "$ROOT/current/props.txt"
        fi
        rm -f /tmp/.twrp_props 2>/dev/null
    fi

    # TWRP's own log. Mirror frequently during the first 30 seconds, then
    # back off so a long normal TWRP session does not wear out persist.
    if [ "$iter" -lt 30 ] || [ $((iter % 5)) -eq 0 ]; then
        snapshot_recovery_log
    fi

    # logcat is useful for early TWRP startup; throttle it once boot settles.
    if [ "$iter" -lt 120 ] || [ $((iter % 60)) -eq 0 ]; then
        snapshot_logcat
    fi

    if [ "$CHANGED" = 1 ]; then
        sync
        CHANGED=0
    fi

    if [ "$iter" -lt 30 ]; then
        sleep 1
    elif [ "$iter" -lt 120 ]; then
        sleep 2
    else
        sleep 5
    fi
    iter=$((iter + 1))
done
