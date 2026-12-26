#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  Start the service samba and keep it running on the target

. ./fuego_board_function_lib.sh
set_init_manager

restore_target(){
    samba_restore_conf
    samba_cleanup_artifacts
    if [ "$iptables_status" = "active" -o "$iptables_status" = "unknown" ]
    then
        exec_service_on_target iptables start
    fi
    if [ "$smb_status" = "inactive" ]
    then
        exec_service_on_target smb stop
    fi
}

samba_restore_conf

smb_status=$(get_service_status smb)
iptables_status=$(get_service_status iptables)
echo "$smb_status" > "$3"
echo "$iptables_status" >> "$3"

exec_service_on_target smb stop
exec_service_on_target iptables stop

samba_make_dir /home/test/samba samba

cp data/test1 /home/test/samba/

chown nobody:nobody -R /home/test/samba

samba_backup_conf

sed -i 's/test_target/'"$2"'/g' data/smb06.conf
sed -i 's/test_host/'"$1"'/g' data/smb06.conf
cp data/smb06.conf /etc/samba/smb.conf

if exec_service_on_target smb start
then
    echo " -> start of smb succeeded."
else
    echo " -> start of smb failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    rm -f "$3"
    exit
fi

sleep 5
