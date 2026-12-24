#!/bin/sh
test="free"

if busybox free
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi;
