"""CRATOR's engine and services. Import paths are relative to the project root (``src.engine``, ``src.generic``...)."""

from src.log import logger
from src.utils.cv_unicode import install as _install_unicode_image_io

# Non-ASCII folder/user names (e.g. Hindi, Cyrillic) must work everywhere the
# engine, drawer, designer or agent reads or writes images.
_install_unicode_image_io()

# The first import of the engine takes a few seconds.
logger.info("Loading CRATOR modules...")
