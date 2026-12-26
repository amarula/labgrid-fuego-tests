#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In the target start atd, check the operation if no user .

test="allow_deny_no_user"

. ./fuego_board_function_lib.sh

set_init_manager

restore_target() {
    rm -rf /home/test_for_fuego test_dir
    if id test_for_fuego >/dev/null 2>&1
    then
        userdel -f test_for_fuego >/dev/null 2>&1 || true
    fi
    at -d $(at -l 2>/dev/null | cut -b 1-2) >/dev/null 2>&1 || true
    fuego_restore_path /etc/at.allow /etc/at.deny
}
trap 'restore_target' 0

exec_service_on_target atd stop

if exec_service_on_target atd start
then
    echo " -> start atd succeeded."
else
    echo " -> start atd failed."
    echo " -> $test: TEST-FAIL"
    exit
fi

fuego_backup_path /etc/at.allow /etc/at.deny
cp data/at_no.allow /etc/at.allow
cp data/at_no.deny /etc/at.deny

if ! id test_for_fuego >/dev/null 2>&1
then
    useradd test_for_fuego
fi
mkdir -p /home/test_for_fuego
cp data/test_add.sh /home/test_for_fuego/

su - test_for_fuego -c "at -f /home/test_for_fuego/test_add.sh now + 5 minutes || echo error" > log 2>&1
if cat log | grep "error"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi
rm log

sleep 5

restore_target
exec_service_on_target atd stop
