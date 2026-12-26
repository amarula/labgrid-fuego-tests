#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start named chroot.

test="chroot_lport"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    killall -9 named >/dev/null 2>&1 || true
    fuego_restore_path /var/named /etc/sysconfig/named \
        /etc/resolv.conf /etc/hosts /etc/bind/named.conf \
        /etc/bind/rndc.conf /etc/bind/rndc.key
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

fuego_backup_path /var/named /etc/sysconfig/named /etc/resolv.conf /etc/hosts

mkdir -p /var/named/chroot/etc/bind
cp -f /etc/bind/* /var/named/chroot/etc/bind/
mkdir -p /var/named/chroot/var/named
mkdir -p /var/named/chroot/var/cache/bind
mkdir -p /var/named/chroot/var/run/named

fuego_backup_path /etc/bind/named.conf /etc/bind/rndc.conf /etc/bind/rndc.key
cp data/bind9/sysconfig/named /etc/sysconfig/named
cp data/bind9/resolv.conf /etc/resolv.conf
cp data/bind9/named.conf /var/named/chroot/etc/bind/named.conf
cp data/bind9/rndc.conf /var/named/chroot/etc/bind/rndc.conf
cp data/bind9/rndc.key /var/named/chroot/etc/bind/rndc.key
ln -s /var/named/chroot/etc/bind/named.conf /etc/bind/named.conf
ln -s /var/named/chroot/etc/bind/rndc.conf /etc/bind/rndc.conf
ln -s /var/named/chroot/etc/bind/rndc.key /etc/bind/rndc.key

cp data/bind9/addr.arpa.db /var/named/chroot/var/named/$tst_bind_file
sed 's/remotehost/'"$remotehost"'/g' \
    data/bind9/linux_test.com.db > data/bind9/linux_test.com.db.tmp
cp data/bind9/linux_test.com.db.tmp \
    /var/named/chroot/var/named/linux_test.com.db
cp data/bind9/hosts /etc/hosts

named -t /var/named/chroot

if netstat -ln | grep ":53"
then
    echo " -> port 53 is active."
else
    echo " -> port 53 is not active."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

if netstat -ln | grep ":953"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
