#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  Run the rndc-confgen command in the chroot environment to find the rndc.key file.

test="chroot_rndc-confgen"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    killall -9 named >/dev/null 2>&1 || true
    fuego_restore_path /var/named /etc/sysconfig/named /etc/bind/rndc.key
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

fuego_backup_path /var/named /etc/sysconfig/named /etc/bind/rndc.key

mkdir -p /var/named/chroot/etc/bind
cp -f /etc/bind/* /var/named/chroot/etc/bind/
mkdir -p /var/named/chroot/var/named
mkdir -p /var/named/chroot/var/cache/bind
mkdir -p /var/named/chroot/var/run/named

cp data/bind9/sysconfig/named /etc/sysconfig/named

rndc-confgen -a -k rndckey -t /var/named/chroot
if ls /var/named/chroot/etc/bind/rndc.key
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
