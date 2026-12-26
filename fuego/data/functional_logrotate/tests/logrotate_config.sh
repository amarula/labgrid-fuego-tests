#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# check that logrotate parses test config OK
#
#  Turns on verbose mode and confirm the result.
#  option : -dv

test="test config"

if [ -z "${STATUS_FILE}" ] ; then
    STATUS_FILE=/var/lib/rotatelog/status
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

# setup - save status and install test configuration
if [ -f ${STATUS_FILE} ] ; then
    mv ${STATUS_FILE} ${STATUS_FILE}_bak
fi
if [ -f /etc/logrotate.d/test.conf ] ; then
    mv /etc/logrotate.d/test.conf /etc/logrotate.d/test.conf.fuego_bak
fi

cp data/test.conf /etc/logrotate.d/test.conf
chown root /etc/logrotate.d/test.conf

# see if logrotate likes the test configuration
if logrotate -dv /etc/logrotate.d/test.conf ; then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi
