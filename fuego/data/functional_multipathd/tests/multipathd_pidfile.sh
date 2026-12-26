#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start multipathd, and check if the /var/run/multipathd.pid is exist
#  check the keyword "multipathd".

test="pidfile"

service_status=$(get_service_status multipathd)

exec_service_on_target multipathd stop

fuego_backup_path /etc/multipath.conf

if [ -f /etc/multipath.conf.example ]
then
    cp /etc/multipath.conf.example /etc/multipath.conf
fi

restore_target() {
    fuego_restore_path /etc/multipath.conf
}

if exec_service_on_target multipathd start
then
    echo " -> start of multipathd succeeded."
else
    echo " -> start of multipathd failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

sleep 10

if test -f /var/run/multipathd.pid
then
    echo " -> get the pidfile of multipathd."
else
    echo " -> can't get the pidfile of multipathd."
    echo " -> $test: TEST-FAIL"
    exec_service_on_target multipathd stop
    restore_target
    if [ "$service_status" = "active" -o "$service_status" = "unknown" ]
    then
        exec_service_on_target multipathd start
    fi
    exit
fi

exec_service_on_target multipathd stop

if test ! -f /var/run/multipathd.pid
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
if [ "$service_status" = "active" -o "$service_status" = "unknown" ]
then
    exec_service_on_target multipathd start
fi
