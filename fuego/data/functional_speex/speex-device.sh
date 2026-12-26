#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
export LD_LIBRARY_PATH=".:$LD_LIBRARY_PATH"

if ./speexenc 1.wav 1.speex; then echo 'TEST-1 OK'; else echo 'TEST-1 FAILED'; fi
if ./speexdec 1.speex 2.wav; then echo 'TEST-2 OK'; else echo 'TEST-2 FAILED'; fi
