#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
export PATH="$PWD:$PATH"
chmod +x ./*
echo 11111111 > test_raw.raw

check_case() {
	number=$1
	shift
	if "$@"; then
		echo "TEST-${number} OK"
	else
		echo "TEST-${number} FAIL"
	fi
}

check_case 1 sh -c 'gifbg -d tl -s 320 200 -c 255 255 255 -l 64 > bg1.gif'
check_case 2 sh -c 'gifwedge > test_gifwedge.gif'
check_case 3 sh -c 'gif2epsn cover.gif > cover.epsn'
check_case 4 sh -c 'gif2ps cover.gif > cover.ps'
check_case 5 gif2rgb -o cover cover.gif
check_case 6 sh -c 'gifasm bg1.gif porsche.gif > test_gifasm.gif'
check_case 7 sh -c 'gifclip -i 222 0 390 134 solid2.gif > test_gifclip.gif'
check_case 8 sh -c 'gifclrmp -i 2 cover.gif > test_gifclrmp.gif'
check_case 9 sh -c 'gifcomb porsche.gif bg1.gif > test_gifcomb.gif'
check_case 10 sh -c 'text2gif -t abcde > abcde.gif'
check_case 11 sh -c 'giffiltr <abcde.gif > test_giffiltr.gif'
check_case 12 sh -c 'gifspnge <porsche.gif > test_gifspnge.gif'
check_case 13 sh -c 'giffix cover.gif > test_giffix.gif'
check_case 14 sh -c 'gifflip -r solid2.gif > test_gifflip.gif'
check_case 15 sh -c 'gifhisto -b -s 200 512 porsche.gif > test_gifhisto.gif'
check_case 16 gifinfo cover.gif
check_case 17 sh -c 'gifinter cover.gif > test_gifinter.gif'
check_case 18 sh -c 'gifbg | gifinto test_gifinto.gif'
check_case 19 sh -c 'gifbg | gifovly > test_gifovly.gif'
check_case 20 sh -c 'gifpos -s 720 348 -i 400 148 porsche.gif > test_gifpos.gif'
check_case 21 sh -c 'gifrotat -a 45 cover.gif > test_gifrotat.gif'
check_case 22 sh -c 'gifrsize -s 0.45 solid2.gif > test_gifrsize.gif'
check_case 23 sh -c 'giftext cover.gif > giftext.txt'
check_case 24 sh -c 'icon2gif sample.ico > test_icon2gif.gif'
check_case 25 sh -c 'raw2gif -s 1 1 test_raw.raw > test_raw2gif.gif'
check_case 26 sh -c 'gif2rgb x-trans.gif | rgb2gif -s 100 100 > test_rgb2gif.gif'
