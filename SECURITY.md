# Security

## Report a problem privately

Please do not open a public issue for a security problem. Use [GitHub's private report form](https://github.com/a-sami-rajpoot-1419/dissentgate/security/advisories/new) instead. Only the maintainer and people they add can see it.

Tell us:

- what is wrong and what someone could do with it
- the steps to reproduce it, and the commit you used

Please leave out real personal data and working passwords or keys. If you found a leaked secret, say where it is, not what it is.

This is a small research project with one maintainer, so there is no promised reply time and no paid reward. Please give us a fair chance to fix the problem before you make it public.

## What is covered

The latest code on `main` and the live site, https://dissentgate.vercel.app. Older commits are not fixed.

Each visitor may send 60 requests a minute to the demo. The limit is counted per region, which is [known](docs/DEPLOYMENT.md#what-the-free-plans-allow), not a new finding. Please do not test the live site with heavy traffic.
