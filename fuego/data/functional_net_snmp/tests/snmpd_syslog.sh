#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start snmpd.
# Check the log of snmpd.

test="snmpd_syslog"

logger_service=$(detect_logger_service)

snmpd_status=$(get_service_status snmpd)
snmpd_logfile=$(get_service_logfile)

exec_service_on_target snmpd stop
exec_service_on_target $logger_service stop

fuego_backup_path $snmpd_logfile

restore_target() {
    fuego_restore_path $snmpd_logfile
}

exec_service_on_target $logger_service restart

sleep 2

if exec_service_on_target snmpd start
then
    echo " -> start of snmpd succeeded."
else
    echo " -> start of snmpd failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

sleep 3

if cat $snmpd_logfile | grep "snmpd"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

if [ "$snmpd_status" = "inactive" ]
then
    exec_service_on_target snmpd stop
fi
restore_target
