#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start multipathd, and check the messages of /var/log/syslog.
#  check the keyword "multipathd".

test="syslog"

logger_service=$(detect_logger_service)

service_status=$(get_service_status multipathd)

exec_service_on_target multipathd stop
exec_service_on_target $logger_service stop

fuego_backup_path /etc/multipath.conf

if [ -f /etc/multipath.conf.example ]
then
    cp /etc/multipath.conf.example /etc/multipath.conf
fi

fuego_backup_path /var/log/syslog

restore_target() {
    fuego_restore_path /etc/multipath.conf /var/log/syslog
}

exec_service_on_target $logger_service restart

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

if cat /var/log/syslog | grep "multipath"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

exec_service_on_target multipathd stop
restore_target
if [ "$service_status" = "active" -o "$service_status" = "unknown" ]
then
    exec_service_on_target multipathd start
fi
