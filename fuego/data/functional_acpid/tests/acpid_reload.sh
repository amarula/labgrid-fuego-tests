#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

# If the target start the acpid.
# Add the action file and event file to /etc/acpid to reload acpid.
# Check the log file.

test="reload"

. ./fuego_board_function_lib.sh

set_init_manager
logger_service=$(detect_logger_service)

restore_target() {
    exec_service_on_target acpid stop
    fuego_restore_path /var/log/syslog /var/log/acpid \
        /etc/acpi/events/testhkey /etc/acpi/actions/test_action.sh
    if [ -f .acpid_actions_created ]
    then
        rmdir /etc/acpi/actions 2>/dev/null || true
        rm -f .acpid_actions_created
    fi
    if [ -f .acpid_events_created ]
    then
        rmdir /etc/acpi/events 2>/dev/null || true
        rm -f .acpid_events_created
    fi
}
trap 'restore_target' 0

if [ ! -d /etc/acpi/actions ]
then
    mkdir -p /etc/acpi/actions
    touch .acpid_actions_created
fi
if [ ! -d /etc/acpi/events ]
then
    mkdir -p /etc/acpi/events
    touch .acpid_events_created
fi

exec_service_on_target $logger_service stop
fuego_backup_path /var/log/syslog /var/log/acpid \
    /etc/acpi/events/testhkey /etc/acpi/actions/test_action.sh
cp data/testhkey /etc/acpi/events/testhkey
cp data/test_action.sh /etc/acpi/actions/test_action.sh

chmod +x /etc/acpi/actions/test_action.sh

sleep 5

exec_service_on_target $logger_service restart

if exec_service_on_target acpid restart
then
    echo " -> restart of acpid succeeded."
else
    echo " -> restart of acpid failed."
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
