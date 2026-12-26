"""Use this module to handle LabGrid resources efficiently, alongside supporting command protocols.

The module exports `CommandProtocol` and `labgrid_acquire_release` for
facilitating interaction with labgrid resources and command protocols.
"""
from common.com_helpers.driver_helpers import get_command_protocol
from common.com_helpers.manager_resource_helpers import labgrid_acquire_release
from common.com_type.types_support import CommandProtocol

__all__ = ["CommandProtocol", "get_command_protocol", "labgrid_acquire_release"]
