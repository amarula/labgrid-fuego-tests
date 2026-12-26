#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

#  In target, run command lsmod.
#  option: none

test="lsmod"

tst_mod_file="ko file of module"

if modinfo $MODULE_NAME
then
    tst_mod_file=$(modinfo $MODULE_NAME | head -n 1 | cut -d' ' -f8)
else
    echo " -> module $MODULE_NAME does not exist."
    echo " -> $test: TEST-FAIL"
    exit
fi

if lsmod | grep $MODULE_NAME
then
    echo " -> $test: TEST-PASS"
    exit
fi

mkdir test_dir
cp $tst_mod_file test_dir/

insmod test_dir/*.ko

if lsmod | grep $MODULE_NAME
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi

rmmod $tst_mod_file
rm -fr test_dir

