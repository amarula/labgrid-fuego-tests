#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start snmptrapd, and check the syslog.
#  check the keyword "SNMPv2-MIB::coldStart".

test="snmptrapd_coldstart.sh"

snmptrapd_status=$(get_service_status snmptrapd)
snmptrapd_logfile=$(get_service_logfile)
logger_service=$(detect_logger_service)

exec_service_on_target snmptrapd stop
exec_service_on_target $logger_service stop

fuego_backup_path /etc/snmp/snmptrapd.conf $snmptrapd_logfile
cp data/net-snmp/snmptrapd.conf /etc/snmp/snmptrapd.conf

restore_target() {
    fuego_restore_path /etc/snmp/snmptrapd.conf $snmptrapd_logfile
}

exec_service_on_target $logger_service restart

sleep 2

if exec_service_on_target snmptrapd start
then
    echo " -> start of snmptrapd succeeded."
else
    echo " -> start of snmptrapd failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

snmptrap -v2c -c "" -M /usr/share/snmp/mibs localhost "" SNMPv2-MIB::coldStart

sleep 3

if cat $snmptrapd_logfile | grep "SNMPv2-MIB::coldStart"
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
