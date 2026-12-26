#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start bgpd and zebra.
#  At the same time, start syslog-ng and check the keyword "bgpd" in syslog.

test="syslog"

. ./fuego_board_function_lib.sh

set_init_manager

restore_target() {
    exec_service_on_target bgpd stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/bgpd.conf \
        /etc/quagga/zebra.conf /var/log/syslog
}
trap 'restore_target' 0

exec_service_on_target bgpd stop
exec_service_on_target zebra stop
exec_service_on_target syslog-ng stop

rm -f /var/run/quagga/bgpd.pid
fuego_backup_path /etc/quagga/bgpd.conf /etc/quagga/zebra.conf \
    /var/log/syslog

cp data/bgpd.conf /etc/quagga/bgpd.conf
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

if exec_service_on_target bgpd start
then
    echo " -> start of bgpd succeeded."
else
    echo " -> start of bgpd failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if cat /var/log/syslog | grep "bgpd"
then
    echo " -> get the syslog of bgpd."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get the syslog of bgpd."
    echo " -> $test: TEST-FAIL"
    exit
fi

restore_target
