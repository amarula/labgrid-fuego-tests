#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In target, run command depmod.
#  option: none

test="depmod"

test_krnl_rel=$(uname -r)
restored=0
restore_target() {
    if [ "$restored" = "1" ]
    then
        return
    fi
    restored=1
    if [ -f /lib/modules/$test_krnl_rel/modules.dep_bak ]
    then
        mv /lib/modules/$test_krnl_rel/modules.dep_bak \
            /lib/modules/$test_krnl_rel/modules.dep
    else
        rm -f /lib/modules/$test_krnl_rel/modules.dep
    fi
}
trap 'restore_target' 0

if [ -f /lib/modules/$test_krnl_rel/modules.dep ]
then
    mv /lib/modules/$test_krnl_rel/modules.dep \
        /lib/modules/$test_krnl_rel/modules.dep_bak
fi

depmod

if ls -l /lib/modules/$test_krnl_rel/modules.dep
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

restore_target
