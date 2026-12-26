#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In target, display attributes of volume groups.
#  option: none

test="vgdisplay"

if vgdisplay
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi
