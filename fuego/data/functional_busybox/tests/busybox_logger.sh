#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  The testscript checks the following options of the command logger
#  1) Option none

test="logger"

msg="This is a test message $(date)"
busybox logger "$msg"
sleep 1
logfile=/var/log/syslog
[ -f "$logfile" ] || logfile=/var/log/messages
if grep "$msg" "$logfile"
then
    echo " -> $test: TEST-PASS"
else
    echo "  Didn't find test string in log"
    echo " -> $test: TEST-FAIL"
fi;
