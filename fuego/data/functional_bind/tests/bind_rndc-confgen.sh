#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target execute command rndc-confgen, and confirm the file rndc.key.

test="rndc-confgen"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    fuego_restore_path /etc/bind/rndc.key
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

fuego_backup_path /etc/bind/rndc.key
rndc-confgen -a -k rndckey -r /dev/urandom

echo "sleep 60 seconds"
sleep 60

if ls /etc/bind/rndc.key
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
