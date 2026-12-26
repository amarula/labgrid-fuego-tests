#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start bgpd and zebra, then confirm the log file.
#  check the /var/log/quagga/bgpd.log file.

test="logfile"

. ./fuego_board_function_lib.sh

set_init_manager

log_dir_created=0
restore_target() {
    exec_service_on_target bgpd stop
    exec_service_on_target zebra stop
    fuego_restore_path /etc/quagga/bgpd.conf \
        /etc/quagga/zebra.conf /var/log/quagga/bgpd.log
    if [ "$log_dir_created" = "1" ]
    then
        rmdir /var/log/quagga 2>/dev/null || true
    fi
}
trap 'restore_target' 0

exec_service_on_target bgpd stop
exec_service_on_target zebra stop

if [ ! -d /var/log/quagga ]
then
    mkdir -p /var/log/quagga
    chown -R quagga:quagga /var/log/quagga
    log_dir_created=1
fi

fuego_backup_path /etc/quagga/bgpd.conf /etc/quagga/zebra.conf \
    /var/log/quagga/bgpd.log

cp data/bgpd.conf /etc/quagga/bgpd.conf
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

if exec_service_on_target bgpd start
then
    echo " -> start of bgpd succeeded."
else
    echo " -> start of bgpd failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if ls /var/log/quagga/bgpd.log
then
    echo " -> get log file of bgpd."
    echo " -> $test: TEST-PASS"
else
    echo " -> can't get log file of bgpd."
    echo " -> $test: TEST-FAIL"
    exit
fi

restore_target
