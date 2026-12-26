#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
DIRTY="$1"
DIRTY_BG="$2"

cat /proc/sys/vm/dirty_ratio > ./dirty_ratio
cat /proc/sys/vm/dirty_background_ratio > ./dirty_bg
echo "$DIRTY" > /proc/sys/vm/dirty_ratio || echo 'WARNING: /proc/sys/vm/dirty_ratio is read-only'
echo "$DIRTY_BG" > /proc/sys/vm/dirty_background_ratio || echo 'WARNING: /proc/sys/vm/dirty_background_ratio is read-only'
./linus_stress
rc=$?
cat ./dirty_ratio > /proc/sys/vm/dirty_ratio
cat ./dirty_bg > /proc/sys/vm/dirty_background_ratio || echo 'WARNING: /proc/sys/vm/dirty_background_ratio is read-only'
exit $rc
