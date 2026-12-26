#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
test="wget"

if [ -f ./readme.txt ]; then rm -f ./readme.txt ; fi
busybox wget http://$test_tcpip_host:$test_port_host/fuego/userContent/readme.txt -P ./
if ls  ./ | grep ".*readme.*" | cat ./readme.txt | grep ".*jenkins.*"
then
    echo " -> $test: TEST-PASS"
else
    echo " -> $test: TEST-FAIL"
fi;
rm ./readme.txt
