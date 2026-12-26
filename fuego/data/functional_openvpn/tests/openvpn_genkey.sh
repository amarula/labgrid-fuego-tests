#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In target, run command openvpn.
#  option: --genkey

test="genkey"

fuego_backup_path /etc/openvpn/host-target.key

openvpn --genkey --secret /etc/openvpn/host-target.key
if [ -f /etc/openvpn/host-target.key ]
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

fuego_restore_path /etc/openvpn/host-target.key
