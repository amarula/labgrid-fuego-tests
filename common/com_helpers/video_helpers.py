"""Provide helpers for automated brightness, monitor info, and framebuffer routines.

This module offers high-level utilities for querying and manipulating system video hardware,
such as controlling backlight brightness, extracting and validating monitor/display details,
and operating on framebuffer devices in a robust and test-oriented manner.
Use these tools in test automation scenarios where you need to backup, modify, verify, and
restore framebuffer states, or to assert correct video hardware configuration.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from common.com_helpers.command_helpers import Runner

if TYPE_CHECKING:
    from common.com_type.types_support import CommandProtocol

BACKLIGHT_BRIGHTNESS_FILE: Final[str] = "/sys/class/backlight/backlight/brightness"
BACKLIGHT_MAX_BRIGHTNESS_FILE: Final[str] = "/sys/class/backlight/backlight/max_brightness"
BACKLIGHT_MIN_BRIGHTNESS_FILE: Final[str] = "/sys/class/backlight/backlight/min_brightness"
SUPPORTED_RESOLUTIONS_FILE: Final[str] = "/sys/class/graphics/fb0/modes"

UNSET_DEFAULT_BRIGHTNESS_CURRENT: int = -1
DEFAULT_BRIGHTNESS_MAX: int = 100
DEFAULT_BRIGHTNESS_MIN: int = 0


def _fetch_brightness(command: CommandProtocol, file_path: str, fallback: int) -> int:
    """Fetch the brightness value from a given file path using the provided command protocol.

    If the operation fails or the data is invalid, the function returns the specified fallback value.

    :param command: The command protocol used to execute system-level commands.
    :param file_path: Path to the file from which the brightness value is read.
    :param fallback: Integer fallback value to return in case of errors or invalid data.
    :return: The brightness value as an integer, or the fallback value in case of failure.
    """
    runner = Runner(command)
    rc, stdout, _ = runner.cat(f"{file_path}")
    if rc or not stdout or not stdout[0].strip().isdigit():
        return fallback
    return int(stdout[0].strip())


def brightness_info(command: CommandProtocol) -> dict:
    """Fetch brightness-related information.

    The function fetches information including current, maximum, and minimum brightness
    levels from specific system files. The function uses a command interface to read these
    files and falls back to default values if the files are not found or inaccessible.

    :param command: An object implementing the CommandProtocol,
    :return: A dictionary containing brightness information with keys ``current_brightness``,
             ``max_brightness``, and ``min_brightness``.
    """
    files_and_defaults = [
        ("current_brightness", BACKLIGHT_BRIGHTNESS_FILE, UNSET_DEFAULT_BRIGHTNESS_CURRENT),
        ("max_brightness", BACKLIGHT_MAX_BRIGHTNESS_FILE, DEFAULT_BRIGHTNESS_MAX),
        ("min_brightness", BACKLIGHT_MIN_BRIGHTNESS_FILE, DEFAULT_BRIGHTNESS_MIN),
    ]
    return {
        key: _fetch_brightness(command, path, fallback)
        for key, path, fallback in files_and_defaults
    }

def set_brightness(command: CommandProtocol, level: int) -> int:
    """Set the display brightness to the specified level.

    This function executes the necessary commands to adjust the brightness of
    the display. It verifies that the brightness has been successfully set to
    the requested level. If setting the brightness fails or if there is a
    mismatch between the requested level and the actual brightness level, an
    appropriate error is raised.

    :param command: The command execution protocol responsible for interacting
        with system commands and the underlying backlight brightness file.
    :param level: The brightness level to set. This value is expected to
        be an integer and represent the desired brightness level.
    :return: The actual brightness level after the operation completes
        successfully.
    :raises RuntimeError: If there is an error during command execution, or
        if the brightness could not be set due to unexpected reasons.
    :raises ValueError: If the brightness setting does not match the expected
        level after execution of the request.
    """
    runner = Runner(command)
    rc, _, stderr = runner.echo(f"{level} > {BACKLIGHT_BRIGHTNESS_FILE}")
    if rc:
        msg_runtime_err = f"Failed to set brightness (rc={rc}, stderr={stderr})"
        raise RuntimeError(msg_runtime_err)

    value = _fetch_brightness(command, BACKLIGHT_BRIGHTNESS_FILE, fallback=UNSET_DEFAULT_BRIGHTNESS_CURRENT)
    if value != level:
        msg_value_err = f"Failed to set brightness (wanted {level}, got {value})"
        raise ValueError(msg_value_err)
    return value


def _execute_fbset(command: CommandProtocol) -> list[str]:
    """Execute the `fbset` command using the provided CommandProtocol.

    The function  initializes a runner with the given command, executes the `fbset`,
    and processes its output. If the command fails to execute or the output is empty,
    it raises a RuntimeError. The output lines are stripped of leading and trailing
    whitespaces and returned as a list.

    :param command: The command object implementing the CommandProtocol
                    used to run the `fbset` command.
    :return: A list of stripped strings representing the non-empty lines
             of the output from the `fbset` command execution.
    :raises RuntimeError: If the command fails to execute or produces no output.
    """
    runner = Runner(command)
    rc, stdout, stderr = runner.fbset()
    if rc or not stdout:
        msg_runtime_err = f"Failed to execute `fbset`. STDERR: {stderr}, STDOUT: {stdout}"
        raise RuntimeError(msg_runtime_err)
    return [line.strip() for line in stdout if line.strip()]


def _parse_mode_line(lines: list[str]) -> tuple[int, ...]:
    """Parse a mode line from the provided list of strings to extract display resolution and refresh rate.

    This function searches for a line starting with "mode" that conforms to the format
    `mode "<width>x<height>-<refresh rate>"`. Once found, it extracts numerical values
    representing width, height, and refresh rate of a display and returns them as a
    tuple.

    :param lines:
        A list of strings, each representing a line of text from the `fbset` output.
        Typically, these lines include display settings information.
    :return:
        A tuple containing three integers: width, height, and refresh rate, extracted
        from the `mode` line. The tuple format is (width, height, refresh_rate).
    :raises ValueError:
        If no "mode" line is found in the input or the format of the "mode" line cannot
        be parsed.
    """
    mode_line = next((line for line in lines if line.startswith("mode")), None)
    if not mode_line:
        msg_value_err = "No 'mode' line found in `fbset` output."
        raise ValueError(msg_value_err)
    match = re.search(r'mode\s+"(\d+)x(\d+)-(\d+)"', mode_line)
    if not match:
        msg_value_err = f"Failed to parse mode line: {mode_line}"
        raise ValueError(msg_value_err)
    return tuple(map(int, match.groups()))  # (width, height, refresh_rate)


def _parse_geometry_line(lines: list[str]) -> str:
    """Extract the geometry line from the provided list of strings.

    This function scans through the provided list of strings to find the first
    line that starts with the keyword "geometry". If no such line is found,
    it raises a ValueError. The function returns the geometry line when
    successfully found.

    :param lines: A list of strings representing the output from which the
                  geometry line is to be extracted.
    :return: The first line starting with "geometry".
    :raises ValueError: If no line starting with "geometry" is found.
    """
    geometry_line = next((line for line in lines if line.startswith("geometry")), None)
    if not geometry_line:
        msg_value_err = "No 'geometry' line found in `fbset` output."
        raise ValueError(msg_value_err)
    return geometry_line


def _parse_color_depth(lines: list[str]) -> int:
    """Parse the color depth value from the provided lines.

    The function searches for a line starting with "geometry" and extracts
    the color depth value from it. If the format is invalid or the color
    depth cannot be parsed, it raises a ValueError.

    :param lines: A list of strings, where each string represents a line
        of text to be parsed.
    :raises ValueError: If the geometry line is missing or does not
        contain a valid color depth information.
    :return: The color depth extracted from the geometry line as an
        integer.
    """
    geometry_line = next((line for line in lines if line.startswith("geometry")), None)
    match = re.search(r"geometry\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)", geometry_line)
    if not match:
        msg_value_err = f"Failed to parse color depth from geometry line: {geometry_line}"
        raise ValueError(msg_value_err)
    return int(match.group(1))


def _fetch_supported_resolutions(command: CommandProtocol) -> list[tuple[int, int, int]]:
    """Fetch the supported screen resolutions from a predefined file using command protocol.

    Screen resolutions are parsed from the file, following a specific
    format, and returned as a list of tuples.

    :param command: The command protocol to use for fetching the resolutions.
    :return: A list of tuples, each representing a supported screen resolution in the
        format (width, height, refresh_rate).
    :raises RuntimeError: If the command to fetch resolutions fails or stdout is empty.
    """
    supported_modes = []
    runner = Runner(command)
    rc, stdout, stderr = runner.cat(f"{SUPPORTED_RESOLUTIONS_FILE}")
    if rc or not stdout:
        msg = f"Failed to fetch resolutions. Command returned with error. STDERR: {stderr}, STDOUT: {stdout}"
        raise RuntimeError(msg)
    for line in stdout:
        match = re.search(r"U:(\d+)x(\d+)p-(\d+)", line)
        if match:
            supported_modes.append(tuple(map(int, match.groups())))
    return supported_modes


def _parse_rgba_line(lines: list[str]) -> tuple:
    """Extract RGBA values from lines starting with 'rgba'.

    The line must follow the format: 'rgba X/X,Y/Y,Z/Z,W/W', where X, Y, Z, and W are
    numeric channel values. If the line is not found or does not match the expected
    format, a default invalid RGBA tuple (-1, -1, -1, -1) will be returned, or an
    exception will be raised for parsing errors.

    :param lines: List of strings to search for the RGBA configuration line.
    :raises ValueError: If an "rgba" line is found but does not match the required format.
    :return: A tuple of RGBA color values extracted from the configuration in the format
             ((R, R_MAX), (G, G_MAX), (B, B_MAX), (A, A_MAX)), where each channel is
             represented as a tuple of two integers (value, max_value). Returns
             (-1, -1, -1, -1) if no valid configuration is found.
    """
    rgba_line = next((line for line in lines if line.startswith("rgba")), None)
    if not rgba_line:
        return -1, -1, -1, -1  # Default or invalid RGBA settings

    match = re.search(r"rgba\s+(\d+/\d+),(\d+/\d+),(\d+/\d+),(\d+/\d+)", rgba_line)
    if not match:
        msg_value_err = f"Failed to parse RGBA configuration: {rgba_line}"
        raise ValueError(msg_value_err)
    return tuple(tuple(map(int, chan.split("/"))) for chan in match.groups())


def monitor_info(command: CommandProtocol) -> dict:
    """Retrieve monitor information.

    The function interact with the system's framebuffer and parse its current configuration.
    The function processes various output details such as resolution, refresh rate, color
    depth, and supported resolutions to return them as part of a structured dictionary representing
    the current monitor setup.

    :param command: A command execution interface adhering to the `CommandProtocol`.
    :return: A dictionary containing the monitor's resolution, refresh rate,
        color depth, pixel geometry, RGBA configuration, and a list of
        supported resolutions, provided as {key: value} pairs.
    """
    fbset_lines = _execute_fbset(command)
    width, height, refresh_rate = _parse_mode_line(fbset_lines)
    raw_geometry = _parse_geometry_line(fbset_lines)
    color_depth = _parse_color_depth(fbset_lines)
    rgba_config = _parse_rgba_line(fbset_lines)

    supported_resolutions = _fetch_supported_resolutions(command)

    return {
        "resolution": (width, height),
        "refresh_rate": refresh_rate,
        "color_depth": color_depth,
        "geometry": raw_geometry.strip(),
        "rgba": rgba_config,
        "supported_resolutions": supported_resolutions,
    }


def _generate_color_pixel_file_cmd(filepath: str, npixels: int, color: str = "red", block: int = 10000) -> str:
    """Return a shell command to generate a file of npixels of a given color (BGRA) using AWK in chunks.

    :param filepath: Output file path (e.g., /tmp/red_ref.bin)
    :param npixels:  Number of pixels to generate
    :param color:    'red', 'blue', 'green'
    :param block:    Chunk size for each AWK call (default 10000)
    :return:         A shell string to run on the target
    """
    # BGRA layout: b, g, r, a
    if color == "red":
        pattern = "0x00, 0x00, 0xFF, 0x00"
    elif color == "blue":
        pattern = "0xFF, 0x00, 0x00, 0x00"
    elif color == "green":
        pattern = "0x00, 0xFF, 0x00, 0x00"
    else:
        msg = f"Unsupported color pattern: {color}"
        raise ValueError(msg)

    # One-liner chunked safe for slow shells
    return (
        f"rm -f {filepath}; "
        f"for o in $(seq 0 {block} {npixels}); do "
        f"n={block}; [ $((o+{block})) -gt {npixels} ] && n=$(( {npixels} - o )); "
        f"awk 'BEGIN{{for(i=0;i<'\"$n\"';i++) printf \"%c%c%c%c\", {pattern}}}' >> {filepath}; "
        "done"
    )


def _framebuffer_backup_file(runner: Runner,
                             framebuffer_path: str,
                             framebuffer_backup: str,
                             framebuffer_size: int,
) -> tuple[int, list[str]]:
    """Create a backup of the framebuffer by using the `dd` command.

    This function takes the path to the framebuffer, the desired backup file path,
    and the size of the framebuffer in bytes. It uses the provided `Runner` object
    to execute the `dd` command, which copies the framebuffer content into the
    specified backup file. The result of the operation includes the return code
    and any error messages captured during execution.

    :param runner: The interface used to run system commands.
    :param framebuffer_path: The source file path for the framebuffer.
    :param framebuffer_backup: The destination file path for the framebuffer backup file.
    :param framebuffer_size: The size of the framebuffer in bytes.
    :return: A tuple containing the return code of the operation and a list of error messages, if any.
    """
    rc, _, stderr = runner.dd(f"if={framebuffer_path} of={framebuffer_backup} bs={framebuffer_size} count=1")
    return rc, stderr


def _framebuffer_write_input(runner: Runner,
                             mode: str,
                             n_pixels: int,
) -> tuple[str, tuple[int, str]] | tuple[str, tuple[int, list[str]]]:
    """Generate input file and command for framebuffer mode and pixel count.

    This logic determines the input behavior for a framebuffer and supports different modes such as black,
    random, and specific color modes (e.g., red, green, blue).

    The returned tuple contains a string representing the file path of the input
    source and a second tuple with return code and either an empty string or
    errors encountered during generation.

    :param runner: A `Runner` object used to execute shell commands.
    :param mode: Specifies the desired mode for the framebuffer input. Supported
        modes include "black", "random", "red", "green", and "blue".
    :param n_pixels: The number of pixels to be written in the framebuffer file,
        applicable for modes that require pixel generation (e.g., color modes).
    :return: A tuple containing the input source path (str) and another tuple
        of (int, Union[str, list[str]]). The return code (int) indicates success (0)
        or error (non-zero). The second element of the inner tuple provides
        additional context or error messages.
    """
    if mode == "black":
        return "/dev/zero", (0, "")
    if mode == "random":
        return "/dev/urandom", (0, "")
    if mode in ("red", "green", "blue"):
        input_file = f"/tmp/{mode}_pixels.bin"
        gen_cmd = _generate_color_pixel_file_cmd(input_file, n_pixels, color=mode)
        rc, _, stderr = runner.shell_script(gen_cmd)
        return input_file, (rc, stderr)
    return "", (1, f"Unknown mode: {mode}")


def _cmp_cmd_for_color(framebuffer_test_dump: str, ref_file: str, ref_cmd: str) -> str:
    """Construct a shell command to generate a reference color file and compare it to a framebuffer dump.

    This helper creates a command string that first generates the color reference file (using `ref_cmd`)
    and then uses `cmp -l` to compare the framebuffer test dump with this reference file.

    :param framebuffer_test_dump: Path to the framebuffer test dump file to be checked.
    :param ref_file: Path to the reference file containing the expected color pixel data.
    :param ref_cmd: Shell command string for generating the reference file.
    :return: A shell command that, when run, creates the reference and compares it to the test dump.
    """
    return f"{ref_cmd}; cmp -l {framebuffer_test_dump} {ref_file}"


def _framebuffer_compare_cmd(mode: str,
                             framebuffer_test_dump: str,
                             framebuffer_size: int,
                             n_pixels: int,
) -> tuple[str, bool, str]:
    """Compare the framebuffer test dump with specified reference data based on the given mode.

    The function generates comparison commands and determines whether the comparison is
    successful. It also handles different modes such as "black", "random", or specific colors
    ("red", "green", "blue") to test against pre-defined pixel data. Depending on the mode, the
    function may also create a reference file for the comparison.

    :param mode: The mode of the framebuffer test. Supported values are "black", "random",
                 "red", "green", and "blue".
    :param framebuffer_test_dump: Path to the framebuffer test dump file to be compared.
    :param framebuffer_size: The size of the framebuffer in bytes.
    :param n_pixels: The number of pixels to generate for color-specific reference data.
    :return: A tuple containing the comparison command as a string, a boolean indicating
             whether the comparison is valid, and the reference file path (if applicable).
    """
    if mode == "black":
        cmp_cmd = f"cmp -l {framebuffer_test_dump} <(dd if=/dev/zero bs={framebuffer_size} count=1)"
        return cmp_cmd, True, ""
    if mode == "random":
        cmp_cmd = f"cmp -s {framebuffer_test_dump} <(dd if=/dev/zero bs={framebuffer_size} count=1)"
        return cmp_cmd, False, ""
    if mode in ("red", "green", "blue"):
        ref_file = f"/tmp/{mode}_ref.bin"
        ref_cmd = _generate_color_pixel_file_cmd(ref_file, n_pixels, color=mode)
        return _cmp_cmd_for_color(framebuffer_test_dump, ref_file, ref_cmd), True, ref_file
    return "", False, ""


def _framebuffer_restore(runner: Runner,
                         framebuffer_backup: str,
                         framebuffer_path: str,
                         framebuffer_size: int,
                         *tmp_files: str,
) -> None:
    """Restore the state of a framebuffer from a backup file and removes temporary files.

    This function uses the runner to copy the contents of a framebuffer backup file
    to the target framebuffer device and then removes the backup file along with
    any specified temporary files.

    :param runner: An instance of the Runner class used to execute shell commands.
    :param framebuffer_backup: A string representing the path to the framebuffer backup file.
    :param framebuffer_path: A string representing the path to the framebuffer device.
    :param framebuffer_size: An integer specifying the block size for the copy operation.
    :param tmp_files: Additional string file paths representing temporary files to be deleted.
    :return: None
    """
    runner.dd(f"if={framebuffer_backup} of={framebuffer_path} bs={framebuffer_size} count=1")
    runner.rm("-f", framebuffer_backup, *tmp_files)


@dataclass
class FramebufferIO:
    """Helper dataclass to encapsulate all file paths and parameters needed for framebuffer test operations.

    Attributes:
    path: Path to the framebuffer device (e.g., '/dev/fb0').
    backup: Path to the backup file for saving/restoring the framebuffer state.
    test_dump: Path to the temporary file used for dumped framebuffer content (for validation).
    size: Size of the framebuffer in bytes.

    """

    path: str
    backup: str
    test_dump: str
    size: int

def _fb_result(mode: str, success: int, message: str = "") -> dict[str, object]:
    """Generate a dictionary containing the mode, success status, and an optional message.

    This function creates a result object that captures a specific operation's mode,
    its success status, and an optional message for providing additional context.
    The `mode` indicates the kind of operation, while `success` specifies its outcome.

    :param mode: The mode of the operation (operation type).
    :param success: Indicates the success status as an integer (e.g., 0 for failure, 1 for success).
    :param message: Optional detailed message describing the outcome of the operation.
    :return: A dictionary containing the operation's mode, success status, and optional message.
    """
    res = {"mode": mode, "success": success}
    if message:
        res["message"] = message
    return res

def _fb_backup(runner: Runner, fb_io: FramebufferIO, mode: str) -> dict[str, object] | None:
    """Perform a framebuffer backup operation and return a result in case of failure.

    This function attempts to back up a framebuffer by calling an internal
    function and processes its result. If the backup operation fails, it returns
    a result dictionary with the error message; otherwise, it returns None.

    :param runner: An instance of the Runner class responsible for executing
        commands related to the framebuffer operation.
    :param fb_io: An instance of the FramebufferIO class containing the
        framebuffer's path, backup path, and size required for the backup
        process.
    :param mode: A string representing the operational mode for framebuffer results.
    :return: A dictionary with operation result details in case of failure or
        None if the operation succeeds.
    """
    rc, stderr = _framebuffer_backup_file(runner, fb_io.path, fb_io.backup, fb_io.size)
    if rc:
        return _fb_result(mode, -1, f"backup failed: {stderr}")
    return None

def _fb_write_input(runner: Runner, mode: str, n_pixels: int) -> tuple[str, int, str | list[str]]:
    """Write input to the framebuffer by delegating to an internal helper function.

    This function utilizes an internal helper function to write input to the
    framebuffer, processes the input, and returns the resulting data. The function
    is designed to handle input writing for specific modes and pixel configurations
    based on the parameters provided.

    :param runner: Instance of the Runner class used to control and execute
        operations related to framebuffer writing.
    :param mode: The operational mode used for input writing. Specifies how the
        data is handled.
    :param n_pixels: Number of pixels to process in the input during the operation.
    :return: A tuple containing the input file that has been written, the return
        code of the operation, and a string or a list of strings indicating any
        error messages encountered.
    :rtype: tuple[str, int, str | list[str]]
    """
    input_file, (rc, err) = _framebuffer_write_input(runner, mode, n_pixels)
    return input_file, rc, err

def _fb_write(runner: Runner, input_file: str, fb_io: FramebufferIO, mode: str) -> dict[str, object] | None:
    """Write data from a specified input file to a framebuffer device using the dd command.

    This function interacts with a framebuffer interface with the given mode and
    validates the success of the operation.

    :param runner: Runner instance for executing the dd command
    :param input_file: Path to the source input file to write to the framebuffer
    :param fb_io: FramebufferIO object that contains framebuffer path and size information
    :param mode: Mode of operation (e.g., a descriptive tag for this write process)
    :return: A result dictionary containing operation status if there is a write failure, or None
    on success
    """
    rc, _, stderr = runner.dd(f"if={input_file} of={fb_io.path} bs={fb_io.size} count=1")
    if rc:
        return _fb_result(mode, -1, f"write failed: {stderr}")
    return None

def _fb_dump(runner: Runner, fb_io: FramebufferIO, mode: str) -> dict[str, object] | None:
    """Dump the framebuffer data using the provided `runner` and `FramebufferIO` details.

    If the operation fails, an error result is generated.

    :param runner: Runner instance used to execute the `dd` command
    :param fb_io: FramebufferIO instance containing framebuffer path and other related details
    :param mode: String representing the mode of the framebuffer operation
    :return: A dictionary containing the result of the operation if an error occurs,
        or None if the operation is successful
    """
    rc, _, stderr = runner.dd(f"if={fb_io.path} of={fb_io.test_dump} bs={fb_io.size} count=1")
    if rc:
        return _fb_result(mode, -1, f"dump failed: {stderr}")
    return None

def _fb_compare_validate(runner: Runner, fb_io: FramebufferIO, mode: str, n_pixels: int) -> dict[str, object] | None:
    """Execute a framebuffer comparison validation command and evaluates its result.

    This function generates a framebuffer comparison command based on the given
    parameters, executes it using the provided runner, and evaluates the result
    to determine the success or failure of the comparison. If the comparison
    command fails or validation fails, an appropriate result dictionary is
    returned.

    :param runner: The Runner instance used to execute shell commands.
    :param fb_io: An instance of FramebufferIO which contains the framebuffer
                  test dump and size information.
    :param mode: The mode used for the framebuffer comparison. This determines
                 the type of comparison to be executed.
    :param n_pixels: The number of pixels to be compared in the framebuffer.
    :return: A dictionary containing the result of the validation in case of
             failure, or None if validation succeeds.
    """
    cmp_cmd, expect_success, ref_file = _framebuffer_compare_cmd(
        mode, fb_io.test_dump, fb_io.size, n_pixels,
    )
    if not cmp_cmd:
        return _fb_result(mode, -1, "compare failed: Unknown mode")

    try:
        rc, _, stderr = runner.shell_script(cmp_cmd)
    finally:
        if ref_file:
            runner.rm("-f", ref_file)
    if (expect_success and rc != 0) or (not expect_success and rc == 0):
        msg = (
            f"Validation failed for {mode}: {stderr}"
            if expect_success else
            "Framebuffer unexpectedly matches all zeros after writing random data!"
        )
        return _fb_result(mode, -1, f"validate failed: {msg}")
    return None


def framebuffer_routine(
    command: CommandProtocol,
    fb_io: FramebufferIO,
    width: int,
    height: int,
    mode: str,
) -> dict[str, object]:
    """Execute a framebuffer-related routine involving multiple stages.

    The function ensures proper handling of framebuffer operations and returns a result
    indicating the success or failure of the process.

    :param command: An instance implementing the CommandProtocol required for running
                    necessary framebuffer operations.
    :param fb_io: An object of type FramebufferIO containing framebuffer input/output
                  configurations, including path and backup details.
    :param width: The width of the framebuffer in pixels.
    :param height: The height of the framebuffer in pixels.
    :param mode: A string indicating the operational mode of the framebuffer.
    :return: A dictionary containing details of the framebuffer operation result
             including status codes, error information, and mode.
    """
    n_pixels = width * height
    runner = Runner(command)
    result: dict[str, object] | None = None
    input_file: str = ""

    try:
        if result is None:
            result = _fb_backup(runner, fb_io, mode)
        if result is None:
            input_file, rc_input, input_err = _fb_write_input(runner, mode, n_pixels)
            if rc_input:
                result = _fb_result(mode, -1, f"input failed: {input_err}")
        if result is None:
            result = _fb_write(runner, input_file, fb_io, mode)
        if result is None:
            result = _fb_dump(runner, fb_io, mode)
        if result is None:
            result = _fb_compare_validate(runner, fb_io, mode, n_pixels)
        if result is None:
            result = _fb_result(mode, 0, "")
    finally:
        tmp_files = [fb_io.test_dump]
        if input_file.startswith("/tmp/"):
            tmp_files.append(input_file)
        _framebuffer_restore(runner, fb_io.backup, fb_io.path, fb_io.size, *tmp_files)

    return result
