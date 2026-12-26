#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  After running the /etc/named.conf to the target, run the named checkconf command in the chroot environment.

test="chroot_chkconf"

restore_target() {
    fuego_restore_path /var/named /etc/sysconfig/named
}

fuego_backup_path /var/named /etc/sysconfig/named

mkdir -p /var/named/chroot/etc/bind
cp -f /etc/bind/* /var/named/chroot/etc/bind/
mkdir -p /var/named/chroot/var/named
mkdir -p /var/named/chroot/var/cache/bind
mkdir -p /var/named/chroot/var/run/named

cp data/bind9/sysconfig/named /etc/sysconfig/named
cp data/bind9/named.conf /var/named/chroot/etc/bind/named.conf

if named-checkconf -t /var/named/chroot
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
