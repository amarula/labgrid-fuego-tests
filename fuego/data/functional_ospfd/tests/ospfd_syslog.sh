#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start ospfd and zebra.
#  At the same time, start syslog-ng and check the keyword "ospfd" in syslog.

test="syslog"

. ./fuego_board_function_lib.sh

set_init_manager

restore_target() {
    exec_service_on_target ospfd stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/ospfd.conf \
        /etc/quagga/zebra.conf /var/log/syslog
}
trap 'restore_target' 0

exec_service_on_target ospfd stop
exec_service_on_target zebra stop
exec_service_on_target syslog-ng stop

rm -f /var/run/quagga/ospfd.pid
fuego_backup_path /etc/quagga/ospfd.conf /etc/quagga/zebra.conf \
    /var/log/syslog

cp data/ospfd.conf /etc/quagga/ospfd.conf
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

if exec_service_on_target ospfd start
then
    echo " -> start of ospfd succeeded."
else
    echo " -> start of ospfd failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if cat /var/log/syslog | grep "OSPF"
then
    echo " -> get the syslog of ospfd."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get the syslog of ospfd."
    echo " -> $test: TEST-FAIL"
    exit
fi

exec_service_on_target ospfd stop
exec_service_on_target zebra stop

restore_target
