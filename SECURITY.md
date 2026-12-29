# Security

## Report a problem privately

Please do not open a public issue for a security problem. Use [GitHub's private report form](https://github.com/a-sami-rajpoot-1419/dissentgate/security/advisories/new) instead. Only the maintainer and people they add can see it.

Tell us:

- what is wrong and what someone could do with it
- the steps to reproduce it, and the commit you used

Please leave out real personal data and working passwords or keys. If you found a leaked secret, say where it is, not what it is.

This is a small research project with one maintainer, so there is no promised reply time and no paid reward. Please give us a fair chance to fix the problem before you make it public.

## What is covered

The latest code on `main`. Older commits are not fixed.

The model service has no limit per visitor yet and is not online. That is a [known gap](docs/DEPLOYMENT.md#before-launch), not a new finding.
