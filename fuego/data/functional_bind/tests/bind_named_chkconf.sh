#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  After running the /etc/named.conf to run to the target, run the named checkconf command and verify the normal end.

test="named_chkconf"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    fuego_restore_path /etc/bind/named.conf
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

fuego_backup_path /etc/bind/named.conf
cp data/bind9/named.conf /etc/bind/named.conf

if named-checkconf
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
