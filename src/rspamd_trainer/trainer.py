"""Learns the messages in the report_* folders and moves them to learned_*."""

import logging
import subprocess
from email.parser import BytesHeaderParser

from imapclient import IMAPClient

logger = logging.getLogger(__name__)

# Suffix of the report_* and learned_* folders => rspamc command
FOLDERS = {
    'spam': 'learn_spam',
    'ham': 'learn_ham',
    'spam_reply': 'learn_ham',  # a user replied to it or forwarded it, so it wasn't spam
}
MAX_SIZE = 50 * 1024 * 1024  # default of max_message in Rspamd


def run(server: IMAPClient, prefix: str) -> bool:
    """Returns False if a message could not be learned. It stays in its folder for the next run."""
    errors = []
    for suffix, command in FOLDERS.items():
        folder = f'{prefix}report_{suffix}'
        server.select_folder(folder)
        for uid in server.search():
            # One message at a time, as all messages of a folder might not fit into memory
            data = server.fetch([uid], ['RFC822.SIZE']).get(uid)
            if data is None:  # deleted in the meantime
                continue
            if not 0 < data[b'RFC822.SIZE'] <= MAX_SIZE:
                move(server, uid, f'{prefix}rspamc_error')
                logger.error('%s:%s is empty or too large, moved to %srspamc_error', folder, uid, prefix)
                continue
            message = server.fetch([uid], ['BODY[]'])[uid][b'BODY[]']

            headers = BytesHeaderParser().parsebytes(message[:65536])
            logger.info(
                '%s:%s From:%.200s To:%.200s Message-ID: %.200s',
                folder,
                uid,
                headers['From'],
                headers['To'],
                headers['Message-ID'],
            )
            logger.info('running rspamc %s ...', command)
            answered, output = learn(command, message)
            if answered:
                move(server, uid, f'{prefix}learned_{suffix}')
                logger.log(logging.INFO if '"success":true' in output else logging.WARNING, 'rspamc output: %s', output)
            else:
                errors.append(output)
                logger.warning('rspamc failed: %s', output)
    if errors:
        logger.error('%d message(s) not learned, they stay for the next run. Last error: %s', len(errors), errors[-1])
    return not errors


def learn(command: str, message: bytes) -> tuple[bool, str]:
    """Returns whether Rspamd gave an answer, and the output of rspamc.

    The message must reach rspamc as it is. Don't decode it, as its charset is chosen by the sender.
    """
    try:
        process = subprocess.run(
            ['rspamc', '--compact', command],
            input=message,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return False, 'no answer within 60 seconds'
    output = process.stdout.decode('utf-8', 'replace').strip()
    # If Rspamd declines to learn a message (e.g. already learned), rspamc exits with 0, but with 1 for this reason
    # in Rspamd 3.1, see https://github.com/rspamd/rspamd/issues/3956
    return process.returncode == 0 or 'all learn conditions denied' in output, output


def move(server: IMAPClient, uid: int, folder: str) -> None:
    if not server.folder_exists(folder):
        server.create_folder(folder)
        server.subscribe_folder(folder)
    server.move([uid], folder)
