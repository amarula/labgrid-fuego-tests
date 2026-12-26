#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target to start acpid acpid, to confirm the acquisition of the log.
#  check the keyword "acpid".

test="logfile"

. ./fuego_board_function_lib.sh

set_init_manager
logger_service=$(detect_logger_service)

restore_target() {
    exec_service_on_target acpid stop
    fuego_restore_path /var/log/syslog /var/log/acpid
}
trap 'restore_target' 0

exec_service_on_target $logger_service stop
exec_service_on_target acpid stop
fuego_backup_path /var/log/syslog /var/log/acpid

sleep 5

exec_service_on_target $logger_service restart
if exec_service_on_target acpid start
then
    echo " -> start of acpid succeeded."
else
    echo " -> start of acpid failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

if tail /var/log/syslog | grep "starting up"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
