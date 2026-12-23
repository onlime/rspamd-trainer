import fcntl
import logging
import os
import stat

import pytest

from rspamd_trainer import cli


@pytest.fixture(autouse=True)
def run_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr('sys.argv', ['rspamd-trainer'])
    for name in ('HOST', 'USERNAME', 'PASSWORD', 'INBOXPREFIX'):
        monkeypatch.delenv(name, raising=False)
    level, umask = logging.getLogger().level, os.umask(0o022)
    yield tmp_path
    logging.getLogger().setLevel(level)
    os.umask(umask)


@pytest.fixture
def main(monkeypatch):
    def run():
        # basicConfig() does nothing if there are handlers, and pytest has added its own
        monkeypatch.setattr(logging.getLogger(), 'handlers', [])
        return cli.main()

    return run


def write_env(password='secret'):
    with open('.env', 'w') as f:
        f.write(f'HOST=imap.example.com\nUSERNAME=spam@example.com\nPASSWORD={password}\n')


def test_config_from_env_file_wins_over_the_environment(monkeypatch):
    monkeypatch.setenv('HOST', 'workstation')
    write_env('a${HOST}b')
    config = cli.load_config()

    assert config['HOST'] == 'imap.example.com'
    assert config['PASSWORD'] == 'a${HOST}b'
    assert config['INBOXPREFIX'] == 'INBOX/'


def test_config_from_the_environment(monkeypatch):
    for name in ('HOST', 'USERNAME', 'PASSWORD'):
        monkeypatch.setenv(name, name.lower())
    monkeypatch.setenv('INBOXPREFIX', '')

    assert cli.load_config()['PASSWORD'] == 'password'
    assert cli.load_config()['INBOXPREFIX'] == ''


def test_missing_config(main):
    with pytest.raises(SystemExit, match='HOST, USERNAME, PASSWORD'):
        main()


@pytest.mark.parametrize('ok, exit_code', [(True, 0), (False, 1)])
def test_logs_in_and_runs(main, monkeypatch, ok, exit_code):
    write_env()
    calls = []

    class FakeClient:
        def __init__(self, host, timeout):
            calls.append((host, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def login(self, *args):
            calls.append(args)

    monkeypatch.setattr(cli, 'IMAPClient', FakeClient)
    monkeypatch.setattr(cli.trainer, 'run', lambda server, prefix: calls.append(prefix) or ok)

    assert main() == exit_code
    assert calls == [('imap.example.com', 60), ('spam@example.com', 'secret'), 'INBOX/']


def test_connection_error_is_logged_and_sent_to_stderr(main, monkeypatch, capsys, run_dir):
    write_env()

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError('refused')

    monkeypatch.setattr(cli, 'IMAPClient', refuse)

    assert main() == 1
    assert capsys.readouterr().err == 'ConnectionRefusedError: refused\n'
    log_file = run_dir / 'log/application.log'
    assert 'ConnectionRefusedError: refused' in log_file.read_text()
    assert stat.S_IMODE(log_file.stat().st_mode) == 0o640


def test_does_nothing_while_another_run_is_active(main, monkeypatch, run_dir):
    write_env()
    monkeypatch.setattr(cli, 'IMAPClient', lambda *args, **kwargs: pytest.fail('connected'))
    (run_dir / 'log').mkdir()
    lock = os.open('log', os.O_RDONLY)
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        assert main() == 0
    finally:
        os.close(lock)
    assert 'still active' in (run_dir / 'log/application.log').read_text()


def test_log_lines_cannot_be_forged():
    record = logging.LogRecord('x', logging.INFO, '', 0, 'From:%s', ('a\r\n\x1b[2J\u2028é \ud800',), None)

    assert cli.Formatter().format(record) == r'From:a\r\n\x1b[2J\u2028é \ud800'
