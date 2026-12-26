"""Provide functionality to acquire and activate a driver, then retrieve its CommandProtocol from a given target.

This module contains a utility function to interact with a target's driver and retrieve
a CommandProtocol instance. It raises relevant exceptions if the driver is not available
or does not meet the required interface.
"""
from labgrid import Target
from labgrid.exceptions import NoDriverFoundError

from common.com_type.types_support import CommandProtocol


def get_command_protocol(target: Target, driver_name: str, protocol_name: str) -> CommandProtocol:
    """Fetch and activate a command protocol driver from the given target.

    This function retrieves a driver by name from the target, activates it if
    necessary, and validates that it adheres to the required CommandProtocol
    interface. The function raises an error if the specified driver or protocol
    is unavailable or does not meet the required criteria.

    :param target: The target from which the drivers are to be retrieved.
    :param driver_name: Name of the driver to be retrieved from the target.
    :param protocol_name: Optional name of the protocol to refine the CommandProtocol selection.
    :return: The command protocol driver that implements the specified functionality.
    """
    shell = target.get_driver(driver_name)
    if shell is None:
        msg = f"No {driver_name} available on target (name='{protocol_name or driver_name.lower()}')."
        raise NoDriverFoundError(msg)
    target.activate(shell)
    # Use the class name and possibly the protocol name
    if protocol_name is not None:
        cmd = target.get_driver("CommandProtocol", name=protocol_name)
    else:
        cmd = target.get_driver("CommandProtocol")
    if not hasattr(cmd, "run"):
        msg = f"{driver_name} CommandProtocol does not provide 'run'"
        raise NoDriverFoundError(msg)
    return cmd
