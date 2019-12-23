# rspamd-trainer

Grabs messages from a spam mailbox via IMAP and feeds them to Rspamd for spam/ham learning.

## Development

### Initialize environment

Create venv:

```bash
$ python3 -m venv venv
$ . venv/bin/activate
(venv) $ pip install imapclient
(venv) $ pip install python-dotenv
(venv) $ pip freeze > requirements.txt
```

## Install

### Install rspamd-trainer

Manual installation:

```bash
$ git clone git@gitlab.onlime.ch:onlime/rspamd-trainer.git
$ cd rspamd-trainer
$ python3 -m venv venv
$ . venv/bin/activate
(venv) $ pip install -r requirements.txt
```

Deployement via Ansible (https://gitlab.onlime.ch/onlime/infra project):

```bash
$ ansible-playbook site.yml -l PrimaryMx -t rspamd-trainer
```

### Configure

Configuration is stored in `.env`. See `.env.defaults` for default config options.

### Setup spam learning mailaccount

Create the mailaccount for spam learning, e.g. spam@example.com (put credentials in `.env`) with at least the following folders:

- `INBOX/report_spam`
- `INBOX/report_ham`
- `INBOX/report_spam_reply`

The `INBOX/learned_*` folders will be created by rspamd-trainer upon first moved emails, if they don't exist.