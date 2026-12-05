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

---

# AI Use Log: Final Project, Part 2 (Software Architecture Document)

**Tool:** Claude Code (Anthropic's coding assistant) in VS Code, running Claude Opus 5.5.
**When:** December 4, 2026, one session.
**Deliverable:** `docs/SAD.md` and the diagram sources in `docs/diagrams/`.

## What the AI did, by part

| Part | What I asked for | What the AI did |
|---|---|---|
| Inventory | (I sent only the assignment brief) | Read every coursework document in `docs/`, the history of `Build_notes`, and the fork's wiki (cloned read-only into a scratch folder), to see what the SAD could be built from |
| Checking the record | | Found that the A7 "before" and "after" coverage reports were both generated after all A7 commits and have identical totals; that the Week 12 activity and state diagrams were never committed; and that the use case diagram existed only as an image |
| Re-measuring | | Recounted cross-package imports, watchdogs and provider packages at the baseline, and found three errors in my A3 and A8 documents (an upward import from `tools` to `agent`, 14 watchdogs not 15, 16 provider packages not 14) |
| Feature coverage | | Ran `tests/ci/security` with coverage in a temporary environment (`uv run --with pytest-cov`; the project's environment was not changed): 136 passed. Extracted the feature's own lines: 75 of 83 statements executed, and listed the 8 that were not |
| New defect | | Tested whether the URL policy handles non-ASCII host names, first in Python and then in headless Chrome against the reserved `.test` domain. Found T4: an allowed `bücher.test` is blocked (introduced by my feature) and a prohibited one is reachable (pre-existing) |
| Global and Cultural Impact | | Collected evidence from the repository: commit timezone offsets, the encoding-fix history (#4673, #3090, #4818 and others), the CI platforms, the default-on telemetry and what it sends, the US keyboard table, and a count of file opens with no encoding using the project's pinned ruff |
| Writing | The SAD | Wrote `docs/SAD.md` (12 sections, 5 ADRs, 20 diagrams), the four new activity and state diagrams, and `docs/diagrams/extract_diagrams.py` |
| Diagrams | | Installed the Mermaid renderer in a scratch folder (npm, driving my installed Chrome), rendered all 20 diagrams to SVG to prove each one parses, and inspected the riskiest ones as images |
| Resume | Integrate this course into my resume | Pointed out that my existing entry was labelled "Documentation" and said "project wiki" when it is my fork's wiki. Drafted a replacement entry and five bullets, with the commit or file behind each number. The resume itself was only in the chat; nothing was saved or committed |
| PDF and evidence page | | Printed the SAD to PDF with my installed Chrome (46 pages). Drafted the wiki evidence page, rechecking every number against my own output first (for example, pytest collects 26 tests from 22 test functions) |

## What I did myself

- Sent the assignment brief and my current resume, and told the AI to write the SAD.
- Asked the AI what the uncommitted changes were before committing, then approved the commit and push.
- Did not rewrite the SAD. §12 is the AI's draft, built from my earlier AI logs, and says so.

## Mistakes the AI made, and how they were caught

- **It started a long research pass without saying what it was doing.** I had sent only the brief, and had to ask what it was doing. It then stated its plan and asked before writing anything.
- **It miscounted upward imports at first.** Its filter for test files did not work, so it reported `llm` importing `agent` three times. Caught by listing every import with its file and indentation: those were all tests or `TYPE_CHECKING` blocks.
- **Four factual errors in the first draft**, caught by checking each claim against the code before finishing: a `finally` cited on the wrong line, a timezone count given as 0 that was 4, a ruff rule said to need one setting when it needs two, and an imprecise reason for the order of proxy authentication and interception.
- **A diagram rendered wrong.** Mermaid drew `__call__` as a bold "call". Caught by looking at the rendered image, not just checking that it parsed.
- **Four bullets printed as headings in the PDF.** Each started with an issue number such as `#5815`, which the PDF renderer reads as a heading (GitHub does not). Caught by reading the PDF pages; each now starts with "Issue".
- **Its own tooling failed three times:** a shell heredoc dropped a backslash, a diagnostic script crashed printing `ü` to the Windows console (the same encoding problem the SAD describes), and an assertion in the extraction script counted a marker quoted in the text. Each failed loudly and was fixed before anything was written to the repository.

## Files the AI created or changed

- Created: `docs/SAD.md`, `docs/diagrams/*.mmd` (20), `docs/diagrams/*.svg` (20), `docs/diagrams/extract_diagrams.py`
- Changed: `docs/ai-use-log.md` (brought in the Part 1 entry from `Build_notes`, and added this entry)
- Local only (`tmp/`, gitignored): `tmp/SAD.pdf` for OAKS, and `tmp/wiki-Resume-Evidence.md` for me to paste into the wiki
- Local only (scratch folder, never committed): the non-ASCII host and coverage scripts, the coverage report, the PDF build script, the Mermaid renderer install, and the wiki clone
