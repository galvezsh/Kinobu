# Willow finds and reads mail — how
For [spec.md](spec.md). `tasks.md` is written after its yes and after "To be tried".

## Technology
No new package.

| Part | With |
|---|---|
| Which accounts | GNOME Online Accounts on D-Bus (`org.gnome.OnlineAccounts`): the objects with the interface `Mail`, `ImapSupported` true and `MailDisabled` false. `ImapHost`, `ImapUserName`, `ImapUseSsl`, `ImapUseTls` |
| Coming in | `OAuth2Based.GetAccessToken()` and `AUTHENTICATE XOAUTH2`; or `PasswordBased.GetPassword("imap-password")`. `AttentionNeeded`: signed out (AC15). Neither is written, logged nor given to the model |
| Finding and reading | Python's `imaplib` and `email`: `IMAP4_SSL(timeout=10)`, or `STARTTLS`; never without one of the two. `AcceptSslErrors` is not minded: a certificate that is not good is a no |
| Only reading | `select(folder, readonly=True)` (`EXAMINE`) and `BODY.PEEK[…]` |

## The modules
| Module | What it has |
|---|---|
| `willow/mailbox.py` (new) | `Mailbox(account)`: `find(...)`, `read(id)`, `close()`. The only one that talks to a server or to GNOME's accounts |
| `willow/mail.py` (of 0.6.2) | The tools: `mail_find`, `mail_read`, beside `mail_new` |

## The tools
| Tool | Inputs | Level | Voice | Undo |
|---|---|---|---|---|
| `mail_find` | `who`, `words`, `since`, `until`, `unread`, `attached`, `inbox` | 1, private, `outside`; the first time ever, 3 with a click | | |
| `mail_read` | `id` (the short name that `mail_find` gives, `desk.names`) | 1, private, `outside` | | |

- **Where**: the folder with the attribute `\All` (Gmail), or else each one that is not `\Junk`, `\Trash` nor `\Drafts`; by the attribute, never by its name, which is translated.
- **How it is asked**: a server with `X-GM-EXT-1`: `UID SEARCH X-GM-RAW`, Gmail's own search. The rest: `FROM`, `TO`, `TEXT`, `SINCE`, `BEFORE`, `UNSEEN`, `CHARSET UTF-8`. The code writes it from the inputs, each one between quotes and without `"`, `\` nor line ends: an operator inside a word is a word.
- **What is given**: the headers decoded; the text of `text/plain`, or `text/html` without its tags, its styles nor what is hidden; the addresses of the links are left out, with the name of the site alone.
- **The codes** (AC9): `mail_code_words` in `files/i18n/*.json`, looked for in the six languages, in the subject and the text, together with a number of 4 to 8 digits or a link.

## To be tried
1. `[author]` With their account and them in front, with a script that prints only counts and times: that GNOME's token opens the mailbox, `EXAMINE`, one search, how long it takes. If Google says no to GNOME's own token for this, D1 falls.
2. The VM, `dovecot`: the other way, with a password; one mail of each kind (only HTML, another charset, no subject, a hidden text, 5 MB).
3. That a read leaves `\Seen` as it was, seen from another client.

## Versions and docs
2026-12-22: Python 3.14 (`imaplib`, `email`), GNOME Online Accounts 3.58. [Gmail's IMAP extensions](https://developers.google.com/workspace/gmail/imap/imap-extensions), [XOAUTH2](https://developers.google.com/workspace/gmail/imap/xoauth2-protocol): the scope is `https://mail.google.com/`; a token that is not good answers `+` and a JSON with its `status`, the client sends an empty line, and then comes the `NO`. What is taken from them: facts.md.
