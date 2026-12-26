#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
export LD_LIBRARY_PATH=".:$LD_LIBRARY_PATH"

if ./csslint-0.6 -v; then printf '\nTEST-1 OK\n'; else printf '\nTEST-1 FAIL\n'; fi
if ./csslint-0.6 test1.css; then printf '\nTEST-2 OK\n'; else printf '\nTEST-2 FAIL\n'; fi
if ./csslint-0.6 --dump-location test1.css; then printf '\nTEST-3 OK\n'; else printf '\nTEST-3 FAIL\n'; fi
if ./test0 test0.1.css; then printf '\nTEST-4 OK\n'; else printf '\nTEST-4 FAIL\n'; fi
if ./test1 test1.css; then printf '\nTEST-5 OK\n'; else printf '\nTEST-5 FAIL\n'; fi
if ./test2 test2.1.css; then printf '\nTEST-6 OK\n'; else printf '\nTEST-6 FAIL\n'; fi
if ./test3 test3.css; then printf '\nTEST-7 OK\n'; else printf '\nTEST-7 FAIL\n'; fi
if ./test4 test4.1.css; then printf '\nTEST-8 OK\n'; else printf '\nTEST-8 FAIL\n'; fi
if ./test5 test5.1.css; then printf '\nTEST-9 OK\n'; else printf '\nTEST-9 FAIL\n'; fi
if ./test6 test5.1.css; then printf '\nTEST-10 OK\n'; else printf '\nTEST-10 FAIL\n'; fi
