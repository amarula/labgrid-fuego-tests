# Runner Quickstart

Use the Runner class to run shell commands on a target device (via local shell or adb)
in your tests.

### Requirements
```python
from common.com_helpers.command_helpers import Runner
```
### Create a Runner Instance

```python
# For direct shell (SSH or local)
runner = Runner(cmd_shell)
# For Android devices via ADB
runner = Runner(cmd_adb)
```
### Shell backend example
```python
runners = Runnner(cmd_shell) # shell backend
rc, stdout, stderr = runners.echo("test")

assert rc == 0, f"Command failed: rc: {rc}, stderr: {stderr}"
assert stdout == ["test"], f"Unexpected output: {stdout}"
assert stderr, f"Unexpected error: {stderr}"
```
### adb backend example
```python
runner = Runner(cmd_adb)
# Read build properties (contains Android version, device info, etc.)
rc, stdout, stderr = runner.cat("/system/build.prop")

assert rc == 0, f"Command failed: rc={rc}, stderr={stderr}"
assert stdout, "No output from build.prop"
assert not stderr, f"Unexpected error: {stderr}"
```
### More examples
```python
runner = Runner(cmd_shell)

# Executes a .sh shell script (including multiline logic) using runner.shell_script()
script = 'for f in /bin/sh /bin/bash; do [ -x "$f" ] && echo "$f exists" || echo "$f missing"; done'
rc, stdout, stderr = runner.shell_script(script)

assert rc == 0
assert any("exists" in line or "missing" in line for line in stdout)
assert not stderr
```
```python
# Find files
runner = Runner(cmd_shell)
rc, stdout, stderr = runner.find("/var/log", "-name", "*.log")
assert rc == 0
```
```python
# Get system info
runner = Runner(cmd_adb)
rc, stdout, stderr = runner.uname("-a")

assert rc == 0, f"Command failed: {stderr}"
assert stdout, "No output received"
assert not stderr, f"Unexpected error: {stderr}"
```
```python
# Backup boot partition to /sdcard/boot.img using dd
runner = Runner(cmd_adb)
rc, stdout, stderr = runner.dd("if=/dev/block/bootdevice/by-name/boot", "of=/sdcard/boot.img", "bs=4096")

# Validate execution
assert rc == 0, f"dd command failed with exit code {rc}"
assert stdout, "dd produced no output"
assert not stderr, f"dd reported an error: {stderr}"
```

### Complete example
```python

import pytest

from common.com_helpers.command_helpers import Runner
from common.com_type.types_support import CommandProtocol


def test_system_check(cmd_shell):
    """Basic system health check using Runner on Android via adbShell."""
    runner = Runner(cmd_shell)

    # Test 1: System is reachable
    rc, stdout, stderr = runner.uname("-a")
    assert rc == 0, "System not reachable"
    assert stdout, "No system info returned"

    # Test 2: Can read hostname (fallback to getprop if /etc/hostname is missing)
    rc, stdout, stderr = runner.cat("/proc/sys/kernel/hostname")
    if rc != 0 or not stdout:
        rc, stdout, stderr = runner.getprop("net.hostname")
    assert rc == 0, "Failed to read hostname"
    assert stdout, "Hostname not available"

    # Test 3: Find log files (fallback to /data/log or skip if not present)
    rc, stdout, stderr = runner.find("/data/log", "-name", "*.log", "-type", "f", timeout=15)
    assert rc == 0 or "No such file" in stderr, "Failed to find log files"
```

### command result tuple - ADB or Shell

| Element | Type | Description                                                       |
|------|------|-------------------------------------------------------------------|
| `rc` | `int` | `Exit code from command on the DUT (0 = success, non-zero = error)` |
| `stdout` | `list[str]` `or` `str` | `Standard output lines from the command on the DUT`                 |
| `stderr` | `list[str]` `or` `str` | `Standard error lines from the command  on the DUT`                 |
---
### Key Features

- **Unified Interface**: Same API for both shell and ADB backends.
- **Consistent Returns**: Every command returns `(rc, stdout, stderr)`.
- **Built-in Logging**: All commands are automatically logged.
- **Common Wrappers**: Pre-built methods for frequent operations.
- **Error Handling**: Clear return codes for success/failure detection.
- **Timeout**: Customizable command timeout, default is 15 seconds.
- **Easy extension**: add custom ADB/shell commands with minimal boilerplate.
