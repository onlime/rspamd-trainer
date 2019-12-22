#!/usr/bin/env python3
import email
from helper.setup_logging import configure_logging
from imapclient import IMAPClient
from subprocess import run, PIPE
from settings import HOST, USERNAME, PASSWORD, INBOXPREFIX, folder_suffixes

logger = configure_logging()

with IMAPClient(HOST, ssl=True) as server:
    server.login(USERNAME, PASSWORD)
    for suffix in folder_suffixes:
        report_folder = '{}report_{}'.format(INBOXPREFIX, suffix)
        learned_folder = '{}learned_{}'.format(INBOXPREFIX, suffix)
        rspamc_command = 'learn_spam' if suffix.startswith('spam') else 'learn_ham'

        server.select_folder(report_folder, readonly=False)
        messages = server.search('ALL')
        for uid, message_data in server.fetch(messages, 'RFC822').items():
            raw_message = message_data[b'RFC822']
            msg = email.message_from_bytes(raw_message)
            message_decoded = raw_message.decode('utf-8')

            logger.info('{}:{} From:{} To:{}'.format(report_folder, uid, msg.get('From'), msg.get('To')))
            logger.info('running rspamc {} ...'.format(rspamc_command))

            p = run(['/usr/bin/rspamc', rspamc_command], stdout=PIPE, input=message_decoded, encoding='utf-8')
            p.check_returncode() # If returncode is non-zero, raise a CalledProcessError.

            #print(p.returncode)
            logger.info("rspamc output:\n" + p.stdout.rstrip())

            # messsage has been learned, move to learned folder
            server.move([uid], learned_folder)
