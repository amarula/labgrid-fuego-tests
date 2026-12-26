#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

BC_EXPR=$1
BC_RESULT=$2

if [ "$(echo "($BC_EXPR)*2" | bc)" = "$BC_RESULT" ]; then
    echo "OK"
else
    echo "FAIL"
fi
