#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
test="free"

if busybox free
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi;
