"""Command line interface."""

import argparse
import fcntl
import logging
import os
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values
from imapclient import IMAPClient
from imapclient.exceptions import IMAPClientError

from rspamd_trainer import __version__, trainer

LOG_DIR = Path('log')

logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog='rspamd-trainer',
        description='Feeds mails from an IMAP mailbox to Rspamd for spam/ham learning. Reads its configuration from '
        '.env in the current directory or from the environment, and logs to log/application.log.',
    )
    parser.add_argument('--version', action='version', version=__version__)
    parser.parse_args()

    config = load_config()
    os.umask(0o027)  # the log contains mail addresses
    LOG_DIR.mkdir(exist_ok=True)
    configure_logging()

    lock = os.open(LOG_DIR, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # released at the end of the process
    except BlockingIOError:
        logger.info('the previous run is still active')
        return 0

    try:
        with IMAPClient(config['HOST'], timeout=60) as server:  # only accepts a valid certificate
            server.login(config['USERNAME'], config['PASSWORD'])
            return 0 if trainer.run(server, config['INBOXPREFIX']) else 1
    except (IMAPClientError, OSError) as e:
        logger.error('%s: %s', type(e).__name__, e)
        return 1


def load_config() -> dict[str, str | None]:
    # .env comes last, as e.g. HOST can be set in the environment for other reasons.
    # No interpolation, as a password can contain ${...}
    config = {'INBOXPREFIX': 'INBOX/', **os.environ, **dotenv_values('.env', interpolate=False)}
    missing = [name for name in ('HOST', 'USERNAME', 'PASSWORD') if not config.get(name)]
    if missing:
        sys.exit(f'rspamd-trainer: missing in the configuration: {", ".join(missing)}')
    return config


class Formatter(logging.Formatter):
    """Escapes line breaks and control characters, as mail headers can contain anything."""

    def formatMessage(self, record: logging.LogRecord) -> str:
        record.message = ''.join(c if c.isprintable() else c.encode('unicode_escape').decode() for c in record.message)
        return super().formatMessage(record)


def configure_logging() -> None:
    log_file = logging.FileHandler(LOG_DIR / 'application.log', encoding='utf-8')
    log_file.setFormatter(Formatter(f'%(asctime)s %(levelname)s ({uuid4().hex[:8]}) - %(message)s'))
    stderr = logging.StreamHandler()  # cron sends this by mail
    stderr.setFormatter(Formatter())
    stderr.setLevel(logging.ERROR)
    logging.basicConfig(level=logging.INFO, handlers=[log_file, stderr])
