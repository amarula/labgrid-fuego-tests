#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start snmpd.
# Check the log of IP address.

test="snmpd_syslog_ip"

logger_service=$(detect_logger_service)

snmpd_status=$(get_service_status snmpd)
snmpd_logfile=$(get_service_logfile)
exec_service_on_target snmpd stop
exec_service_on_target $logger_service stop

fuego_backup_path $snmpd_logfile /etc/hosts /etc/snmp/snmpd.conf
cp data/bind9/hosts /etc/hosts
cp data/net-snmp/snmpd.conf /etc/snmp/snmpd.conf

restore_target() {
    fuego_restore_path /etc/hosts /etc/snmp/snmpd.conf $snmpd_logfile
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

snmpget -v1 -c RWIINCOM -M /usr/share/snmp/mibs localhost system.sysDescr.0

sleep 3

if cat $snmpd_logfile | grep "127.0.0.1"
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
