import logging

import pytest

from rspamd_trainer import trainer

LEARNED = 'echo \'{"success":true,"filename":"stdin"}\''


class FakeServer:
    """The few IMAPClient methods we use. Messages are kept by folder and UID."""

    def __init__(self, **messages):
        self.folders = {'INBOX/report_spam': {}, 'INBOX/report_ham': {}, 'INBOX/report_spam_reply': {}}
        for suffix, raw_messages in messages.items():
            self.folders[f'INBOX/report_{suffix}'] = dict(enumerate(raw_messages, start=1))
        self.subscribed = []

    def folder_exists(self, folder):
        return folder in self.folders

    def create_folder(self, folder):
        self.folders[folder] = {}

    def subscribe_folder(self, folder):
        self.subscribed.append(folder)

    def select_folder(self, folder):
        self.selected = self.folders[folder]

    def search(self):
        return list(self.selected)

    def fetch(self, uids, items):
        values = {uid: {'RFC822.SIZE': len(self.selected[uid]), 'BODY[]': self.selected[uid]} for uid in uids}
        return {uid: {item.encode(): values[uid][item] for item in items} for uid in uids}

    def move(self, uids, folder):
        for uid in uids:
            self.folders[folder][uid] = self.selected.pop(uid)

    def count(self):
        return {folder.removeprefix('INBOX/'): len(messages) for folder, messages in self.folders.items() if messages}


@pytest.fixture
def rspamc(tmp_path, monkeypatch):
    """Installs a shell script as rspamc. It stores what it gets on stdin and its last argument."""

    def install(script=LEARNED):
        path = tmp_path / 'rspamc'
        path.write_text(f'#!/bin/sh\ncat > {tmp_path}/stdin\necho "$2" >> {tmp_path}/commands\n{script}\n')
        path.chmod(0o755)
        monkeypatch.setenv('PATH', str(tmp_path), prepend=':')
        return tmp_path

    return install


def mail(charset='utf-8', body=b'Hello'):
    return f'From: a@example.com\r\nContent-Type: text/plain; charset={charset}\r\n\r\n'.encode() + body


def test_learns_each_folder_and_moves_the_messages(rspamc):
    calls = rspamc() / 'commands'
    server = FakeServer(spam=[mail()], ham=[mail()], spam_reply=[mail()])

    assert trainer.run(server, 'INBOX/')
    assert calls.read_text().split() == ['learn_spam', 'learn_ham', 'learn_ham']
    assert server.count() == {'learned_spam': 1, 'learned_ham': 1, 'learned_spam_reply': 1}
    assert server.subscribed == ['INBOX/learned_spam', 'INBOX/learned_ham', 'INBOX/learned_spam_reply']


# 1.0.0 was the first version to pass these on unchanged. Before, the first three stopped the learning for good.
@pytest.mark.parametrize(
    'raw',
    [
        mail('undefined'),
        mail("x; charset*=us-ascii''ut%00f"),
        mail('utf-16', b'odd'),  # an even number of bytes in total
        mail('unicode_escape'),
        mail('cp037'),
        mail(body=bytes(range(256))),
        b'\r\n',
    ],
)
def test_passes_the_message_on_unchanged(rspamc, raw):
    stdin = rspamc() / 'stdin'
    server = FakeServer(spam=[raw])

    assert trainer.run(server, 'INBOX/')
    assert stdin.read_bytes() == raw
    assert server.count() == {'learned_spam': 1}


@pytest.mark.parametrize(
    'script',
    [
        'echo \'{"error":"<x@y> has been already learned as spam, ignore it"}\'',
        'echo "all learn conditions denied learning spam in default classifier"; exit 1',  # Rspamd 3.1
    ],
)
def test_declined_message_is_done_but_logged_as_warning(rspamc, caplog, script):
    rspamc(script)
    server = FakeServer(spam=[mail()])

    assert trainer.run(server, 'INBOX/')
    assert server.count() == {'learned_spam': 1}
    assert [r.levelname for r in caplog.records if r.levelno > logging.INFO] == ['WARNING']


def test_messages_stay_in_place_if_rspamd_is_down(rspamc, caplog):
    rspamc('echo "Connection failed: Connection refused"; exit 1')
    server = FakeServer(spam=[mail(), mail()], ham=[mail()])

    assert not trainer.run(server, 'INBOX/')
    assert server.count() == {'report_spam': 2, 'report_ham': 1}
    errors = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1  # one mail by cron, not one for each message
    assert '3 message(s) not learned' in errors[0]
    assert 'Connection refused' in errors[0]


def test_failed_message_does_not_stop_the_others(rspamc):
    stdin = rspamc()
    rspamc(f'if grep -q broken {stdin}/stdin; then exit 1; fi; {LEARNED}')
    server = FakeServer(spam=[mail(body=b'broken'), mail()])

    assert not trainer.run(server, 'INBOX/')
    assert server.count() == {'report_spam': 1, 'learned_spam': 1}


def test_rspamc_timeout(rspamc, monkeypatch):
    rspamc('exec sleep 10')
    run = trainer.subprocess.run
    monkeypatch.setattr(trainer.subprocess, 'run', lambda *args, **kwargs: run(*args, **{**kwargs, 'timeout': 0.2}))
    server = FakeServer(spam=[mail()])

    assert not trainer.run(server, 'INBOX/')
    assert server.count() == {'report_spam': 1}


def test_empty_and_too_large_messages_are_put_aside(rspamc, monkeypatch):
    rspamc()
    monkeypatch.setattr(trainer, 'MAX_SIZE', 200)
    server = FakeServer(spam=[b'', mail(body=b'x' * 200), mail()])

    assert trainer.run(server, 'INBOX/')
    assert server.count() == {'rspamc_error': 2, 'learned_spam': 1}


def test_skips_a_message_that_was_deleted_in_the_meantime(rspamc, monkeypatch):
    rspamc()
    server = FakeServer(spam=[mail()])
    monkeypatch.setattr(server, 'fetch', lambda uids, items: {})

    assert trainer.run(server, 'INBOX/')
    assert server.count() == {'report_spam': 1}
