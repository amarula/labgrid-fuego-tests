# SPDX-License-Identifier: Apache-2.0
# fuego_board_function_lib.sh
#
# This shell library has a set of utility functions for
# performing actions on the board under test
#

# Use the following defaults, in case routines to detect values
# are not called.  This should show up in error
# messages so that users of the library can detect that
# the required precursor functions were not called

init_manager="init_manager-not-set"
logger_service="logger_service-not-set"
service_status="unknown"
module_status="unknown"

# set_init_manager:
#   detects and sets the init_manager variable, which indicates which
#   initialization control program (process 1) is used on this board
set_init_manager() {
    if ls -l /proc/1/exe | grep systemd 2>&1 >/dev/null ; then
        init_manager="systemd"
    else
        init_manager="sysvinit"
    fi
}

# detect_logger_service
#   determine the name of the logger service on this board
# returns: name of logger service
detect_logger_service() {
    if [ "$init_manager" = "systemd" ] ; then
        logger_service="syslog-ng"
    else
        logger_service="syslog"
    fi
    echo $logger_service
}

# exec_service_on_target:
#   perform an action for a service on the this board
# $1: service name
# $2: action to perform (e.g. start, stop, restart)
# relies on $init_manager being set prior to call
exec_service_on_target() {
    if [ "$init_manager" = "systemd" ]
    then
        systemctl $2 $1
    else
        service $1 $2
    fi
}

# detect_active_eth_device
#   Detect the name of actived ethernet device
# returns: name of actived ethernet device
detect_active_eth_device() {
    ifconfig | cut -d' ' -f1 | sed '/^$/d' > driver_list
    for line in $(cat driver_list)
    do
        if ethtool $line | grep "baseT" > /dev/null
        then
            echo "$line"
            return
        fi
    done
    echo "have no Ethernet device"
}

# get_service_status:
#  get status of service
# returns: status of service
get_service_status() {
    if [ "$init_manager" = "systemd" ]
    then
        service_status=$(systemctl is-active $1)
    else
        service_status="unknown"
        if service $1 status | grep "is running"
        then
            service_status="active"
        else
            if service $1 status | grep "is stopped"
            then
                service_status="inactive"
            fi
        fi
    fi
    echo $service_status
}

# get_service_logfile:
#  get logfile of service
# returns: logfile of service
get_service_logfile() {
    if [ "$init_manager" = "systemd" ]
    then
        service_logfile="/var/log/syslog"
    else
        service_logfile="/var/log/messages"
    fi
    echo $service_logfile
}

# get_module_status:
# get status of module
# returns: status of module
get_module_status() {
    if lsmod | grep $1
    then
        module_status="loaded"
    else
        module_status="unloaded"
    fi
    echo $module_status
}

# Samba test helpers: preserve target files and remove everything created.
samba_restore_conf() {
    if [ -f /etc/samba/smb.conf_bak ]
    then
        mv /etc/samba/smb.conf_bak /etc/samba/smb.conf
    elif [ -f /etc/samba/smb.conf_fuego_created ]
    then
        rm -f /etc/samba/smb.conf
    fi
    rm -f /etc/samba/smb.conf_fuego_created
}

samba_backup_conf() {
    if [ -f /etc/samba/smb.conf ]
    then
        mv /etc/samba/smb.conf /etc/samba/smb.conf_bak
        rm -f /etc/samba/smb.conf_fuego_created
    else
        rm -f /etc/samba/smb.conf_bak
        : > /etc/samba/smb.conf_fuego_created
    fi
}

samba_make_dir() {
    if [ ! -d "$1" ]
    then
        mkdir -p "$1"
        touch ".fuego-samba-$2-created"
    fi
}

samba_cleanup_dir() {
    if [ -f ".fuego-samba-$2-created" ]
    then
        rm -rf "$1"
        rm -f ".fuego-samba-$2-created"
    fi
}

samba_cleanup_artifacts() {
    rm -f /home/test/samba/test1 /home/test/samba_test/test1
    samba_cleanup_dir /home/test/samba samba
    samba_cleanup_dir /home/test/samba_test samba_test
}

# Generic backup and restore helpers for target paths modified by tests.
# The original path is moved to PATH.fuego_bak. If the path did not exist,
# PATH.fuego_absent is created so restore removes anything the test created.
fuego_backup_path() {
    for fuego_path in "$@"
    do
        rm -rf "${fuego_path}.fuego_bak"
        rm -f "${fuego_path}.fuego_absent"
        if [ -e "$fuego_path" ] || [ -L "$fuego_path" ]
        then
            mv "$fuego_path" "${fuego_path}.fuego_bak"
        else
            : > "${fuego_path}.fuego_absent"
        fi
    done
}

fuego_restore_path() {
    for fuego_path in "$@"
    do
        if [ -e "${fuego_path}.fuego_bak" ] || [ -L "${fuego_path}.fuego_bak" ]
        then
            rm -rf "$fuego_path"
            mv "${fuego_path}.fuego_bak" "$fuego_path"
            rm -f "${fuego_path}.fuego_absent"
        elif [ -e "${fuego_path}.fuego_absent" ]
        then
            rm -rf "$fuego_path"
            rm -f "${fuego_path}.fuego_absent"
        fi
    done
}
