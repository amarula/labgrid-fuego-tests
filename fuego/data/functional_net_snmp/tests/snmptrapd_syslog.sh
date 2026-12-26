#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start snmptrapd, and check if the $snmptrapd_logfile
#  check the keyword "snmptrapd".

test="snmptrapd_syslog"

logger_service=$(detect_logger_service)

snmptrapd_status=$(get_service_status snmptrapd)
snmptrapd_logfile=$(get_service_logfile)
exec_service_on_target snmptrapd stop
exec_service_on_target $logger_service stop

fuego_backup_path $snmptrapd_logfile

restore_target() {
    fuego_restore_path $snmptrapd_logfile
}

exec_service_on_target $logger_service restart

sleep 3

if exec_service_on_target snmptrapd start
then
    echo " -> start of snmptrapd succeeded."
else
    echo " -> start of snmptrapd failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

sleep 3

if cat $snmptrapd_logfile | grep "snmptrapd"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

if [ "$snmptrapd_status" = "inactive" ]
then
    exec_service_on_target snmptrapd stop
fi
restore_target
