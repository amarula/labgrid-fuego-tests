#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

# when the /var/named/ is transformed run the named checkzone command to verify that it is successfully terminated.

test="named_chkzone1"

named_status=$(get_service_status named)
dnsmasq_status=$(get_service_status dnsmasq)
var_named_created=0

restore_target() {
    fuego_restore_path /var/named/$tst_bind_file /var/named/linux_test.com.db
    if [ "$var_named_created" = "1" ]
    then
        rmdir /var/named 2>/dev/null || true
    fi
    if [ "$named_status" = "active" -o "$named_status" = "unknown" ]
    then
        exec_service_on_target named start
    fi
    if [ "$dnsmasq_status" = "active" -o "$dnsmasq_status" = "unknown" ]
    then
        exec_service_on_target dnsmasq start
    fi
}

exec_service_on_target dnsmasq stop
exec_service_on_target named stop

if [ ! -d /var/named ]
then
    mkdir -p /var/named
    var_named_created=1
fi

fuego_backup_path /var/named/$tst_bind_file /var/named/linux_test.com.db
cp data/bind9/addr.arpa.db /var/named/$tst_bind_file
sed 's/remotehost/'"$remotehost"'/g' \
    data/bind9/linux_test.com.db > data/bind9/linux_test.com.db.tmp
cp data/bind9/linux_test.com.db.tmp /var/named/linux_test.com.db

if named-checkzone linux-test.com /var/named/linux_test.com.db
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
