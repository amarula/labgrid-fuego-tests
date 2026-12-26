#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

# Start the named on target.
# Check the listening port.

test="named_lport"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)

restore_target() {
    exec_service_on_target named stop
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
fuego_backup_path /etc/bind/rndc.key
exec_service_on_target named stop

if exec_service_on_target named start
then
    echo " -> start of named succeeded."
else
    echo " -> start of named failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

if netstat -ln | grep ":53"
then
    echo " -> port 53 is exist."
else
    echo " -> port 53 is not exist."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

if netstat -ln | grep ":953"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> port 953 is not exist."
    echo " -> $test: TEST-FAIL"
fi

restore_target
