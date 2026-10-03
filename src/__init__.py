# https://docs.python.org/3/tutorial/modules.html#:~:text=The%20__init__.py,on%20the%20module%20search%20path.
from src.logger import logger
from src.utils.cv_unicode import install as _install_unicode_image_io

# Non-ASCII folder/user names (e.g. Hindi, Cyrillic) must work everywhere the
# engine, drawer, designer or agent reads or writes images.
_install_unicode_image_io()

# It takes a few seconds for the imports
logger.info("Loading CRATOR modules...")
