#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start ospfd and zebra, then confirm the process condition by /var/run/quagga/ospfd.pid file.
#  check the keyword "ospfd".

test="pidfile"

. ./fuego_board_function_lib.sh

set_init_manager

restore_target() {
    exec_service_on_target ospfd stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/ospfd.conf /etc/quagga/zebra.conf
}
trap 'restore_target' 0

exec_service_on_target ospfd stop
exec_service_on_target zebra stop
fuego_backup_path /etc/quagga/ospfd.conf /etc/quagga/zebra.conf

cp data/ospfd.conf /etc/quagga/ospfd.conf
cp data/zebra.conf /etc/quagga/zebra.conf
chown quagga:quagga /etc/quagga/*.conf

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

if ls /var/run/quagga/ospfd.pid
then
    echo " -> get the pid of ospfd."
else
    echo " -> can't get the pid of ospfd."
    echo " -> $test: TEST-FAIL"
    exit
fi

exec_service_on_target ospfd stop
exec_service_on_target zebra stop

if ls /var/run/quagga/ospfd.pid
then
    echo " -> $test: TEST-FAIL"
else
    echo " -> $test: TEST-PASS"
fi

restore_target
