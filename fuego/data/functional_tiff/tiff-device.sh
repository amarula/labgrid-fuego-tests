#!/bin/sh
# SPDX-License-Identifier: Apache-2.0

if ./tiff2bw 1.tif 2.tif; then echo 'TEST-1 OK'; else echo 'TEST-1 FAILED'; fi
if ./tiff2pdf -o output.pdf 1.tif; then echo 'TEST-2 OK'; else echo 'TEST-2 FAILED'; fi
if ./tiff2ps -1 jello.tif; then echo 'TEST-3 OK'; else echo 'TEST-3 FAILED'; fi
if ./tiff2rgba -b jello.tif jello; then echo 'TEST-4 OK'; else echo 'TEST-4 FAILED'; fi
if ./tiffcmp jello.tif 111.tif; then echo 'TEST-5 OK'; else echo 'TEST-5 FAILED'; fi
if ./tiffdither -c lzw:2 111.tif 666.tif; then echo 'TEST-6 OK'; else echo 'TEST-6 FAILED'; fi
if ./tiffdump 111.tif; then echo 'TEST-7 OK'; else echo 'TEST-7 FAILED'; fi
if ./tiffinfo 111.tif; then echo 'TEST-8 OK'; else echo 'TEST-8 FAILED'; fi
if ./tiffset jello.tif; then echo 'TEST-9 OK'; else echo 'TEST-9 FAILED'; fi
if ./tiffsplit 11.tif -l; then echo 'TEST-10 OK'; else echo 'TEST-10 FAILED'; fi
if ./tiffcp 11.tif 000.tif; then echo 'TEST-11 OK'; else echo 'TEST-11 FAILED'; fi
if ./tiffcrop 11.tif 0000.tif; then echo 'TEST-12 OK'; else echo 'TEST-12 FAILED'; fi
