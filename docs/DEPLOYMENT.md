# Deployment

**Status, 31 December 2026: live at [dissentgate.vercel.app](https://dissentgate.vercel.app).** The first release went through the pipeline below, with the owner's approval. Going back to an older version has been tried on Vercel and works.

## Where each part goes

| Part | Host | Status |
|---|---|---|
| Website, `web/` | Vercel, project `dissentgate` | Live |
| Model service, `service/` | Vercel, project `dissentgate-api` | Live |
| The same service as a container, `Dockerfile` | Nowhere. For trying it, for the checks and for moving to another host | Works |
| Database | None | Nothing is stored |

## Settings

| Name | Needed by | Value |
|---|---|---|
| `DISSENTGATE_API_TOKEN` | Both | The same random secret, at least 32 characters |
| `DISSENTGATE_API_URL` | Website | Address of the model service |
| `SITE_URL` | Website, while it is built | The public address, such as `https://example.org`. The release sets it. Without it the site asks search engines to stay away and has no sitemap |
| `SITE_COMMIT` | Website, while it is built | Set by the release. The footer shows it |
| `DISSENTGATE_FILES_DIR` | Service | Set already, by the container and by `service/app.py` |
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

Read on Vercel's own pages on 30 December 2026. Going over a limit pauses the feature, usually for up to 30 days. It does not cost money as long as the account stays on Hobby and buys nothing extra. The plan is for personal, non-commercial use.

| Page | Limit | What it means here |
|---|---|---|
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | 1,000,000 requests, 100 GB and 4 hours of processor time a month | Far more than a demo needs |
| [Vercel for Python](https://vercel.com/docs/functions/runtimes/python) | 500 MB for the packed service | Ours is 105 MB, and the checks refuse more than 150 MB |
| [Vercel rollback](https://vercel.com/docs/instant-rollback) | Only to the release just before | Going back must not depend on it |
| [Vercel firewall](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting) | One request limit per project, counted per region | Enough for the rule below |

## Release

1. A pull request must pass every check before it can be merged.
2. After the merge the checks run again on `main`. If they pass, the `release` workflow starts.
3. It accepts only a commit that is on `main` and passed the checks there, then **waits for the owner's approval**.
4. It builds both parts. If that fails, nothing has been released.
5. It releases the service and waits until `/health` names the new commit.
6. It releases the website and [tests it](../web/e2e/smoke.mts): the main pages, one judgement, one refusal and no secret in the browser code.

A failed step stops everything after it. The service goes first, so a new version of it must still answer the website that is already public.

The service's folder is put together by [`service/stage.sh`](../service/stage.sh): our code, the released model files with their fingerprints, and only the packages the live service needs. Every pull request builds it the same way, asks it 488 questions and compares the answers with the container's.

## Go back

Run the `release` workflow by hand and give it the last good commit. It takes the same path as any release: checks, approval, tests. This works for any commit released through it, however old, and also brings back the model that belongs to it. To stop all releases, set `RELEASE_ENABLED` to `false`.

**Rehearsed on a laptop, 30 December 2026:** version A was released, then B, then A again, with the service in its container. The tests passed each time, and they refused A while B was running.

**Tried on Vercel, 31 December 2026:** the version before the live one was released, then the live one again. Both passed the release tests.

## Set up once, done at launch

| Where | What |
|---|---|
| Vercel, project `dissentgate-api` | Framework FastAPI, no Git connection. Variable `DISSENTGATE_API_TOKEN` (marked as sensitive) |
| Vercel, project `dissentgate` | Root directory `web`, Node.js 24, no Git connection. Variables `DISSENTGATE_API_TOKEN` (the same, sensitive) and `DISSENTGATE_API_URL` |
| Vercel firewall, project `dissentgate` | One rule: addresses starting with `/api/`, at most 60 requests a minute per visitor, then answer 429 |
| Vercel firewall, project `dissentgate-api` | One rule: at most 600 requests a minute per caller, then answer 429. The website is the only real caller, so a lower limit would stop all visitors together |
| GitHub, environment `production`, secret | `VERCEL_TOKEN` |
| GitHub, environment `production`, variables | `SITE_URL`, `API_URL`, `VERCEL_ORG_ID`, `VERCEL_SITE_PROJECT_ID`, `VERCEL_API_PROJECT_ID` |
| GitHub, repository variable | `RELEASE_ENABLED` = `true`, last of all |

## Checked on the public site

By hand from one laptop, right after the first release on 30 December 2026.

| Check | Result |
|---|---|
| Browser tests, Chromium | 15 of 17 passed. The other two only fit a laptop: one expects a site hidden from search engines, one counts the public address as a stranger |
| Cookies, stored data, other sites contacted | None |
| 42 questions, beside the same service on a laptop | The same answers |
| 200 page views, ten at a time | All answered. Half within 0.54 seconds, the slowest 2.05 |
| 42 questions to the model, five at a time | Half within 0.65 seconds, the slowest 1.28 |
| Limit per visitor | 60 requests answered in a minute, then 429 |

## Change the token

Set the new value on the service and on the website, then release both again. Between the two the demo answers with an error, and the other pages keep working.

## Launch list

- [x] Limit on requests per visitor switched on
- [x] Current free limits checked on the hosts' own pages
- [x] Release tried on Vercel
- [x] Going back tried on Vercel, 31 December 2026
- [x] Small load test
- [x] Going back rehearsed on a laptop
- [x] Legal pages approved by the owner, 30 December 2026
- [x] New wording about hosting on the privacy page approved by the owner, 30 December 2026
- [x] No secret in the code sent to browsers. Every release tests this again
