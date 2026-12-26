#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start snmpd.
# Check the keyword "sysDescr".

test="snmpgetnext"

snmpd_status=$(get_service_status snmpd)

exec_service_on_target snmpd stop

fuego_backup_path /etc/hosts /etc/snmp/snmpd.conf
cp data/bind9/hosts /etc/hosts
cp data/net-snmp/snmpd.conf /etc/snmp/snmpd.conf

restore_target() {
    fuego_restore_path /etc/hosts /etc/snmp/snmpd.conf
}

if exec_service_on_target snmpd start
then
    echo " -> start of snmpd succeeded."
else
    echo " -> start of snmpd failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

if snmpgetnext -v1 -c RWIINCOM -M /usr/share/snmp/mibs localhost system | grep "sysDescr"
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
