# Deployment

**Status, 30 December 2026: nothing is deployed.** The release pipeline is written and switched off. Its parts were rehearsed on a laptop, as told below. It has not yet run against the real hosts.

## Where each part goes

| Part | Host | Status |
|---|---|---|
| Website, `web/` | Vercel | Ready, not released |
| Model service, `Dockerfile` | Railway, with Render as the fallback | Ready, not released |
| Database | None | Nothing is stored |

## Settings

| Name | Needed by | Value |
|---|---|---|
| `DISSENTGATE_API_TOKEN` | Both | The same random secret, at least 32 characters |
| `DISSENTGATE_API_URL` | Website | Address of the model service |
| `SITE_URL` | Website, while it is built | The public address, such as `https://example.org`. Set it at launch only. Without it the site asks search engines to stay away and has no sitemap |
| `SITE_COMMIT` | Website, while it is built | Set by the release. The footer shows it |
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

## What the free plans allow

Read on the hosts' own pages on 30 December 2026. Check again before launch.

| Host | Limit | What it means here |
|---|---|---|
| [Railway Free](https://docs.railway.com/pricing/plans) | 0.5 GB memory, 1 processor and $5 of use a month | The service used 66 MB in the rehearsal. It should sleep when nobody uses it |
| Railway Free | Old images are kept for 24 hours | Going back must not depend on them |
| [Railway sleep](https://docs.railway.com/deployments/serverless) | The first request after a sleep may fail with a 502 | The website waits two seconds and asks once more |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | 1,000,000 requests and 100 GB a month | Far more than a demo needs |
| [Vercel rollback](https://vercel.com/docs/instant-rollback) | Only to the release just before | Going back must not depend on it |
| [Vercel firewall](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) | One request limit per project, counted per region | Enough for the rule below |

## Release

1. A pull request must pass every check before it can be merged.
2. After the merge the checks run again on `main`. If they pass, the `release` workflow starts.
3. It accepts only a commit that is on `main` and passed the checks there, then **waits for the owner's approval**.
4. It builds the website. If that fails, nothing has been released.
5. It releases the service and waits until `/health` names the new commit.
6. It releases the website and [tests it](../web/e2e/smoke.mts): the main pages, one judgement, one refusal and no secret in the browser code.

A failed step stops everything after it. The service goes first, so a new version of it must still answer the website that is already public.

Railway builds the container itself, from the same commit and the same pinned files that the checks built and scanned. It is not the identical image.

## Go back

Run the `release` workflow by hand and give it the last good commit. It takes the same path as any release: checks, approval, tests. This works for any commit released through it, however old, and also brings back the model that belongs to it. To stop all releases, set `RELEASE_ENABLED` to `false`.

**Rehearsed on a laptop, 30 December 2026:** version A was released, then B, then A again, with the container limited to 512 MB and one processor. The tests passed each time, and they refused A while B was running. **Not tried yet:** the same on Railway and Vercel.

## Set up once, at launch

| Where | What |
|---|---|
| Railway, service `dissentgate-api` | Variable `DISSENTGATE_API_TOKEN`. Health check path `/health`. Serverless on. A public address |
| Vercel, project `dissentgate` | Root directory `web`, Node.js 24, no Git connection. Variables `DISSENTGATE_API_TOKEN` (marked as sensitive) and `DISSENTGATE_API_URL` |
| Vercel firewall | One rule: addresses starting with `/api/`, at most 60 requests a minute per visitor, then answer 429 |
| GitHub, environment `production`, secrets | `VERCEL_TOKEN`, and `RAILWAY_TOKEN` made for this project only |
| GitHub, environment `production`, variables | `SITE_URL`, `API_URL`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` |
| GitHub, repository variable | `RELEASE_ENABLED` = `true`, last of all |

Railway's settings live on its settings page, because it [stops reading settings files](https://docs.railway.com/config-as-code/reference) on 1 January 2027.

## Change the token

Set the new value on the service and on the website, then restart both. Between the two restarts the demo answers with an error, and the other pages keep working.

## Before launch

- [ ] Limit on requests per visitor switched on
- [x] Current free limits checked on the hosts' own pages
- [ ] Release and going back tried on the real hosts
- [ ] Small load test
- [x] Going back rehearsed on a laptop
- [x] Legal pages approved by the owner, 30 December 2026
- [x] No secret in the code sent to browsers. Every release tests this again
