#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
export LD_LIBRARY_PATH=".:$LD_LIBRARY_PATH"

rm -f testfile testfile.tar
echo 'testfile' > testfile
if ./libtar -C . -c testfile.tar testfile && [ -f testfile.tar ]; then echo 'TEST-1 OK'; else echo 'TEST-1 FAILED'; fi

rm -f testfile
if ./libtar -t testfile.tar | grep -q testfile; then echo 'TEST-2 OK'; else echo 'TEST-2 FAILED'; fi

rm -f testfile
if ./libtar -x testfile.tar && [ -f testfile ]; then echo 'TEST-3 OK'; else echo 'TEST-3 FAILED'; fi
