#!/bin/sh

if out=$(printf 'hello world\n' | ./minigzip | ./minigzip -d) && [ "$out" = "hello world" ]; then
    echo 'minigzip test OK'
else
    echo 'minigzip test FAILED'
fi

if ./example; then
    echo 'zlib test OK'
else
    echo 'zlib test FAILED'
fi
