#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start ospf6d and zebra.
#  At the same time, start syslog-ng and check the keyword "ospf6d" in syslog.

test="syslog"

. ./fuego_board_function_lib.sh

set_init_manager

restore_target() {
    exec_service_on_target ospf6d stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/ospf6d.conf \
        /etc/quagga/zebra.conf /var/log/syslog
}
trap 'restore_target' 0

exec_service_on_target ospf6d stop
exec_service_on_target zebra stop
exec_service_on_target syslog-ng stop

rm -f /var/run/quagga/ospf6d.pid
fuego_backup_path /etc/quagga/ospf6d.conf /etc/quagga/zebra.conf \
    /var/log/syslog

cp data/ospf6d.conf /etc/quagga/ospf6d.conf
cp data/zebra.conf /etc/quagga/zebra.conf
chown quagga:quagga /etc/quagga/*.conf

if exec_service_on_target syslog-ng restart
then
    echo " -> restart of syslog-ng succeeded."
else
    echo " -> restart of syslog-ng failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if exec_service_on_target zebra start
then
    echo " -> start of zebra succeeded."
else
    echo " -> start of zebra failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if exec_service_on_target ospf6d start
then
    echo " -> start of ospf6d succeeded."
else
    echo " -> start of ospf6d failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if cat /var/log/syslog | grep "ospf6d"
then
    echo " -> get the syslog of ospf6d."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get the syslog of ospf6d."
    echo " -> $test: TEST-FAIL"
    exit
fi

exec_service_on_target ospf6d stop
exec_service_on_target zebra stop

restore_target
