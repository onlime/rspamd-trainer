# CHANGELOG

## [v1.0.0](https://github.com/onlime/rspamd-trainer/releases/tag/v1.0.0) (2026-12-23)

The first release, now on GitHub. See "Upgrade from earlier versions" in the [README](README.md): the cronjob must be changed.

**Security:**

- A single mail could block the learning. Messages were decoded with the charset from their `Content-Type`, so the sender chose the Python codec. Some of them (e.g. `charset=undefined`) stopped rspamd-trainer with an error on every run, and nothing behind that message was learned any more. With others (e.g. `charset=unicode_escape`), `rspamc` got a changed message and didn't learn it. Messages are now passed on to `rspamc` unchanged.
- Line breaks and control characters in mail headers are escaped in the log. They could be used to fake log entries or to send control codes to a terminal.
- IMAPClient 4.3, which rejects NUL, CR and LF in IMAP commands. rspamd-trainer itself was not affected.
- The README recommends a dedicated user instead of root. New log files are no longer readable by everyone.

**Changed:**

- Requires Python 3.13 or newer
- rspamd-trainer is now a Python package with the command `rspamd-trainer`, which replaces `run.py`. It can be built with the usual tools ([issue 8](https://gitlab.com/onlime/rspamd-trainer/-/issues/8) and [merge request 2](https://gitlab.com/onlime/rspamd-trainer/-/merge_requests/2) on GitLab).
- Messages stay in their `report_*` folder and are tried again on the next run if Rspamd or its Redis doesn't answer. They were moved to `rspamc_error` before, which is now only used for empty messages and those above 50 MB. `decoding_error` is no longer used.
- A message that Rspamd declines to learn is logged as a warning. `rspamc` exits with 0 in this case, so it looked like it had been learned.
- `.env` is only read from the current directory, and its values win over environment variables of the same name. `${...}` in a value is no longer replaced.
- `INBOXPREFIX` is `INBOX/` by default.
- `rspamc` is searched in the `PATH` instead of `/usr/bin` only.
- The output of `rspamc` is logged on a single line. `log/extended.log` is gone, it had the same content as `log/application.log`.

**Fixed:**

- Messages are fetched one by one. All messages of a folder were loaded into memory at once.
- Only one run at a time, and timeouts for the IMAP connection and for `rspamc`
