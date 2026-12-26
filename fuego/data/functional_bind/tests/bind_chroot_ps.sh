#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start named chroot, and confirm the process condition by command ps.

test="chroot_ps"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    killall -9 named >/dev/null 2>&1 || true
    fuego_restore_path /var/named
    if [ "$named_status" = "active" -o "$named_status" = "unknown" ]
    then
        exec_service_on_target named start
    fi
    if [ "$dnsmasq_status" = "active" -o "$dnsmasq_status" = "unknown" ]
    then
        exec_service_on_target dnsmasq start
    fi
}

killall -9 named >/dev/null 2>&1 || true
exec_service_on_target dnsmasq stop
exec_service_on_target named stop

fuego_backup_path /var/named

mkdir -p /var/named/chroot/etc/bind
cp -f /etc/bind/* /var/named/chroot/etc/bind/
mkdir -p /var/named/chroot/var/named
mkdir -p /var/named/chroot/var/cache/bind
mkdir -p /var/named/chroot/var/run/named

named -t /var/named/chroot

if ps aux | grep "[/]var/named/chroot"
then
    echo " -> get the process of named."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get the process of named."
    echo " -> $test: TEST-FAIL"
fi

restore_target
