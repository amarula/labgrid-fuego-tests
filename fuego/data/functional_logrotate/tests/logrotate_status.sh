#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# check if status file has entry for testlog when rotating a file
#
#  Turns on verbose mode.
#  option : -v

test="log status add"

if [ -z "${STATUS_FILE}" ] ; then
    STATUS_FILE=/var/lib/logrotate/status
fi

restore_target() {
    if [ -f /etc/logrotate.d/test.conf.fuego_bak ] ; then
        mv /etc/logrotate.d/test.conf.fuego_bak /etc/logrotate.d/test.conf
    else
        rm -f /etc/logrotate.d/test.conf
    fi
    if [ -f ${STATUS_FILE}_bak ] ; then
        mv ${STATUS_FILE}_bak ${STATUS_FILE}
    else
        rm -f ${STATUS_FILE}
    fi
}
trap 'restore_target' 0

# setup - clear status, set config
if [ -f ${STATUS_FILE} ] ; then
    mv ${STATUS_FILE} ${STATUS_FILE}_bak
fi
if [ -f /etc/logrotate.d/test.conf ] ; then
    mv /etc/logrotate.d/test.conf /etc/logrotate.d/test.conf.fuego_bak
fi
cp data/test.conf /etc/logrotate.d/test.conf

# perform operation
logrotate -v /etc/logrotate.d/test.conf

# see if testlog is in the status file
if tail ${STATUS_FILE} | grep testlog ; then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi
