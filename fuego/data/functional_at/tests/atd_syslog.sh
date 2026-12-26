#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start atd, add job and verify job completion.
#  Check the syslog string "fuego autotest".

test="syslog"

. ./fuego_board_function_lib.sh

set_init_manager

logger_service=$(detect_logger_service)
logger_status=$(get_service_status $logger_service)

restore_target() {
    rm -rf test_dir
    at -d $(at -l 2>/dev/null | cut -b 1-2) >/dev/null 2>&1 || true
    exec_service_on_target atd stop
    fuego_restore_path /var/log/syslog
    if [ "$logger_status" = "active" -o "$logger_status" = "unknown" ]
    then
        exec_service_on_target $logger_service restart
    else
        exec_service_on_target $logger_service stop
    fi
}
trap 'restore_target' 0

exec_service_on_target $logger_service stop
exec_service_on_target atd stop
fuego_backup_path /var/log/syslog
exec_service_on_target $logger_service restart

if exec_service_on_target atd start
then
    echo " -> start atd succeeded."
else
    echo " -> start atd failed."
fi

mkdir test_dir
cp data/test_add.sh test_dir/

at -f test_dir/test_add.sh now + 1 minutes

echo "sleep 60s!"
sleep 60

if cat /var/log/syslog | grep "hello fuego autotest"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
