#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start ospf6d and zebra, then confirm the log file.
#  check the /var/log/quagga/ospf6d.log file.

test="logfile"

. ./fuego_board_function_lib.sh

set_init_manager

log_dir_created=0
restore_target() {
    exec_service_on_target ospf6d stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/ospf6d.conf \
        /etc/quagga/zebra.conf /var/log/quagga/ospf6d.log
    if [ "$log_dir_created" = "1" ]
    then
        rmdir /var/log/quagga 2>/dev/null || true
    fi
}
trap 'restore_target' 0

exec_service_on_target ospf6d stop
exec_service_on_target zebra stop

if [ ! -d /var/log/quagga ]
then
    mkdir -p /var/log/quagga
    chown -R quagga:quagga /var/log/quagga
    log_dir_created=1
fi

fuego_backup_path /etc/quagga/ospf6d.conf /etc/quagga/zebra.conf \
    /var/log/quagga/ospf6d.log

cp data/ospf6d.conf /etc/quagga/ospf6d.conf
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

if exec_service_on_target ospf6d start
then
    echo " -> start of ospf6d succeeded."
else
    echo " -> start of ospf6d failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if ls /var/log/quagga/ospf6d.log
then
    echo " -> get log file of ospf6d."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get log file of ospf6d."
    echo " -> $test: TEST-FAIL"
    exit
fi

exec_service_on_target ospf6d stop
exec_service_on_target zebra stop

restore_target
