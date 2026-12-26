#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  Set the server to access the target even if
#  you don't have a password from the server,
#  and make sure the server can access the target.

test="smbd04"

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

exec_service_on_target smb stop
exec_service_on_target iptables stop

samba_make_dir /home/test/samba samba
samba_make_dir /home/test/samba_test samba_test

cp data/test1 /home/test/samba/

chown nobody:nobody -R /home/test/samba

samba_backup_conf

sed -i 's/test_target/'"$test_target"'/g' data/smb04.conf
cp data/smb04.conf /etc/samba/smb.conf

if exec_service_on_target smb start
then
    echo " -> start of smb succeeded."
else
    echo " -> start of smb failed."
    echo " -> $test: TEST-FAIL"
    restore_target
    exit
fi

sleep 5

expect <<-EOF
spawn smbclient //$test_target/test -N
expect {
 -re ".*smb: .*" {
           send "get test1 /home/test/samba_test/test1\n"
          }
 default { send_user "Can not log into the board.\n"}  }
expect {
 -re ".*smb: .*" {
           send "\n"
          }
 default { send_user "Can not log into the board.\n"}  }
send "exit\n"
expect eof
EOF

if ls /home/test/samba_test/test1
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
