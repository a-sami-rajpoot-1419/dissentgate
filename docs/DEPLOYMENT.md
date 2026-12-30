# Deployment

**Status, 29 December 2026: nothing is deployed.** The service and the website run on a laptop. The automatic pipeline is the next phase. Steps marked *planned* have not been built or tested.

## Where each part goes

| Part | Host | Status |
|---|---|---|
| Website, `web/` | Vercel | Planned |
| Model service, `Dockerfile` | Railway, with Render as the fallback | Planned. The container runs locally |
| Database | None | Nothing is stored |

## Settings

| Name | Needed by | Value |
|---|---|---|
| `DISSENTGATE_API_TOKEN` | Both | The same random secret, at least 32 characters |
| `DISSENTGATE_API_URL` | Website | Address of the model service |
| `SITE_URL` | Website, while it is built | The public address, such as `https://example.org`. Set it at launch only. Without it the site asks search engines to stay away and has no sitemap |
| `DISSENTGATE_FILES_DIR` | Service | Set inside the container already |
| `PORT` | Service | Set by the host. 8000 if missing |

Secrets go straight into each host's settings page. They never go into a file, a chat or a build log. Without them, the service does not start, and the website says that the model is not connected.

## Run it like production

[Try it](../README.md#try-it) in the README has the basic steps. Add these limits to come closer to a real host:

```bash
docker run --rm -d --read-only --memory 512m -p 127.0.0.1:8000:8000 -e DISSENTGATE_API_TOKEN dissentgate
```

| Measured on a laptop | |
|---|---|
| Image size | 277 MB |
| Memory after some use | 83 MB |
| User inside the container | 10001, not root |

## Release, *planned*

1. A pull request must pass every check before it can be merged.
2. After the merge, the pipeline builds once and waits for the owner's approval.
3. It releases the service first and asks `/health`.
4. It releases the website and tests the main pages and one judgement.
5. A failed check stops the release.

Deployment stays switched off until the owner turns it on.

## Go back, *planned*

Both hosts keep earlier releases, so going back means choosing the last good one. The service and the website can go back separately as long as the [API](API.md) has not changed between the two releases. This will be tried out before launch, and this page will say how it went.

The model is part of the service's image. Going back to an older image also brings back its model.

## Change the token

Set the new value on the service and on the website, then restart both. Between the two restarts the demo answers with an error, and the other pages keep working.

## Before launch

- [ ] Limit on requests per visitor
- [ ] Current free limits checked on the hosts' own pages
- [ ] Health check, test release and rollback tried
- [ ] Small load test
- [x] Legal pages approved by the owner, 30 December 2026
- [ ] No secret in the code sent to browsers
