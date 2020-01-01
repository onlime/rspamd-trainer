#!/usr/bin/env python3
import email
from helper.setup_logging import configure_logging
from imapclient import IMAPClient
from subprocess import run, PIPE, CalledProcessError
from settings import HOST, USERNAME, PASSWORD, INBOXPREFIX, folder_suffixes

logger = configure_logging()
error_folder = '{}rspamc_error'.format(INBOXPREFIX)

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

            logger.info('{}:{} From:{} To:{}'.format(report_folder, uid, msg.get('From'), msg.get('To')))
            logger.info('running rspamc {} ...'.format(rspamc_command))

            #message_decoded = msg.as_string() # might fail with KeyError: 'content-transfer-encoding'
            # Content-Type header: RFC1341 https://www.w3.org/Protocols/rfc1341/7_1_Text.html
            # default character set, which must be assumed in the absence of a charset parameter, is us-ascii
            # But we prefer utf-8 as default charset:
            message_charset = msg.get_content_charset('utf-8')
            message_decoded = raw_message.decode(message_charset)
            p = run(['/usr/bin/rspamc', rspamc_command], stdout=PIPE, input=message_decoded, encoding=message_charset)
            try:
                p.check_returncode() # If returncode is non-zero, raise a CalledProcessError.
                logger.info('rspamc output:\n{}'.format(p.stdout.rstrip()))
                # messsage has been learned, move to learned folder
                if not server.folder_exists(learned_folder):
                    server.create_folder(learned_folder)
                    server.subscribe_folder(learned_folder)
                server.move([uid], learned_folder)
            except CalledProcessError as e:
                logger.warning('rspamc {} failed on email with Message-ID: {}'.format(rspamc_command, msg.get('Message-ID')))
                logger.warning('rspamc error ({}): {}'.format(p.returncode, e.output))
                # move failed message to rspamc_error folder
                if not server.folder_exists(error_folder):
                    server.create_folder(error_folder)
                    server.subscribe_folder(error_folder)
                server.move([uid], error_folder)
                logger.warning('email was moved to {}'.format(error_folder))
