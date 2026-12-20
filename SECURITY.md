# Security policy

Open BRX runs on a laptop and on players' phones at a laser tag field. It does not run a public service. The
security questions that matter most are these:

- Mission Control's operator token and the local network it listens on.
- The optional `cloudflared` tunnel that lets phones on mobile data reach Mission Control.
- The bug report zip (`./start.sh --report`), which must not leak names, addresses or tokens into a public issue.
- The phone app's Bluetooth link to the tagger, and the commands that Mission Control and `brx-mcp` send to it.

## Supported versions

Only the newest code on `main` and the newest phone app build on the
[download page](https://open-brx.iamrossi.workers.dev/download/) get fixes. Before you report a problem, update to
them and check that the problem is still there.

## Report a vulnerability

Do not put the details of a security problem in a public issue.

1. Go to the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability**. GitHub keeps the report private between you and the maintainer.
3. Say what the problem is, how to reproduce it, and what an attacker can do with it.

If the **Report a vulnerability** button is not there, open a public issue that asks for a private contact. Put no
detail of the problem in that issue.

We try to answer within 7 days. When a fix is ready, we publish it and credit you in the advisory, unless you ask us not
to.

## What is not a vulnerability

- A stock BRX tagger accepts commands from any Bluetooth client in range. That is how Battle Company built the
  tagger, and Open BRX does not change the stock firmware. Report it only if Open BRX makes it worse.
- An operator who starts Mission Control with `--no-auth` gives control to every device on the network. The flag
  prints a warning for that reason.
