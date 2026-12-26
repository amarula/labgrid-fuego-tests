#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

capturetest_run() {
    rm -f capturetest.log
    ./capturetest -b -s > capturetest.log 2>&1 &
    pid=$!
    sleep 2
    kill -INT "$pid" 2>/dev/null
    wait "$pid"
    rc=$?
    if [ "$rc" -eq 0 ] && grep -q 'Listening on' capturetest.log; then
        echo 'TEST-1 OK'
    else
        echo 'TEST-1 FAILED'
        cat capturetest.log
    fi
}

selpolltest_run() {
    rm -f selpolltest.log
    ./selpolltest -s -q > selpolltest.log 2>&1 &
    pid=$!
    sleep 2
    if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid"
        echo 'TEST-6 FAILED'
        cat selpolltest.log
        return
    fi
    kill -TERM "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    echo 'TEST-6 OK'
}

capturetest_run
if ./filtertest 1; then echo 'TEST-2 OK'; else echo 'TEST-2 FAILED'; fi
if ./findalldevstest; then echo 'TEST-3 OK'; else echo 'TEST-3 FAILED'; fi
if ./opentest; then echo 'TEST-4 OK'; else echo 'TEST-4 FAILED'; fi
if ./reactivatetest lo; then echo 'TEST-5 OK'; else echo 'TEST-5 FAILED'; fi
selpolltest_run
if ./valgrindtest; then echo 'TEST-7 OK'; else echo 'TEST-7 FAILED'; fi
