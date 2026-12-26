#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

# restore the status of target when test finished.

. ./fuego_board_function_lib.sh
set_init_manager

samba_restore_conf
samba_cleanup_artifacts

if [ -n "$1" ] && [ -f "$1" ]
then
    if [ "$(tail -n 1 "$1")" = "active" -o "$(tail -n 1 "$1")" = "unknown" ]
    then
        exec_service_on_target iptables start
    fi
    if [ "$(head -n 1 "$1")" = "inactive" ]
    then
        exec_service_on_target smb stop
    fi
fi

if id test_for_fuego >/dev/null 2>&1
then
    smbpasswd -x test_for_fuego >/dev/null 2>&1 || true
    rm -rf /home/test_for_fuego
    userdel -f test_for_fuego >/dev/null 2>&1 || true
fi

rm -f "$1"
