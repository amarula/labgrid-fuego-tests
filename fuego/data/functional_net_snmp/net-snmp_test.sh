#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
. ./fuego_board_function_lib.sh
set_init_manager

for i in tests/*.sh; do
    source $i
done
