"""AI Failover Gateway - use many AI APIs as one, with automatic failover.

A UOBI TECHNOLOGY project. Developed by Ubaid ur Rehman. Commercial license - all rights reserved.
"""
from .router import Router, AllProvidersFailed
from .providers import ProviderError

__all__ = ["Router", "AllProvidersFailed", "ProviderError"]
__version__ = "0.4.0"
