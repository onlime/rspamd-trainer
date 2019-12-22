# rspamd-teacher

Grabs messages from a spam mailbox via IMAP and feeds them to Rspamd for spam/ham learning.

## Initial Setup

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

Manual installation:

```bash
$ git clone git@gitlab.onlime.ch:onlime/rspamd-teacher.git
$ cd rspamd-teacher
$ python3 -m venv venv
$ . venv/bin/activate
(venv) $ pip install -r requirements.txt
```

Deployement via Ansible (https://gitlab.onlime.ch/onlime/infra project):

```bash
$ git clone git@gitlab.onlime.ch:onlime/infra.git
$ cd infra
$ ansible-playbook plays/rspamd-teacher.yml
```

### Configure

Configuration is stored in `.env`. See `.conf.defaults` for default config options.
