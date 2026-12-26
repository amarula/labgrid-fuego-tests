#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
IP_TEST='192.168.1.3'

./httpd_test >/dev/null 2>&1 &
HTTPD_PID=$!
sleep 2
if kill -0 "$HTTPD_PID" 2>/dev/null; then
	echo 'TEST-1 OK'
else
	echo 'TEST-1 FAIL'
fi

if wget -q -O /dev/null "http://${IP_TEST}/"; then
	echo 'TEST-2 OK'
else
	echo 'TEST-2 FAIL'
fi
kill "$HTTPD_PID" 2>/dev/null
wait "$HTTPD_PID" 2>/dev/null

./tftpd_test >/dev/null 2>&1 &
TFTPD_PID=$!
sleep 2
if kill -0 "$TFTPD_PID" 2>/dev/null; then
	echo 'TEST-3 OK'
else
	echo 'TEST-3 FAIL'
fi

if tftp -g -r Makefile "$IP_TEST" >/dev/null 2>&1; then
	echo 'TEST-4 OK'
else
	echo 'TEST-4 FAIL'
fi
kill "$TFTPD_PID" 2>/dev/null
wait "$TFTPD_PID" 2>/dev/null

./mdns_test >/dev/null 2>&1 &
MDNS_PID=$!
sleep 1
if kill -0 "$MDNS_PID" 2>/dev/null; then
	echo 'TEST-5 OK'
else
	echo 'TEST-5 FAIL'
fi
kill "$MDNS_PID" 2>/dev/null
wait "$MDNS_PID" 2>/dev/null

./snmp_test >/dev/null 2>&1 &
SNMP_PID=$!
sleep 1
if kill -0 "$SNMP_PID" 2>/dev/null; then
	echo 'TEST-6 OK'
else
	echo 'TEST-6 FAIL'
fi
kill "$SNMP_PID" 2>/dev/null
wait "$SNMP_PID" 2>/dev/null

./sntp_test >/dev/null 2>&1 &
SNTP_PID=$!
sleep 1
if kill -0 "$SNTP_PID" 2>/dev/null; then
	echo 'TEST-7 OK'
else
	echo 'TEST-7 FAIL'
fi
kill "$SNTP_PID" 2>/dev/null
wait "$SNTP_PID" 2>/dev/null

exit 0
