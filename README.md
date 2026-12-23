# rspamd-trainer

Grabs messages from a spam mailbox via IMAP and feeds them to Rspamd for spam/ham learning (`rspamc learn_spam|learn_ham`).

Further explanation can be found in my blog post: **[pipo.blog: Automated Bayesian Spam/Ham Training with Rspamd](https://pipo.blog/articles/20210311-rspamd-trainer-bayes)**

## Requirements

- Python 3.13 or newer (Debian 13)
- `rspamc` on the same host, and an Rspamd controller on localhost that accepts it without a password (`secure_ip`)
- An IMAP server with a valid TLS certificate and support for `MOVE`, e.g. Dovecot

## Install

Install rspamd-trainer as root, but run it as its own user, as it processes mails from strangers:

```bash
$ git clone --branch v1.0.0 https://github.com/onlime/rspamd-trainer.git /opt/rspamd-trainer
$ cd /opt/rspamd-trainer
$ python3 -m venv venv
$ venv/bin/pip install .
$ useradd --system --home-dir /opt/rspamd-trainer --shell /usr/sbin/nologin rspamd-trainer
$ install -d -m 2750 -o rspamd-trainer -g adm log
$ install -m 640 -g rspamd-trainer .env.defaults .env
```

### Configure

Set the IMAP account in `.env`:

```ini
HOST=imap.example.com
USERNAME=spam@example.com
PASSWORD=xxxxxxxxxxxxxxxx
INBOXPREFIX=INBOX/
```

`.env` is read from the current directory. The settings can also be passed as environment variables, but `.env` wins.

### Set up the mail account for learning

Create the account with these folders:

- `INBOX/report_spam`: learned as spam
- `INBOX/report_ham`: learned as ham
- `INBOX/report_spam_reply`: spam that a user replied to or forwarded, learned as ham

### Cronjob

Run it every 5 minutes, e.g. in `/etc/cron.d/rspamd-trainer`:

```
MAILTO=root
*/5 * * * * rspamd-trainer cd /opt/rspamd-trainer && venv/bin/rspamd-trainer
```

## Usage

rspamd-trainer passes each message in the `report_*` folders to `rspamc` and then moves it to the matching `learned_*` folder, which it creates if needed. Delete old messages there from time to time, e.g. with `doveadm expunge`.

- **Rspamd declines to learn a message**, e.g. because it has already learned it or is already 95 % sure of the result: the message is moved to `learned_*` as well, with a warning in the log.
- **Rspamd doesn't answer:** the messages stay where they are for the next run.
- **Empty messages and those above 50 MB** are moved to `INBOX/rspamc_error`.

Everything is logged to `log/application.log`. Errors also go to stderr, so cron sends them by mail to `MAILTO`.

### Upgrade from earlier versions

There were no releases before v1.0.0, and the project was on GitLab. In your existing checkout:

```bash
$ git remote set-url origin https://github.com/onlime/rspamd-trainer.git
$ git fetch --tags && git checkout v1.0.0
$ rm -rf venv && python3 -m venv venv
$ venv/bin/pip install .
```

Then create the user and the `log` directory as above, give the user access to the existing files, and replace the cronjob:

```bash
$ chown rspamd-trainer:adm log/*
$ chgrp rspamd-trainer .env && chmod 640 .env
```

The [changelog](CHANGELOG.md) lists all changes.

## Dovecot / IMAPSieve

Users can train Rspamd by moving mails into and out of their `Spam` folder. This example is for Dovecot 2.4 with the namespace prefix `INBOX/`. For background and the configuration for Dovecot 2.3, see [Rspamd: Getting feedback from users with IMAPSieve](https://rspamd.com/doc/tutorials/feedback_from_users_with_IMAPSieve.html).

- A mail moved to `Spam` is copied to `report_spam`.
- A mail moved from `Spam` to another folder is copied to `report_ham`.
- If a user replies to or forwards a mail in `Spam`, it's copied to `report_spam_reply`.

Dovecot configuration:

```
namespace inbox {
  mailbox Spam {
    # From elsewhere to Spam, or flag changed in Spam
    sieve_script learn-spam {
      type = before
      cause = copy append flag
      path = /etc/dovecot/sieve/learn-spam.sieve
    }
  }

  # From Spam to elsewhere. Unlike above, the name needs the prefix of the namespace here.
  imapsieve_from INBOX/Spam {
    sieve_script learn-ham {
      type = before
      cause = copy
      path = /etc/dovecot/sieve/learn-ham.sieve
    }
  }
}

protocol imap {
  mail_plugins {
    imap_sieve = yes
  }
}

sieve_plugins {
  sieve_imapsieve = yes  # needed by sievec
  sieve_extprograms = yes
}

# Only for the global scripts above. Never enable this in sieve_extensions, as any user could then run
# the programs in sieve_pipe_bin_dir from a personal script.
sieve_global_extensions {
  vnd.dovecot.pipe = yes
}
sieve_pipe_bin_dir = /usr/local/lib/dovecot-pipe
```

`/etc/dovecot/sieve/learn-spam.sieve`:

```sieve
require ["vnd.dovecot.pipe", "copy", "imapsieve", "environment", "imap4flags"];

# Moved or copied to Spam
if environment :is "imap.cause" ["COPY", "APPEND"] {
    pipe :copy "dovecot-lda" ["-d", "spam@example.com", "-m", "INBOX/report_spam"];
}
# Replied to or forwarded from Spam, so it was ham
elsif anyof (allof (hasflag "\\Answered", environment :contains "imap.changedflags" "\\Answered"),
             allof (hasflag "$Forwarded", environment :contains "imap.changedflags" "$Forwarded")) {
    pipe :copy "dovecot-lda" ["-d", "spam@example.com", "-m", "INBOX/report_spam_reply"];
}
```

`/etc/dovecot/sieve/learn-ham.sieve`:

```sieve
require ["vnd.dovecot.pipe", "copy", "imapsieve", "environment"];

# Deleting a mail from Spam doesn't make it ham
if environment :is "imap.mailbox" ["INBOX/Trash", "INBOX/Deleted Items"] {
    stop;
}
pipe :copy "dovecot-lda" ["-d", "spam@example.com", "-m", "INBOX/report_ham"];
```

Make `dovecot-lda` available to the scripts, and compile them:

```bash
$ mkdir -p /usr/local/lib/dovecot-pipe
$ ln -s /usr/lib/dovecot/dovecot-lda /usr/local/lib/dovecot-pipe/
$ sievec /etc/dovecot/sieve/learn-spam.sieve
$ sievec /etc/dovecot/sieve/learn-ham.sieve
```

## Development

```bash
$ python3 -m venv venv
$ . venv/bin/activate
(venv) $ pip install --group dev -e .
(venv) $ ruff format . && ruff check . && pytest
```

## About rspamd-trainer

The project is hosted on [GitHub](https://github.com/onlime/rspamd-trainer). Please use the [issue tracker](https://github.com/onlime/rspamd-trainer/issues) if you find bugs, but report vulnerabilities [privately](SECURITY.md).

rspamd-trainer was written by Philip Iezzi for [Onlime GmbH](https://www.onlime.ch).
