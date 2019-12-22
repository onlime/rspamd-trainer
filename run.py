#!/usr/bin/env python3
from dotenv import load_dotenv
from os import getenv
import email
from imapclient import IMAPClient
from subprocess import check_call, check_output, PIPE

load_dotenv()
HOST = getenv("HOST")
USERNAME = getenv("USERNAME")
PASSWORD = getenv("PASSWORD")
INBOXPREFIX = getenv("INBOXPREFIX")

folder_suffixes = ['spam', 'ham', 'spam_reply']

with IMAPClient(HOST, ssl=True) as server:
    server.login(USERNAME, PASSWORD)
    for suffix in folder_suffixes:
        report_folder = '{}report_{}'.format(INBOXPREFIX, suffix)
        learned_folder = '{}learned_{}'.format(INBOXPREFIX, suffix)
        rspamc_command = 'lean_spam' if suffix.startswith('spam') else 'learn_ham'

        server.select_folder(report_folder, readonly=False)
        messages = server.search('ALL')
        for uid, message_data in server.fetch(messages, 'RFC822').items():
            raw_message = message_data[b'RFC822']
            msg = email.message_from_bytes(raw_message)
            print('{}:{} From:{} To:{}'.format(report_folder, uid, msg.get('From'), msg.get('To')))
            
            # TODO: Somehow pipe raw_message or raw_message.decode('utf-8') into rspamc
            #check_call(['/usr/bin/rspamc', rspamc_command], stdin=PIPE)
            message_decoded = raw_message.decode('utf-8')
            #check_call(['/usr/bin/rspamc', rspamc_command], stdin=message_decoded)
            rspamc_stat = check_output(['/usr/bin/rspamc', 'stat'], stdin=message_decoded)
            print(rspamc_stat)
            #print(raw_message.decode('utf-8'))

            # messsage has been learned, move to learned folder
            # server.move([uid], learned_folder)
