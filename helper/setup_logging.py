import logging
from uuid import uuid4
from sys import stdout
from os import path

RUN_ID = str(uuid4())[:8]
DEFAULT_LOG_LEVEL = logging.INFO

def configure_logging(verbose: bool = False, debug: bool = False):
    log_level = logging.DEBUG if debug else DEFAULT_LOG_LEVEL
    log_format = '%(asctime)s %(levelname)s (' + RUN_ID + ') ' + ' - %(message)s'
    logfile = path.join('log', 'application.log')

    log_handlers = [logging.FileHandler(filename=logfile)]
    if verbose:
        log_handlers.append(logging.StreamHandler(stdout))
    logging.basicConfig(level=log_level, format=log_format, handlers=log_handlers)
    return logging.getLogger('rspamd_teacher_application')
