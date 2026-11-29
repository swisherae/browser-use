# AI Use Log: Assignment 2

**Tool:** Claude Code (Anthropic's coding assistant) in VS Code, running the Claude Sonnet 5 and Claude Opus 5 models.
**When:** September 2026, over several sessions ending September 11.

## What the AI did, by part

| Part | What I asked for | What the AI did |
|---|---|---|
| 1. Outcome analysis | Map the 17 course outcomes to real evidence in the codebase | Searched the repository and cited files, classes and functions for each outcome. Ranked the strongest and weakest fits. Explained the event bus and `SecurityWatchdog` in plain language, and reviewed my own summary of the event flow. |
| Getting it to run | Help running the example agent | Diagnosed each failure (`403`, missing key, `402`, `503`/`429`, `404`), edited `examples/getting_started/01_basic_search.py`, tested which Gemini models respond, and ran the agent to confirm the fixes. |
| 2. Analysis and design | Two paragraphs using my project | Drafted them from the errors in my own runs, and checked every line of code they cite. |
| 3. Domain model | Which concepts to use | Proposed 8 conceptual classes with associations and multiplicities, and wrote the Mermaid source in `docs/domain-model.md`. |
| 4. Representational gap | Trace three concepts into the code | Found where Step, AI Model and Task live in the code and wrote the comparison table. |
| 5. Iteration | Which UP phase, and what one iteration looks like | Pulled evidence from the git history, release tags and GitHub's API (issue #5598, PR #5599) and drafted two paragraphs. |
| 6. Presentation | Prepare the live demo | Tested a demo task, recorded a backup GIF (`docs/demo-backup.gif`, kept local), and listed the code to have open. |
| Build notes | Record all the changes | Wrote `docs/build-notes.md`. |

## What I did myself

- Created the API keys (Google AI Studio, DeepSeek, browser-use Cloud) and put them in `.env`. The keys were never shared or committed, and the AI ran test tasks with my Google key.
- Ran the example scripts myself and brought the error output back to the AI.
- Chose my two best fits (outcomes 7 and 17) and two worst fits (14 and 15), and wrote the Project Outcome Analysis wiki page in my own words.
- Wrote my own explanation of how events move between the layers, which the AI then corrected.
- Created the wiki home page, the `docs/` folder and the `Build_notes` branch.

## Mistakes the AI made, and how they were caught

- It named a class `DOMElementNode` in the outcome analysis. That class doesn't exist; the real one is `EnhancedDOMTreeNode` (`browser_use/dom/views.py:375`). The AI caught this while checking the code for Part 4.
- It said CI blocks a merge when tests fail. It later checked and could only confirm that the test and lint workflows run on every pull request (`.github/workflows/test.yaml`, `lint.yml`). Whether a failure blocks merging is a GitHub setting that isn't visible in the repository.
- It switched the example to `ChatDeepSeek` without checking whether that class reads its key from the environment. It doesn't, which caused the misleading `OPENAI_API_KEY` error.
- It first picked the `gemini-flash-latest` model, which failed with `503` and `429` on the free tier. It chose new models after testing each one directly.

## Files the AI created or changed

- Changed: `examples/getting_started/01_basic_search.py` (the full diff is in `docs/build-notes.md`)
- Created: `docs/domain-model.md`, `docs/build-notes.md`, `docs/ai-use-log.md`
- Created, kept local only (gitignored): `docs/demo-backup.gif`

---

# AI Use Log: Final Project, Part 1 (Code Complete)

**Tool:** Claude Code (Anthropic's coding assistant) in VS Code, running Claude Opus 5.5.
**When:** November 22–29, 2026.
**Feature:** enforce `allowed_domains` before navigation requests leave the browser (branch `5099-block-disallowed-navigation-before-request`).

## What the AI did, by part

| Part | What I asked for | What the AI did |
|---|---|---|
| Choosing a feature | Options I could implement | Read the upstream issue tracker and my security analysis, checked that each candidate was not already implemented, and proposed five options against the five scope tests. I chose option 1 |
| 1. Design | The design note | Measured the current behaviour with throwaway scripts against two local servers. Found that blocked requests reach the server on agent navigation, clicks, redirects and popups, and that the redirect check compares the wrong URL. Wrote `docs/DESIGN.md` |
| Assumptions | Verify before building | Tested four assumptions in Chrome. One was false (only one `Fetch.requestPaused` handler can exist), and it was recorded as Revision 1 instead of edited out |
| 2. Build | Red, then green | Wrote the system tests first (9 failed against the unchanged code), then the feature in `session.py`, `security_watchdog.py` and `profile.py`. 26 tests in total (11 with real Chrome, 15 unit tests), including an authenticated-proxy test. Deliberately broke the code twice to prove the tests can fail |
| 3. Project rules | Follow the contributing guide | Read the guide I linked, matched upstream's branch and commit conventions, and ran every pre-commit hook's tool at its pinned version, because pre-commit needs Python 3.11 and I have 3.12 |
| 4–5. Clean-up and self-review | Read the diff | Found and fixed a bug in its own code, moved logging into `_log_` methods, and reported 17 pre-existing pyright errors without touching those files |
| 6. PR description | `docs/PR.md` | Wrote it for an upstream reviewer, including four places it wants a close look |
| Prior art | Is there an issue for this? | Found that #5815 already reported the problem, that PR #5857 takes a similar approach, and that upstream's 1.0 rewrite ships an equivalent `Guard`. Recorded all three honestly as DESIGN.md Revision 3, and retargeted the change to the 0.x line |
| 7. Demo | How to present it | Wrote a timed five-minute script and a local Chrome demo script (kept out of the repository) |
| Environment and repository | Get the tests running; sync my fork | Found that my `.venv` lacked optional extras, installed `uv` for my user (my choice of method), synced, and stopped an orphaned test process. Later resolved the merge conflicts when I merged upstream 1.0 into a branch, fast-forwarded my `main`, and removed leftover cache folders |

## What I did myself

- Chose the feature (option 1) out of the five offered, and decided to keep it after learning that upstream's 1.0 already has an equivalent.
- Provided the assignment brief and the link to the contributing guide.
- Approved the branch name and each commit before it was made, and decided when to push.
- Merged my course-notes branch into `main` on GitHub (PR #2), and started the upstream merge on a separate branch.
- Chose to install `uv` with `pip --user` rather than the remote installer script, and decided when to pause environment work.

## Mistakes the AI made, and how they were caught

- **Its first design was wrong.** It planned for `SecurityWatchdog` to register its own CDP listener, as five other watchdogs do. Reading `cdp-use` showed that a second registration silently replaces the first. It was caught by testing the assumption before building on it (Revision 1).
- **It missed a design alternative.** A separate CDP connection, which upstream's 1.0 `Guard` uses, would have avoided the single-handler conflict and left the untested proxy code alone. It was found only after building, while researching prior art (Revision 3).
- **Two of its test assertions were wrong.** One checked the tab's URL, which Chrome keeps on its error page even when nothing was loaded. The other forgot Chrome's favicon request. It was caught when tests failed even though the blocked server had received nothing.
- **It introduced a bug in its own code.** A record of blocked requests was not always cleared, so a refused connection could be reported as "blocked by security policy". It was caught in self-review and proven with a test that fails without the fix.
- **It overstated the link to #5099** in the first PR description and commit message. #5815 was the right issue. Corrected in the docs; the commit message was left as is to avoid a force push.
- **Its first full test run tested nothing.** pytest stopped at an import error caused by my environment. It reported "1 error, 0 tests" rather than a pass.
- **It nearly rebased onto the wrong base.** It planned to rebase onto `origin/main` after `main` had moved to upstream 1.0. It caught this before running the command and used the 0.x base instead.

## Files the AI created or changed

- Changed: `browser_use/browser/session.py`, `browser_use/browser/watchdogs/security_watchdog.py`, `browser_use/browser/profile.py`
- Created: `tests/ci/security/test_block_before_request.py`, `docs/DESIGN.md`, `docs/PR.md`
- Local only (gitignored, never committed): `tmp/demo_block_before_request.py`, plus throwaway experiment scripts outside the repository
