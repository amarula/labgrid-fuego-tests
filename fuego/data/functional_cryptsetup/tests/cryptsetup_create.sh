#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  The testscript checks the following options of the command cryptsetup
#  option: create

test="create"

loop_attached=0
restore_target() {
    if [ -e /dev/mapper/loop_test ]
    then
        cryptsetup remove loop_test >/dev/null 2>&1 || true
    fi
    if [ "$loop_attached" = "1" ]
    then
        losetup -d /dev/loop0 >/dev/null 2>&1 || true
        loop_attached=0
    fi
}
trap 'restore_target' 0

modprobe loop

dd if=/dev/zero of=./cryptloop bs=1k count=1000
losetup -f
if losetup /dev/loop0 ./cryptloop
then
    loop_attached=1
fi

expect <<-EOF
spawn cryptsetup create loop_test /dev/loop0
expect {
 -re "Enter passphrase:" {
           send "test\n"
           send_user " -> $test: create loop_test succeeded.\n"
          }
 default { send_user " -> $test: TEST-FAIL\n" }  }
expect eof
EOF

if ls /dev/mapper | grep loop_test
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi;
restore_target
