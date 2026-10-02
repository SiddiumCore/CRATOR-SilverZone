"""
Processors package - processors are discovered dynamically by ProcessorManager.
Do not import processors here to avoid circular import issues.
"""
# Empty __init__.py - processors are loaded by ProcessorManager via walk_package
# or explicit imports in the fallback method
__all__ = []

