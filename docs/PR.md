# Enforce `allowed_domains` before navigation requests leave the browser

**Target branch: `0.x`.** Partially addresses #5815. Related: #5293 (URL allowlisting), #5857 (similar
approach, see "Prior art"). Design note and rejected alternatives: `docs/DESIGN.md`.

## Problem

`allowed_domains`, `prohibited_domains` and `block_ip_addresses` are checked **after** Chrome has
sent the request. Measured against two local servers, with `allowed_domains=['localhost']`:

| How the browser reaches a disallowed URL | Request reached the disallowed server? | What happened |
|---|---|---|
| Agent `navigate` | yes | `ValueError` raised after the page had loaded |
| Link click / `window.location` in page script | yes | nothing: the tab stayed on the page |
| Allowed URL that `302`-redirects to it | yes | nothing: no error, and the tab stayed on the page |
| `window.open` popup | yes | the tab was closed afterwards |

So a page can make the agent send data to any host in a URL (`https://attacker/?d=<secret>`), and
the allow-list never stops it. There are three causes:

1. `bubus` runs handlers serially in registration order. `BrowserSession.on_NavigateToUrlEvent` is
   registered in `__init__`, before `SecurityWatchdog` attaches, so the navigation completes before
   the security handler runs.
2. Clicks, script navigation, redirects and popups never produce a `NavigateToUrlEvent`.
3. The redirect check in `on_NavigationCompleteEvent` compares `NavigationCompleteEvent.url`, which
   is the URL that was **requested**, not the one the tab ended on, so it always passes.

## What changed

- **`BrowserSession` intercepts top-level document requests in Chrome** (`Fetch.enable` on the
  browser-level client, `resourceType: 'Document'`, `requestStage: 'Request'`). Each paused request is
  checked with the existing `SecurityWatchdog._is_url_allowed` and then continued, or failed with
  `BlockedByClient`. The pattern-matching logic is unchanged, and none of it is duplicated.
- **The session owns the only `Fetch.requestPaused` handler.** `cdp-use`'s `EventRegistry` stores
  one callback per event, and every `CDPSession` shares the root client, so two registrations
  silently replace each other. `SecurityWatchdog` therefore supplies a decision function
  (`set_navigation_request_policy`) instead of registering its own listener. The proxy-auth code no
  longer registers its own "continue everything" handler, because the shared handler continues all
  requests it does not block.
- **Agent navigation is checked before any CDP command is sent.** This is also the only gate for
  URLs that never become network requests (`javascript:`, `chrome://`).
- **Agents are told the right thing.** A blocked redirect fails with `net::ERR_BLOCKED_BY_CLIENT`,
  which the `navigate` action reported as "site unavailable". The session now re-raises it as the
  existing `ValueError("Navigation to <url> blocked by security policy")`, naming the URL that was
  actually blocked.
- **New setting:** `BrowserProfile.intercept_navigation_requests: bool = True`. `False` restores the
  previous behaviour exactly.

Files: `browser_use/browser/session.py`, `browser_use/browser/watchdogs/security_watchdog.py`,
`browser_use/browser/profile.py`, plus tests and `docs/DESIGN.md`.

## How it was tested

`tests/ci/security/test_block_before_request.py` has 26 tests.

- **System tests (11), real headless Chrome.** There are two `pytest-httpserver` instances,
  `localhost` (allowed) and `127.0.0.1` (disallowed). The blocking tests assert that the disallowed
  server's request log is **empty**. They cover: agent navigation, a new tab, a link click, script
  navigation, a redirect, a popup, a policy check that raises (fails closed, no hang), and an
  **authenticated proxy** (a local proxy that answers `407` until it receives Basic credentials)
  with a URL policy. Regression tests check that an allowed page still loads an image and an iframe
  from the other host, that the opt-out restores the old behaviour, and that an earlier block on a
  tab does not relabel a later, unrelated failure.
- **Unit tests (15), no browser.** The new setting's default and opt-out, policy registration only
  when configured, the pre-check (including `javascript:` and `chrome://`), and the paused-request
  decision.

The new system tests fail on `main`. Every interception test logged the disallowed path, for example
`assert ['/redirected', '/favicon.ico'] == []`. I also checked that the proxy test is not vacuous:
removing the shared handler's registration makes it fail, with the page hanging until the navigation
timeout.

Reproduce:

```bash
uv sync --all-extras
uv run pytest -v tests/ci/security/test_block_before_request.py
uv run pytest tests/ci
uv run pre-commit run --all-files
```

## Prior art, and why this targets `0.x`

I found these after building the change (DESIGN.md, Revision 3):

- **`main` (1.0) already has this.** `Guard` in `browser_use/domains.py` uses the same browser-level
  `Document` interception, on its own CDP connection. 1.0 also removed the files changed here, so this
  PR is for the `0.x` line only, where #5815 is still open.
- **#5857** proposes a similar fix for 0.x. This PR differs in three ways. It enables interception
  once at browser level, which also catches tabs created with a URL already set, a case #5857 lists as
  a limitation. It leaves iframes alone. It adds an opt-out setting and a policy-specific error for the
  agent. #5857 covers more routes: landed-URL re-checks, history navigation and tab switching. If
  maintainers prefer #5857, the browser-level `Fetch.enable` from this PR would close its stated gap.
- **#5099:** the pre-check gates `javascript:` and `chrome://` for agent navigation. Comments on that
  issue report those were already rejected by `_is_url_allowed`'s hostname check, so this PR does not
  claim to fix it.

## Deliberately left out

- **Subresources and iframes are not filtered.** Only top-level documents (main frames and popups)
  are judged. Allowed pages load from CDNs and embed third-party frames, and filtering them would be
  an egress firewall, a different feature.
- **`NavigationCompleteEvent.url` still reports the requested URL.** It has many consumers.
  Interception makes the redirect case safe without depending on it.
- **`BrowserProfile` still silently accepts unknown keyword arguments.** That is how the opt-out
  "worked" before the field existed. It is worth fixing separately.
- **Docs:** the contributing guide says documentation lives in `browser-use/sdk`, so the new setting
  needs a docs PR there. It is not included here.

## Backward compatibility and risk

- No URL policy configured: no change. `Fetch` is not enabled, so there is no cost.
- Policy configured: a disallowed page now never loads, instead of loading and then being replaced
  with `about:blank`. Clicks and redirects that were silently allowed are now blocked. The error text
  for blocked agent navigation is unchanged.
- **New failure mode:** every paused document request waits on Python. Each one is resolved in a
  `finally`, and the policy failing blocks rather than hangs (tested). It is still a new dependency
  on the event loop staying responsive.
- If `Fetch.enable` fails (for example on a remote browser that refuses it), a warning is logged and
  the old after-the-fact checks still apply.

## Please look closely at

1. **The proxy-auth change in `_setup_proxy_auth()`.** I removed its `requestPaused` handler, which
   had no tests. With credentials set, `session_manager.py` enables `Fetch` on every tab with no
   patterns, so the shared handler now continues every subresource too. The new proxy test covers
   page loads through an authenticated proxy, but not every proxy setup (SOCKS, auth on HTTPS
   `CONNECT`).
2. **The browser-level `Fetch.enable` replacing proxy auth's browser-level configuration.** I keep
   `handleAuthRequests` on when credentials exist. Per-tab sessions still handle auth for
   subresources.
3. **`_is_top_level_frame`.** It relies on a main frame's `frameId` equalling its target id, and
   falls back to `Target.getTargets` for popups that are not tracked yet. Unknown frames are treated
   as top level (fail closed).
4. **After a blocked page-initiated navigation**, Chrome shows its own "blocked" error page but keeps
   the attempted URL as the tab URL, so the agent's state shows that URL next to Chrome's error text.
   I left the error page rather than navigating to `about:blank`, because it tells the agent what
   happened.
