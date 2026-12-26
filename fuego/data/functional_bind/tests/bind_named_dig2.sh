#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

# Start the named on target.
# Check the IP address.

test="named_dig2"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    exec_service_on_target named stop
    fuego_restore_path /var/named /etc/sysconfig/named \
        /etc/resolv.conf /etc/bind/named.conf \
        /etc/bind/x86_64_named.conf /etc/bind/rndc.conf \
        /etc/bind/rndc.key /etc/hosts
    if [ "$named_status" = "active" -o "$named_status" = "unknown" ]
    then
        exec_service_on_target named start
    fi
    if [ "$dnsmasq_status" = "active" -o "$dnsmasq_status" = "unknown" ]
    then
        exec_service_on_target dnsmasq start
    fi
}

exec_service_on_target dnsmasq stop
exec_service_on_target named stop

fuego_backup_path /var/named /etc/sysconfig/named \
    /etc/resolv.conf /etc/bind/named.conf \
    /etc/bind/x86_64_named.conf /etc/bind/rndc.conf \
    /etc/bind/rndc.key /etc/hosts

cp data/bind9/resolv.conf /etc/resolv.conf
cp data/bind9/sysconfig/named.nochroot /etc/sysconfig/named
cp data/bind9/named.conf /etc/bind/named.conf
cp data/bind9/x86_64_named.conf /etc/bind/x86_64_named.conf
if [ -d /lib64/ ]
then
    cp -a /etc/bind/x86_64_named.conf /etc/bind/named.conf
fi
cp data/bind9/rndc.conf /etc/bind/rndc.conf
cp data/bind9/rndc.key /etc/bind/rndc.key

mkdir -p /var/named

cp data/bind9/addr.arpa.db /var/named/$tst_bind_file
sed 's/remotehost/'"$remotehost"'/g' \
    data/bind9/linux_test.com.db > data/bind9/linux_test.com.db.tmp
cp data/bind9/linux_test.com.db.tmp /var/named/linux_test.com.db
cp data/bind9/hosts /etc/hosts

exec_service_on_target named start

sleep 5

if dig -x $remotehost | grep "linux-test.com"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
