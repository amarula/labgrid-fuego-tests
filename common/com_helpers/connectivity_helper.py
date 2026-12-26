"""Provide a set of utility functions and pytest fixtures for networking tasks.

It includes features for IP address assignment verification, process manipulation, configuration
writing, and testing connectivity using tools such as ping and iperf.

Fixtures in this module are geared towards assisting in running integration tests in network-oriented
environments, enabling step-by-step validation of connectivity, IP configuration, and process behaviors.

Functions:
- _build_ip_grep_cmd: Constructs a shell command with `ip` and `grep` pipelines.
- write_conf: Writes configuration content to a file on the DUT device.
- start_wpa: Starts a Wi-Fi Supplicant process for a specific interface.
- stop_processes: Terminates processes by name on the DUT.
- pytest fixtures such as get_tac_ip, ipgrep_check, wifi_env, etc., support test scenarios for
  connectivity and process management.
"""
from __future__ import annotations

import json
import logging
import re
import shlex
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from labgrid.driver import ExecutionError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from _pytest.fixtures import SubRequest
    from labgrid.environment import Environment
    from labgrid.target import Target

    from common.com_type.types_support import CommandProtocol

from common.utils.output_normalizer import normalize_to_str

logger = logging.getLogger(__name__)


def _build_ip_grep_cmd(
    patterns: Iterable[str],
    *,
    show: str | None = None,
    quiet_last: bool = True,
    extra_grep_flags: str = "",
) -> str:
    """Build: ip a | grep <p1> | ... | grep -q <pn> .

    - patterns: sequence of strings to pass to grep in order
    - show: add show <iface> to the ip command
    - quiet_last: add -q to the last grep
    - extra_grep_flags: extra flags for every grep (e.g. "-E", "-w")
    """
    cmd_parts = ["ip a"]
    if show:
        cmd_parts.append(f"show {shlex.quote(show)}")
    piped_parts = [" ".join(cmd_parts)]
    patterns = list(patterns)
    n = len(patterns)
    for i, pat in enumerate(patterns, start=1):
        flags = extra_grep_flags.strip()
        if quiet_last and i == n:
            flags = (flags + " -q").strip()
        grep = "grep" + (f" {flags}" if flags else "")
        piped_parts.append(f"{grep} {shlex.quote(pat)}")
    return " | ".join(piped_parts)


@pytest.fixture
def get_tac_ip(env: Environment) -> Callable[[], str]:
    """Get the configured TAC IP address from the environment."""
    def _get_tac_ip() -> str:
        return env.get_target("tac").get_resource("NetworkService").address

    return _get_tac_ip


@pytest.fixture
def get_maratona_ip(env: Environment) -> Callable[[], str]:
    """Get the configured Maratona IP address from the environment."""

    def _get_maratona_ip() -> str:
        return env.get_target("maratona").get_resource("NetworkService").address

    return _get_maratona_ip


@pytest.fixture
def ipgrep_check(command: CommandProtocol) -> Callable[..., list[str]]:
    """Run once and fail if the grep pipeline doesn't match.

    Usage Examples:
    ipgrep_check(show="eth0", extra_grep_flags="-w")
    ipgrep_check("LOWER_UP", show="eth0", quiet_last=False)
    """
    def _ipgrep_check(
        *patterns: str,
        show: str | None = None,
        quiet_last: bool = True,
        extra_grep_flags: str = "",
    ) -> list[str]:
        cmd = _build_ip_grep_cmd(patterns, show=show, quiet_last=quiet_last, extra_grep_flags=extra_grep_flags)
        return command.run_check(cmd)

    return _ipgrep_check


@pytest.fixture
def ipgrep_wait(command: CommandProtocol) -> Callable[..., bool]:
    """Poll until the grep pipeline matches, return bool.

    Usage Example: ipgrep_wait(show="eth0", "LOWER_UP", timeout=60.0, sleepduration=5.0)
    """
    def _ipgrep_wait(
        *patterns: str,
        show: str | None = None,
        timeout: float = 30.0,
        sleepduration: float = 1.0,
        extra_grep_flags: str = "",
    ) -> bool:
        cmd = _build_ip_grep_cmd(patterns, show=show, extra_grep_flags=extra_grep_flags)

        try:
            command.poll_until_success(cmd, timeout=timeout, sleepduration=sleepduration)
            result = True
        except ExecutionError:
            result = False

        return result

    return _ipgrep_wait


@pytest.fixture
def run_udhcpc(command: CommandProtocol) -> Callable[..., Any]:
    """Return the stdout lines from udhcpc.

    Usage Example: run_udhcpc("eth0", tries=3, interval=10, timeout=60)
    """
    def _run_udhcpc(
        iface: str,
        *,
        tries: int = 10,
        interval: int = 3,
        timeout: float = 45.0,
    ) -> list[str]:
        cmd = f"udhcpc -i {shlex.quote(iface)} -n -q -t {tries} -T {interval}"
        return command.run_check(cmd, timeout=timeout)

    return _run_udhcpc


@pytest.fixture
def is_ip_reachable(command: CommandProtocol) -> Callable[..., list[str]]:
    """Check if an address is reachable.

    Usage Example: is_ip_reachable("192.168.1.1")
    """
    def _is_ip_reachable(ip: str, *, iface: str = "", timeout: int = 20) -> list[str]:
        iface = f"-I {iface}" if iface else ""
        cmd = f"ping -c 3 {iface} {ip}"
        return command.run_check(cmd, timeout=timeout)

    return _is_ip_reachable

def write_conf(command: CommandProtocol, path: str, config_text: str) -> tuple[Any, Any]:
    """Write `config_text` to `path` on the DUT.

    Returns (stdout, stderr) from the `command.run` used to create the file.
    """
    delim = "LGEOF"
    while delim in config_text:
        delim += "_X"
    cmd = f"cat > {path} <<'{delim}'\n{config_text}\n{delim}\n"
    stdout, stderr, rc = command.run(cmd, timeout = 15)
    if rc != 0 or stderr:
        msg_pyt_fail = f"write_conf rc: {rc}\nstdout: {stdout}\nstderr: {stderr}"
        pytest.fail(msg_pyt_fail)

    return stdout, stderr


def start_wpa(command: CommandProtocol, conf_path: str, interface: str = "wlan0") -> list[str]:
    """Start wpa_supplicant with the given config on the given interface.

    interface defaults to 'wlan0' to preserve backward compatibility with
    existing tests. New tests may provide the interface discovered via
    map_device_to_interface().
    """
    command.run("killall wpa_supplicant",timeout = 15)
    stdout, stderr, rc = command.run(f"wpa_supplicant -B -i {interface} -c {conf_path}", timeout = 15)

    if (rc != 0 or stderr) or not stdout:
        msg_pyt_fail = f"wpa_supplicant rc: {rc}\nstdout: {stdout}\nstderr: {stderr}"
        pytest.fail(msg_pyt_fail)
    return stdout


def stop_processes(command: CommandProtocol, *names: str) -> None:
    """Stop processes by their names using the provided command executor.

    This function takes a command executor and a variable number of process names.
    For each process name, it uses the executor to issue a command to forcefully
    terminate all instances of processes with that name.

    :param command: The command executor which handles running shell commands.
    :param names: Variable-length arguments specifying the names of the processes
        to be terminated.
    :return: None
    """
    for n in names:
        rc, stdout, stderr = command.run(f"killall -9 {n}", timeout=15)
        if rc != 0 or not stdout:
            continue
        if any("no process killed" in line for line in stdout):
            if any("no process killed" in line.lower() for line in stdout):
                logger.info("Process %s not running, skipping killall", n)
            else:
                pytest.fail(f"killall {n} rc={rc}, stdout={stdout}, stderr={stderr}")


@pytest.fixture(scope="module")
def wifi_env(target: Target, command: CommandProtocol) -> Iterator[SimpleNamespace]:
    """Bring up the wifi devices to the DUT.

    Yields an object with attributes:
      - mux: the LXAUSBMuxDriver
      - power: the USBPowerDriver named 'sparklan'
      - write_conf, start_wpa, stop_processes: helper callables
    """
    mux = target.get_driver("LXAUSBMuxDriver")

    # attach DUT and wait for wlan interface
    mux.set_links(["dut-device"])
    try:
        command.poll_until_success("ip a | grep -q wlan0", timeout=120.0)

        # create a minimal helpers object inline (no external namespace factory)
        helpers = SimpleNamespace(
            write_conf=write_conf,
            start_wpa=start_wpa,
            stop_processes=stop_processes,
        )
        yield helpers
    finally:
        try:
            stop_processes(command, "wpa_supplicant", "dhcpd", "udhcpc")
        finally:
            try:
                command.run(
                    "rm -f /tmp/wpa_supplicant.conf /tmp/wpa_supplicant_ap.conf",
                    timeout=15,
                )
                command.run(
                    "if [ -f /tmp/dhcpd.conf.pytest_bak ]; then "
                    "mv /tmp/dhcpd.conf.pytest_bak /etc/dhcp/dhcpd.conf; "
                    "elif [ -f /tmp/dhcpd.conf.pytest_absent ]; then "
                    "rm -f /etc/dhcp/dhcpd.conf; fi; "
                    "rm -f /tmp/dhcpd.conf.pytest_bak /tmp/dhcpd.conf.pytest_absent",
                    timeout=15,
                )
            finally:
                mux.set_links(["host-device"])


@pytest.fixture
def test_ip_assignment_and_ping_tac(
    ipgrep_check: Callable[..., Any],
    is_ip_reachable: Callable[..., Any],
    get_tac_ip: Callable[[], str],
) -> Callable[[str], None]:
    """Verify IP assignment and connectivity to the TAC over a given network interface.

    Steps performed when invoked:
    1. Checks whether the given interface has a valid IPv4 address assigned.
    2. Confirms the TAC IP is reachable via the given interface.
    3. Logs the detected IP address and connectivity status.
    """

    def _test_ip_assignment_and_ping_tac(network_interface: str) -> None:
        ip_check_output = ipgrep_check("inet ", "scope global", show=network_interface, quiet_last=False)
        msg_log_info = f"ip addr output: {ip_check_output}"
        logger.info(msg_log_info)

        # Extract IP using regex
        ip: str | None = None
        if match := re.search(r"inet ([\d.]+)/\d+", ip_check_output[0]):
            ip = match.group(1)
        else:
            pytest.fail(f"No IP address found on interface {network_interface}")
        logger.info("Current IP address: %s", ip)

        # ping the tac
        tac_ip = get_tac_ip()
        is_ip_reachable(tac_ip, iface=network_interface)
        logger.info("TAC %s reachable via %s", tac_ip, ip)

    return _test_ip_assignment_and_ping_tac


@pytest.fixture
def run_iperf(
    command: CommandProtocol,
    get_maratona_ip: Callable[[], str],
) -> Callable[[str], tuple[float, float]]:
    """Provide a callable utility to run the iPerf3 network.

    These functions ensure performance testing tool and validate network bandwidth
    against a specified target speed.

    :param command: Utility to execute shell commands.
    :param get_maratona_ip: Callable that retrieves the Maratona IP address.

    :return: tuple[float, float]: A tuple containing:
        - sent (float): Number of bytes sent.
        - received (float): Number of bytes received.
    """
    def _run_iperf(network_interface: str) -> tuple[float, float]:
        maratona_ip = get_maratona_ip()
        command.run_check("/etc/init.d/S35iptables stop")
        try:
            target_host = f"{maratona_ip}%{network_interface}" if network_interface else maratona_ip
            command_string = f"/root/iperf3 -c {target_host} -t 10 -p 5201 --json-stream"

            stdout, stderr, rc = command.run(command_string, timeout = 15)

            if (rc != 0 or stderr) or not stdout:
                msg_pyt_fail = f"iPerf3 rc: {rc}\nstdout: {stdout}\nstderr: {stderr}"
                pytest.fail(msg_pyt_fail)

            parsed_data = [json.loads(item) for item in stdout]
            end_event = next((item for item in parsed_data if item.get("event") == "end"), None)
            if end_event is None:
                pytest.fail("Wrong iPerf3 output")
            # this is the bitrate in bits per second so float.
            sent = end_event["data"]["sum_sent"]["bits_per_second"]
            received = end_event["data"]["sum_received"]["bits_per_second"]

            logger.info("sent: %s", sent)
            logger.info("received: %s", received)

            sent_mbps = round(sent / 8 / 1024 / 1024, 2)
            received_mbps = round(received / 8 / 1024 / 1024, 2)
            return sent_mbps, received_mbps
        finally:
            command.run_check("/etc/init.d/S35iptables start")

    return _run_iperf


def map_wlan_to_driver(command: CommandProtocol) -> dict[str, str | None]:
    """Map wireless LAN interfaces to their respective driver names.

    The function queries the system's network interface information
    and device-specific details. This function identifies interfaces
    starting with 'wlan', retrieves device properties from the system
    file path, and extracts any associated driver information.

    :param command: An implementation of CommandProtocol that provides functionality to execute shell commands.
    :return: A dictionary where keys are wireless LAN interface names (e.g., 'wlan0') and values are either the
        associated driver names or None if no driver is found.
    """
    out, _err, rc = command.run("ls /sys/class/net | grep -E '^wlan' || true", timeout = 15)
    # if the command runner returns a non-zero rc treat as no devices
    if rc is not None and rc != 0:
        return {}
    # After check rc == 0 and not None, then we have a valid output.
    out = normalize_to_str(out)
    if not out:
        return {}

    ifaces = [s for s in out.split() if s.startswith("wlan")]
    mapping: dict[str, str | None] = {}
    for iface in ifaces:
        uevent_path = f"/sys/class/net/{iface}/device/uevent"
        stdout, _stderr, rc = command.run(f"cat {uevent_path} 2>/dev/null || true", timeout = 15)
        # check rc == 0 and not None. Then we have a valid output.
        if rc is not None and rc != 0:
            mapping[iface] = None
            continue
        stdout = normalize_to_str(stdout)
        driver = None
        if stdout:
            for line in stdout.splitlines():
                if line.startswith("DRIVER="):
                    driver = line.split("=", 1)[1]
                    break
        mapping[iface] = driver
    return mapping


def map_device_to_interface(command: CommandProtocol) -> dict[str, str | None]:
    """Return a dict mapping device-name -> wlan interface.

    Maps:
      - "sparklan" -> interface whose DRIVER is "rt2800usb"
      - "lm808" -> interface whose DRIVER is "rtl8821au"

    Uses map_wlan_to_driver(command) to get wlan -> DRIVER and picks the
    first interface that matches each driver (or None if not found).
    """
    wlan_to_driver = map_wlan_to_driver(command)

    def _find_iface_by_driver(target: str) -> str | None:
        for iface, drv in wlan_to_driver.items():
            if drv == target:
                return iface
        return None

    return {
        "sparklan": _find_iface_by_driver("rt2800usb"),
        "lm808": _find_iface_by_driver("rtl8821au"),
    }


@pytest.fixture
def setup_ethernet(request: SubRequest,
                   command: CommandProtocol,
                   ipgrep_wait: Callable[..., bool],
                   run_udhcpc: Callable[..., Any],
) -> Iterator[str]:
    """Manage the Ethernet interface state."""
    iface = request.param
    # bring interface down
    command.run_check(f"ip link set {iface} down")
    logger.info("%s down", iface)

    try:
        # bring interface up
        command.run_check(f"ip link set {iface} up")
        logger.info("%s up - starting udhcpc", iface)

        # quick link-state check
        ok = ipgrep_wait("LOWER_UP", show=iface)
        if not ok:
            msg_pyt_fail = f"{iface} link never came up (cable missing?)"
            pytest.fail(msg_pyt_fail)
        msg_log_info = f"{iface} link detected"
        logger.info(msg_log_info)

        udhcpc_output: list[str] = []
        # DHCP attempt - allow the command to fail so we can print diagnostics
        try:
            udhcpc_output = run_udhcpc(iface)
        except ExecutionError as e:
            logger.exception("DHCP failed - dumping extra info")
            logger.info("stdout:\n%s", "\n".join(e.stdout or []))
            logger.info("stderr:\n%s", "\n".join(e.stderr or []))
            link_status = command.run_check(f"ip link show {iface}")
            logger.info("Link status:\n%s", "\n".join(link_status))
            pytest.fail(f"No DHCP lease received on {iface} — check cable or LXA TAC DHCP server")

        # Sanity checks DHCP output
        if not udhcpc_output or not any(line.strip() for line in udhcpc_output):
            pytest.fail("udhcpc produced no output")

        msg_log_info = f"udhcpc output: {udhcpc_output}"
        logger.info(msg_log_info)

        yield iface
    finally:
        command.run_check(f"ip link set {iface} down")
        msg_log_info = f"reset {iface} down"
        logger.info(msg_log_info)


@pytest.fixture
def wifi_help(
    is_ip_reachable: Callable[..., list[str]],
    ipgrep_check: Callable[..., list[str]],
    ipgrep_wait: Callable[..., bool],
    get_tac_ip: Callable[[], str],
    run_iperf: Callable[[str], tuple[float, float]],
) -> SimpleNamespace:
    """Provide a collection of helper functions related to Wi-Fi operations wrapped in a SimpleNamespace object.

    These helpers include functions for checking IP reachability, executing ipgrep checks and waits,
    retrieving a TAC IP address, and running iperf tests. The namespaced functions can assist
    in performing various Wi-Fi-related tasks in test scenarios.

    :param is_ip_reachable: A function that checks if IP addresses are reachable
                            and returns a list of reachable IPs.
    :param ipgrep_check: A function that returns a list of IPs based on
                         ipgrep execution.
    :param ipgrep_wait: A function that performs an ipgrep check with a timeout
                        and returns a boolean indicating success.
    :param get_tac_ip: A function that retrieves the TAC IP address for the system.
    :param run_iperf: A function to run iperf tests with the provided server IP
                      and port number.
    :return: A SimpleNamespace object containing the provided helper functions.
    """
    return SimpleNamespace(
        is_ip_reachable=is_ip_reachable,
        ipgrep_check=ipgrep_check,
        ipgrep_wait=ipgrep_wait,
        get_tac_ip=get_tac_ip,
        run_iperf=run_iperf,
    )
