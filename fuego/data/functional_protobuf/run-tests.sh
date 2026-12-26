#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
protoc --cpp_out=. --java_out=. --python_out=. addressbook.proto;

if [ -f addressbook_pb2.py ] ; then
echo 'TEST-1 OK'
else
echo 'TEST-1 FAILED'
fi

if [ -f addressbook.pb.cc ] ; then
echo 'TEST-2 OK'
else
echo 'TEST-2 FAILED'
fi

if [ -f addressbook.pb.h ] ; then
echo 'TEST-3 OK'
else
echo 'TEST-3 FAILED'
fi

if [ -d com ] ; then
echo 'TEST-4 OK'
else
echo 'TEST-4 FAILED'
fi
