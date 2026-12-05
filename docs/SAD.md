# Software Architecture Document: browser-use 0.x

| | |
|---|---|
| Project | browser-use, an open-source Python library that lets AI agents control a real browser ([upstream](https://github.com/browser-use/browser-use)) |
| Fork | [github.com/swisherae/browser-use](https://github.com/swisherae/browser-use) |
| Author | Aden Swisher |
| Course | CSCI 360: Software Architecture, Security, and Testing, Fall 2026 |
| Date | 2026-12-04 |
| Code described | browser-use 0.13.14 (the 0.x line) with my coursework changes, on branch `final-project-0.x`. The feature is commit `a5c8d7db9` |
| Feature | Enforce the URL policy before navigation requests leave the browser |

## Contents

1. [Introduction](#1-introduction)
   1.1 The project · 1.2 Who uses it · 1.3 Scope · 1.4 The feature, end to end · 1.5 Conventions · 1.6 Corrections to earlier assignments
2. [Use Case View](#2-use-case-view)
   2.1 Actors · 2.2 Use case diagram · 2.3 Brief use cases · 2.4 UC1 fully dressed · 2.5 UC4 fully dressed (the feature) · 2.6 SSD and operation contract for UC4 · 2.7 Supplementary requirements
3. [Logical View](#3-logical-view)
   3.1 Domain model · 3.2 From domain model to code · 3.3 Design class diagram · 3.4 Interaction diagrams
4. [Architectural View](#4-architectural-view)
   4.1 Style · 4.2 Logical architecture diagram · 4.3 Where the feature sits · 4.4 Architectural concerns
5. [GRASP Analysis](#5-grasp-analysis)
6. [Design Patterns](#6-design-patterns)
7. [Security Analysis](#7-security-analysis)
   7.1 Misuse cases · 7.2 Misuse Case 1, after the feature · 7.3 Trust boundaries · 7.4 Threat model · 7.5 The recurring defect class · 7.6 Supply chain · 7.7 Controls implemented, and the feature's security implications
8. [Global and Cultural Impact](#8-global-and-cultural-impact)
9. [Testing](#9-testing)
10. [Activity and State Diagrams](#10-activity-and-state-diagrams)
11. [Architecture Decision Records](#11-architecture-decision-records)
12. [Conclusion](#12-conclusion)

[Appendix A. Diagram sources](#appendix-a-diagram-sources) · [Appendix B. Sources](#appendix-b-sources) · [Appendix C. Glossary](#appendix-c-glossary)

---

## 1. Introduction

### 1.1 The project

browser-use lets a Python program hand a task written in plain English, such as "go to Wikipedia,
search for 'Unified Process' and tell me the first sentence", to an AI agent that carries it out in
a real Chrome browser. On every step the agent does the same three things:

1. It captures the page as a numbered list of the elements it can click or type into, plus a
   screenshot.
2. It sends that capture to a large language model.
3. It performs the actions the model chooses (navigate, click, type, extract, done) through the
   Chrome DevTools Protocol (CDP).

It returns the model's final answer and a history of every step. The library is MIT-licensed. It is
maintained by a company that also sells a hosted cloud service, and 422 distinct authors have
committed to the line this document covers (§8.1).

### 1.2 Who uses it

- **Developers** who write a short Python script that creates an `Agent` and calls `run()`. This is
  the primary actor in every use case here. In my own runs it was me.
- **Operators** who run agents unattended against websites they do not control, often with
  credentials (the `sensitive_data` feature exists for logins). They restrict where the agent may go
  with `allowed_domains`. My feature is for them.
- **MCP clients** such as Claude Desktop, which drive the same tools through `mcp/server.py`.
- **Reviewers** who read a saved run afterwards (offstage).

The evidence for where these people are, and what the software assumes about them, is in §8.

### 1.3 Scope of this document

This document covers the **0.x line** of browser-use (version 0.13.14, upstream branches `0.x` and
`0.13.x`) as it stands in my fork, with all of my coursework changes applied:

- the screenshot control from the security assignment (A5)
- the glob fix and characterization tests from the testing assignment (A7)
- the Factory Method and Information Expert refactorings from the design patterns assignment (A8)
- the final-project feature

It does not describe upstream's 1.0 rewrite (released 2026-11-09), which deleted most of the files
discussed here. My fork's `main` now tracks 1.0, so this document and the feature live on a 0.x
branch (ADR-4).

The depth is deliberately uneven. The browser layer, where the feature lives, is described down to
methods and line numbers. The other layers are described at package level.

### 1.4 The feature, end to end

**What it does.** browser-use's URL policy (`allowed_domains`, `prohibited_domains`,
`block_ip_addresses`) is now enforced inside Chrome, before a top-level navigation request is sent.
Before this change the policy had three gaps:

- For the agent's own `navigate` action, it was checked after the disallowed page had already loaded.
- For link clicks, page scripts and popups, it was not checked at all.
- For redirects, it was checked against the wrong URL.

So a page could make the agent send data to any host in a URL, and the allow-list never stopped it.
The fix pauses every top-level document request in Chrome (CDP `Fetch` domain), asks the existing
`SecurityWatchdog._is_url_allowed` about it, and continues or fails it.

**Where to follow it through this document:**

| Question | Section |
|---|---|
| The use case and who wanted it | §2.5 UC4, §2.6 its SSD and contract, §2.7 its requirements |
| Where it sits and which components it touches | §4.3 |
| Its behaviour | §3.4.2 to §3.4.4 (interaction), §10.1 to §10.4 (activity and state) |
| The decisions and the alternatives I rejected | §11, ADR-1 to ADR-4 |
| How it is tested, and what is not | §9.4 to §9.6 |
| Its security implications | §7.7, and a defect in it, T4 in §7.4 |
| Who it helps and who it misses | §8.6 |

### 1.5 Conventions

- **Names.** Domain concepts are plain capitalised words (Task, SiteRule, NavigationRequest), defined
  in §3.1. Code is in `code font` and cited as `file:line`, relative to `browser_use/`, at the code
  baseline in the header. One name means one thing everywhere. §3.2 maps every domain concept to its
  class.
- **URL policy** means the three `BrowserProfile` settings `allowed_domains`, `prohibited_domains`
  and `block_ip_addresses` together. One entry of it is a SiteRule. A **disallowed host** is a host
  the URL policy rejects.
- **IDs** are stable across sections: use cases UC1 to UC4, misuse cases M1 to M4, threats T1 to T5,
  trust-boundary crossings 1 to 10, decisions ADR-1 to ADR-5.
- **Evidence.** Each factual claim says how I know it.
  - **Measured**: I ran it, and the output is recorded here or in the cited document.
  - **Read**: from the code at the baseline.
  - **Reported**: from an upstream issue, PR or advisory that I did not reproduce.
- **Diagrams** are Mermaid. Each source is inline here and also in `docs/diagrams/`, with a rendered
  SVG beside it (Appendix A). GitHub renders the inline copies.
- **"I"** is the author. An AI assistant drafted much of the code and prose under my direction. §12.2
  and `docs/ai-use-log.md` say exactly what.

### 1.6 Corrections to earlier assignments

Regenerating every view against the current code found six things my earlier documents got wrong.
This document uses the corrected versions.

| Earlier claim | Where | Correction |
|---|---|---|
| "No shipped code imports back up a layer" | A3, `docs/architecture.md` | `tools/service.py:16` imports `ActionModel` and `ActionResult` from `agent/views.py` at module level. The action layer depends on decision-layer data types (§4.1) |
| 15 watchdog classes | A3 | 14 at the baseline |
| 14 AI provider packages | A3, A8 | 16 package directories under `llm/`. The A8 registry reaches 9 of them by name (ADR-5) |
| A coverage "before" and "after" report | A7, `docs/coverage-before.xml`, `docs/coverage-after.xml` | Both were generated on 2026-11-12 after every A7 commit (at 14:30 and 14:44, after the Refactor commit at 14:23), and both report 60.46%. They are two runs of the same code, not a before and after (§9.3) |
| The use case diagram | A2 wiki page | It was an uploaded image with no source. Regenerated from source in §2.2 |
| Line numbers | All earlier documents | Updated to the baseline. For example, `BrowserSession.on_NavigateToUrlEvent` moved from `session.py:907` to `:930` |

---

## 2. Use Case View

### 2.1 Actors

| Actor | Kind | Who |
|---|---|---|
| Developer | Primary | Writes the script. Supplies the task, any Secrets and any SiteRules |
| AI Model Provider | Supporting | Google Gemini in my runs, or any provider under `llm/` |
| Website | Supporting | Every site the browser loads. Some are hostile; that role is the Malicious Web Page misuse actor in §7.1 |
| Reviewer | Offstage | Reads a saved run afterwards |

### 2.2 Use case diagram

UC4 is the feature. It extends the three base use cases at the extension point "a URL is about to
be opened", on the condition that the Developer set at least one SiteRule. In my security assignment
the same behaviour was the control "Enforce Allowed Domains". It is renamed here so that the use case
view and the security view use one name.

<!-- diagram: 01-use-case -->
```mermaid
flowchart LR
    DEV["Developer<br/>(primary)"]
    subgraph SYS["browser-use (system boundary)"]
        direction TB
        UC1(["UC1 Look Up Information Online"])
        UC2(["UC2 Submit Web Form"])
        UC3(["UC3 Collect Data From Website"])
        UC4(["UC4 Confine Browsing to Approved Sites<br/>NEW: enforced before the request is sent"])
    end
    LLM["AI Model Provider<br/>(supporting)"]
    WEB["Website<br/>(supporting)"]
    REV["Reviewer<br/>(offstage)"]

    DEV --- UC1
    DEV --- UC2
    DEV --- UC3
    DEV --- UC4
    UC1 --- LLM
    UC2 --- LLM
    UC3 --- LLM
    UC1 --- WEB
    UC2 --- WEB
    UC3 --- WEB
    UC4 -. "«extend» when a SiteRule is set" .-> UC1
    UC4 -. "«extend»" .-> UC2
    UC4 -. "«extend»" .-> UC3
    UC3 --- REV

    classDef new fill:#fde68a,stroke:#b45309,color:#000
    class UC4 new
```

### 2.3 Brief use cases

**UC1 Look Up Information Online.** The Developer asks a question in English. The system opens
Chrome, reads the page, asks the AI model what to do next, follows its decisions (navigate, type,
submit), reads off the answer and returns it. Example: `examples/getting_started/01_basic_search.py`.

**UC2 Submit Web Form.** The Developer gives the values for a form (name, phone, pizza size,
toppings). The system works out which field is which, types each value, submits the form and returns
the site's confirmation. Secrets are passed as `sensitive_data` and referred to by placeholder.
Example: `examples/getting_started/02_form_filling.py`.

**UC3 Collect Data From Website.** The Developer asks for structured data from a site, for example
the first five quotes on quotes.toscrape.com with author and tags, in a set format. The system
extracts them and returns the formatted list. Example: `examples/getting_started/03_data_extraction.py`.

**UC4 Confine Browsing to Approved Sites.** The Developer lists the sites the agent may (or may not)
visit. Whatever opens a URL (the agent, a link, a script, a redirect, a popup), no request reaches a
disallowed host. Fully dressed in §2.5.

### 2.4 UC1 fully dressed (refined)

This is the A2 version with current line numbers, plus extension 6b, which hands over to UC4.

```text
Use Case: UC1 Look Up Information Online
Primary Actor: Developer
Stakeholders and Interests:
  - Developer: wants a correct answer without writing browsing code, and a run that ends on its own.
  - AI Model Provider: wants requests to stay within the account's rate limits and quota.
  - Reviewer (offstage): wants a complete record of what the agent did.
Preconditions: browser-use is installed, Chrome is available, and .env holds a valid API key.
Success Guarantee: The history records every step, final_result() returns the answer, and the
  browser is closed.
Main Success Scenario:
  1. Developer runs a script that creates an Agent with a question in plain English and calls run().
  2. System starts Chrome and connects to it over CDP.
  3. System captures the current page: a numbered list of interactive elements and a screenshot.
  4. System sends the task, the capture and its notes from earlier steps to the AI model.
  5. AI model replies with an evaluation of the previous step, a memory note, a next goal and up
     to five actions.
  6. System performs the actions in the browser and records each result.
  7. Steps 3-6 repeat until the answer is on the page.
  8. AI model calls done with the answer and marks the task successful.
  9. System closes the browser and returns the history. The script prints final_result().
Extensions:
  5a. The provider returns 429, 5xx, 401 or 402 and a fallback_llm is configured:
      1. System switches to the backup model for the rest of the run and resends the request.
  5b. The model call fails and no backup model is configured:
      1. System records the failure and starts the next step.
      2. After 5 consecutive failures System makes one last try with only done available.
      3. That try fails, System stops, and final_result() returns None.
  6a. The search engine shows a CAPTCHA: the model switches engines, and if every engine is
      blocked the run reaches its step limit and calls done with success = false.
  6b. NEW. An action or the page tries to open a URL and a SiteRule is set:
      1. UC4 decides the URL before any request is sent.
      2. If it is disallowed, the action result reads "Navigation to <url> blocked by security
         policy", and the model chooses another route on the next step.
  7a. The agent repeats itself or pages stop changing: System adds a loop warning to the context.
  7b. The step limit is nearly used up: System warns the model; on the last step only done is
      available.
Special Requirements: Each step times out after 180 seconds (step_timeout).
Implemented in:
  - Agent.run, agent/service.py:2525; get_model_output, :1947; _try_switch_to_fallback_llm, :1985;
    _force_done_after_failure, :1584; _inject_loop_detection_nudge, :1501
  - DOMWatchdog.on_BrowserStateRequestEvent, browser/watchdogs/dom_watchdog.py:244
  - MessageManager.create_state_messages, agent/message_manager/service.py:424
  - Extension 6b: BrowserSession.on_NavigateToUrlEvent, browser/session.py:930, and §2.5
```

### 2.5 UC4 fully dressed (the feature)

**User story.** As a developer running an agent on pages I do not control, I want
`allowed_domains` to stop the browser from ever contacting a disallowed host, so that a page cannot
make my agent leak data in a URL.

**Who wanted it.** The evidence that this was wanted, not just possible:

- **Upstream issue #5815** (opened 2026-09-15) reports exactly this gap: page-initiated navigation,
  redirects checked against the requested URL, and `window.open`. No maintainer had replied, and it
  was marked stale on 2026-11-16. *Reported.*
- **Issue #5293** asks for a governance layer with URL allowlisting. *Reported.*
- **PR #5857**, a community attempt at the same fix, open and unreviewed since 2026-09-20. *Reported.*
- **My own Misuse Case 1** (§7.2), from the security assignment, where I reproduced the leak.
  *Measured.*

I found #5815 and #5857 only after building the feature (ADR-4).

```text
Use Case: UC4 Confine Browsing to Approved Sites
Primary Actor: Developer
Stakeholders and Interests:
  - Developer: wants no request to reach a disallowed host, and an error that says why a page did
    not load.
  - Operators of allowed sites: want their pages to keep working, including images, scripts and
    embedded frames served from other hosts.
  - Reviewer: wants blocked attempts to be visible in the run's record.
Preconditions:
  - The Developer configured at least one SiteRule (allowed_domains, prohibited_domains or
    block_ip_addresses) on BrowserProfile.
  - intercept_navigation_requests is left at its default, True.
  - The browser is Chrome, reachable over CDP, and accepts Fetch.enable.
Success Guarantee:
  - No top-level document request to a disallowed host leaves Chrome.
  - Each block is published as BrowserErrorEvent(error_type='NavigationBlocked').
  - Allowed pages load as before, including subresources and iframes from other hosts.
Main Success Scenario:
  1. Developer creates a BrowserProfile with allowed_domains=['example.com'] and runs an Agent.
  2. System attaches SecurityWatchdog, which registers its URL decision with the BrowserSession.
  3. System connects to Chrome and asks it to pause every top-level document request before
     sending it.
  4. The agent (UC1-UC3) or a page opens a URL: by a navigate action, a link click, a script,
     a redirect or a popup.
  5. Chrome pauses the request and reports its URL.
  6. System checks the URL against the SiteRules.
  7. The URL is allowed. System tells Chrome to continue, and the page loads.
  Steps 4-7 repeat for every top-level navigation.
Extensions:
  1a. Developer sets intercept_navigation_requests=False:
      1. System behaves exactly as before the feature: agent navigation is checked after the page
         loads, and page-initiated navigation is not checked.
  3a. Chrome refuses Fetch.enable (for example, a remote browser that forbids it):
      1. System logs a warning and carries on. Agent navigation is still pre-checked (4a);
         page-initiated navigation is not.
  4a. The agent's navigate action names a disallowed URL:
      1. System rejects it before sending any command to Chrome. The action result reads
         "Navigation to <url> blocked by security policy".
      2. This is the only check that sees javascript: and chrome:// URLs, which never become
         network requests.
  6a. The URL is disallowed and belongs to a tab or popup (a top-level frame):
      1. System tells Chrome to fail the request with BlockedByClient. The disallowed host receives
         nothing.
      2. System publishes BrowserErrorEvent(NavigationBlocked).
      3. If the agent's own navigation was waiting on that tab (a redirect), the agent is told
         "blocked by security policy", naming the URL that was actually blocked.
      4. If the page started the navigation, the tab shows Chrome's "blocked" error page, and the
         agent sees it on its next step.
  6b. The URL is disallowed but belongs to an iframe, or the request is not a document:
      1. System continues it. Out of scope by design (ADR-3).
  6c. The policy check raises an exception:
      1. System fails the request (fail closed) and logs a warning.
  *a. A proxy with credentials is configured:
      1. System also answers Chrome's proxy authentication challenges, and the same handler still
         resolves every paused request.
Special Requirements:
  - Every paused request is resolved on every code path, including exceptions, or the page hangs.
  - A session with no SiteRule does not enable interception and pays nothing.
Technology: CDP Fetch domain (Fetch.enable, Fetch.requestPaused, Fetch.continueRequest,
  Fetch.failRequest) through cdp-use.
Frequency: Every top-level navigation in a session that has a URL policy.
Open Issues:
  - SiteRules written with non-ASCII host names are compared with Chrome's ASCII (punycode)
    form, so they misfire (T4, measured).
  - Iframes, history navigation and tab switching are not re-checked (#5815 lists them).
```

### 2.6 SSD and operation contract for UC4

The system is one black box. `openUrl` is the system operation that both the model's decisions and a
page's own content trigger.

<!-- diagram: 02-ssd-uc4 -->
```mermaid
sequenceDiagram
    actor D as Developer
    participant S as :BrowserUseSystem
    participant W as Website
    D->>S: setSiteRule(pattern, kind)
    D->>S: createTask(instructions, primaryModel, backupModel)
    D->>S: runTask(stepLimit)
    loop until the task is done
        alt the model chose a navigate action
            S->>S: openUrl(url, origin = agent)
        else page content opens a URL (link, script, redirect, popup)
            W->>S: openUrl(url, origin = page)
        end
        alt a SiteRule allows the URL
            S->>W: request url
            W-->>S: page
        else a SiteRule rejects it
            S-->>S: NavigationRequest blocked, nothing sent
        end
    end
    D->>S: getAnswer()
    S-->>D: answer text, succeeded
```

```text
Operation: openUrl(url: Text, origin: Text)
Cross-references: Use case UC4 Confine Browsing to Approved Sites
Preconditions:
  - A Task exists with Task.status running
  - At least one SiteRule is associated with the Developer who requested the Task
Postconditions:
  - A NavigationRequest instance was created
  - NavigationRequest.url was set to url, in the form the browser canonicalised it to
  - NavigationRequest.origin was set to origin: agent, page, redirect or popup
  - NavigationRequest was associated with each SiteRule that matched it
  - If a SiteRule rejected it and it was for a top-level page:
      NavigationRequest.decision was set to blocked, and no WebPage was associated with it
  - Otherwise:
      NavigationRequest.decision was set to allowed, and it was associated with the WebPage it loaded
```

The phrase "in the form the browser canonicalised it to" matters. It is where T4 lives (§7.4).

### 2.7 Supplementary requirements (FURPS+)

The first five are from the A2 requirements. The last five are new or changed for UC4.

| Type | Requirement |
|---|---|
| Functional | The system shall take a task written in English, carry it out in a real browser and return a final answer |
| Usability | Setup errors shall say what is wrong and how to fix it |
| Reliability | A failing AI provider shall not hang the run; the agent retries a set number of times |
| Performance | No step runs forever; each step has a time limit |
| Supportability | A new AI provider can be added without changing the Agent |
| **Security (new)** | When a URL policy is configured, the system shall send no top-level document request to a disallowed host, whether agent navigation, a link click, a script, a redirect or a popup caused it |
| **Usability (changed)** | A blocked navigation shall be reported to the agent as "Navigation to <url> blocked by security policy", naming the URL actually blocked |
| **Reliability (new)** | Every request paused for a policy decision shall be resolved on every code path |
| **Supportability (new)** | `intercept_navigation_requests=False` shall restore the previous behaviour exactly |
| **Performance (new)** | Sessions without a URL policy shall not enable interception |

---

## 3. Logical View

### 3.1 Domain model

This is the A2b domain model with one new conceptual class, **NavigationRequest**, and its four
associations. A NavigationRequest is one attempt to open a URL as a top-level page, whoever started
it. Before the feature, the model had no such concept, because only Actions opened pages. The
feature's whole point is that pages open pages too.

Two attribute notes:

- `SiteRule.kind` is one of allowed, prohibited or noIpAddresses, the last standing for
  `block_ip_addresses`.
- `AIModel.canSeeScreenshots` now has a direct code counterpart, `BaseChatModel.supports_vision`,
  added in A8.

<!-- diagram: 03-domain-model -->
```mermaid
classDiagram
    class Developer {
        name
    }
    class Reviewer {
        name
    }
    class Task {
        instructions
        status
        answerFormat
        stepLimit
    }
    class Secret {
        name
        value
        placeholder
    }
    class AIModel {
        provider
        name
        canSeeScreenshots
    }
    class ProviderAccount {
        apiKey
        plan
        requestsPerMinuteLimit
    }
    class Step {
        number
        evaluation
        nextGoal
    }
    class Action {
        kind
        textEntered
        result
    }
    class PageSnapshot {
        capturedAt
    }
    class Screenshot
    class WebPage {
        url
        title
    }
    class Website {
        domain
    }
    class Form
    class PageElement {
        kind
        label
        index
    }
    class SiteRule {
        pattern
        kind
    }
    class NavigationRequest {
        url
        origin
        decision
    }
    class Answer {
        text
        succeeded
    }

    Developer "1" -- "0..*" Task : requests
    Developer "1" -- "0..*" Secret : supplies
    Developer "1" -- "0..*" SiteRule : sets
    Reviewer "0..*" -- "0..*" Task : reviews
    Task "0..*" -- "1" AIModel : primary model
    Task "0..*" -- "0..1" AIModel : backup model
    AIModel "0..*" -- "1" ProviderAccount : reached through
    Task "1" -- "1..*" Step : carried out in
    Task "1" -- "0..1" Answer : produces
    Step "1" -- "1..*" Action : performs
    Step "1" -- "1" PageSnapshot : looks at
    PageSnapshot "0..*" -- "1" WebPage : of
    PageSnapshot "1" -- "0..1" Screenshot : includes
    PageSnapshot "1" -- "0..*" PageElement : lists
    WebPage "0..*" -- "1" Website : belongs to
    WebPage "1" -- "0..*" Form : contains
    Form "1" -- "1..*" PageElement : has
    Action "0..*" -- "0..1" PageElement : targets
    Action "0..*" -- "0..1" Secret : enters
    SiteRule "0..*" -- "0..*" Website : applies to
    Action "0..1" -- "0..*" NavigationRequest : causes
    WebPage "0..1" -- "0..*" NavigationRequest : starts
    NavigationRequest "0..*" -- "0..1" WebPage : loads
    SiteRule "0..*" -- "0..*" NavigationRequest : judges
    note for NavigationRequest "NEW for UC4. origin: agent, page, redirect or popup. decision: allowed or blocked"
```

### 3.2 From domain model to code

| Domain concept | Code | Where (`browser_use/`) |
|---|---|---|
| Task | the `task` argument held by `Agent` | `agent/service.py:135` |
| AIModel | any `BaseChatModel` implementation, e.g. `ChatGoogle` | `llm/base.py:33`, `llm/google/chat.py:49` |
| AIModel.canSeeScreenshots | `BaseChatModel.supports_vision` | `llm/base.py:50`, overridden in `llm/deepseek/chat.py:55` |
| Step, Action | `AgentHistory` entries; `ActionModel` and `ActionResult` | `agent/views.py` |
| PageSnapshot | `BrowserStateSummary`, built by `DOMWatchdog` | `browser/watchdogs/dom_watchdog.py:244` |
| Secret | an entry of `Agent(sensitive_data=...)` | `agent/service.py` |
| SiteRule | `BrowserProfile.allowed_domains`, `.prohibited_domains`, `.block_ip_addresses` | `browser/profile.py:628`, `:632`, `:636` |
| SiteRule judging a URL | `SecurityWatchdog._is_url_allowed` | `browser/watchdogs/security_watchdog.py:188` |
| NavigationRequest, origin agent | `NavigateToUrlEvent` | `browser/events.py:110` |
| NavigationRequest, any origin | the `Fetch.requestPaused` event Chrome sends, handled by `BrowserSession._on_fetch_request_paused` | `browser/session.py:1107` |
| NavigationRequest.decision | the result of `BrowserSession._should_block_paused_request`; a block is published as `BrowserErrorEvent(error_type='NavigationBlocked')` | `browser/session.py:1160`, `browser/events.py:465` |

The representational gap is smallest where it matters most. SiteRule judging a URL is one method,
and both the old check and the new one call it, so the policy is defined exactly once. The gap is
largest for NavigationRequest: it has two code counterparts, one for agent navigation and one for
everything Chrome pauses. That split is why the feature needs both a pre-check and interception
(ADR-1).

### 3.3 Design class diagram

This diagram shows the classes the feature touches. The note lists what is new and what changed.
The session depends on a plain callable, not on the `SecurityWatchdog` class. That choice is ADR-2.

<!-- diagram: 04-design-class -->
```mermaid
classDiagram
    class Tools {
        +navigate(params, browser_session) ActionResult
        +act(action, browser_session) ActionResult
    }
    class EventBus {
        <<bubus>>
        +dispatch(event) BaseEvent
        +on(event_type, handler) None
    }
    class BrowserSession {
        +browser_profile: BrowserProfile
        +event_bus: EventBus
        -_cdp_client_root: CDPClient
        -_navigation_request_policy: NavigationRequestPolicy
        -_blocked_navigations: dict~str, str~
        +on_NavigateToUrlEvent(event) None
        +set_navigation_request_policy(policy) None
        -_raise_if_navigation_disallowed(url) None
        -_setup_proxy_auth() None
        -_setup_request_interception() None
        -_on_fetch_request_paused(event, session_id) None
        -_resolve_paused_request(event, session_id) None
        -_should_block_paused_request(event) bool
        -_is_top_level_frame(frame_id) bool
    }
    class BrowserProfile {
        +allowed_domains: list~str~
        +prohibited_domains: list~str~
        +block_ip_addresses: bool
        +intercept_navigation_requests: bool
        +proxy: ProxySettings
    }
    class BaseWatchdog {
        <<abstract>>
        +browser_session: BrowserSession
        +event_bus: EventBus
        +attach_to_session() None
    }
    class SecurityWatchdog {
        +attach_to_session() None
        +on_NavigateToUrlEvent(event) None
        +on_NavigationCompleteEvent(event) None
        +on_TabCreatedEvent(event) None
        -_is_url_allowed(url) bool
        -_host_is_within_domain(host, domain, scheme) bool
    }
    class NavigationRequestPolicy {
        <<callable>>
        +#95;#95;call#95;#95;(url: str) bool
    }
    class CDPClient {
        <<cdp-use>>
        +send_Fetch_enable(params)
        +send_Fetch_continueRequest(params, session_id)
        +send_Fetch_failRequest(params, session_id)
        +register_Fetch_requestPaused(callback)
    }
    class BrowserErrorEvent {
        +error_type: str
        +message: str
        +details: dict
    }
    Tools ..> EventBus : dispatches NavigateToUrlEvent
    BrowserSession *-- EventBus
    BrowserSession o-- BrowserProfile
    BrowserSession --> CDPClient : owns the only requestPaused handler
    BrowserSession --> NavigationRequestPolicy : consults
    BaseWatchdog <|-- SecurityWatchdog
    BaseWatchdog --> BrowserSession
    SecurityWatchdog ..|> NavigationRequestPolicy : provides _is_url_allowed
    BrowserSession ..> BrowserErrorEvent : publishes NavigationBlocked
    note for BrowserSession "NEW: the two private fields and the six methods from set_navigation_request_policy down, except _setup_proxy_auth. CHANGED: on_NavigateToUrlEvent, _setup_proxy_auth"
```

The `CDPClient` method names are written with underscores (`send_Fetch_enable`) only because Mermaid
cannot draw dots in a member name. In code they are `send.Fetch.enable` and
`register.Fetch.requestPaused`.

### 3.4 Interaction diagrams

#### 3.4.1 One agent step (inside `runTask`, UC1)

This is the A3 diagram with participants re-checked against the baseline. It is unchanged by the
feature except that the `act` call can now end in a policy block (§3.4.3).

Participants: `Agent` (`agent/service.py:135`), `BrowserSession` (`browser/session.py:142`),
`DOMWatchdog` (`browser/watchdogs/dom_watchdog.py:244`), `DomService` (`dom/service.py:45`),
`MessageManager` (`agent/message_manager/service.py:104`), `ChatGoogle` (`llm/google/chat.py:49`),
`Tools` (`tools/service.py:441`), `DefaultActionWatchdog` (`browser/watchdogs/default_action_watchdog.py:338`).

<!-- diagram: 05-interaction-agent-step -->
```mermaid
sequenceDiagram
    participant AG as :Agent
    participant BS as :BrowserSession
    participant DW as :DOMWatchdog
    participant DS as :DomService
    participant MM as :MessageManager
    participant LLM as :ChatGoogle
    participant TO as :Tools
    participant AW as :DefaultActionWatchdog

    loop until done, or stepLimit reached
        AG->>BS: get_browser_state_summary()
        BS->>DW: on_BrowserStateRequestEvent(event)
        DW->>DS: get_dom_tree()
        DS-->>DW: EnhancedDOMTreeNode tree
        DW-->>BS: BrowserStateSummary
        BS-->>AG: BrowserStateSummary
        AG->>MM: create_state_messages(state, history)
        MM-->>AG: list of BaseMessage
        AG->>LLM: ainvoke(messages, AgentOutput)
        LLM-->>AG: AgentOutput(evaluation, next_goal, actions)
        AG->>TO: act(action, browser_session)
        TO->>AW: ClickElementEvent(node) via the event bus
        AW-->>TO: click metadata
        TO-->>AG: ActionResult
    end
    AG-->>AG: AgentHistoryList.final_result()
```

#### 3.4.2 Starting a session: registering the policy and enabling interception (new)

Order matters. `on_BrowserStartEvent` attaches every watchdog first (`session.py:821`) and connects
afterwards (`:864`), so the policy is registered before `_setup_request_interception` runs (`:2143`,
and again after a reconnect at `:2387`). Proxy authentication is set up first because both call
`Fetch.enable` on the same browser-level client, and the later call replaces the earlier
configuration. Interception's call therefore keeps `handleAuthRequests` on whenever proxy
credentials exist (ADR-2).

<!-- diagram: 06-interaction-session-start -->
```mermaid
sequenceDiagram
    participant BS as :BrowserSession
    participant SW as :SecurityWatchdog
    participant CDP as :CDPClient
    participant CH as Chrome

    BS->>BS: on_BrowserStartEvent(event)
    BS->>BS: attach_all_watchdogs()
    BS->>SW: attach_to_session()
    alt a URL policy is configured
        SW->>BS: set_navigation_request_policy(self._is_url_allowed)
    end
    BS->>BS: connect(cdp_url)
    BS->>BS: _setup_proxy_auth()
    BS->>BS: _setup_request_interception()
    BS->>CDP: register.Fetch.requestPaused(_on_fetch_request_paused)
    opt policy registered and intercept_navigation_requests is True
        BS->>CDP: send.Fetch.enable(Document requests, Request stage)
        CDP->>CH: Fetch.enable
        alt Chrome refuses
            CH-->>BS: error
            BS->>BS: _log_request_interception_unavailable(error)
        end
    end
```

#### 3.4.3 The agent navigates to a disallowed URL (UC4, extension 4a)

<!-- diagram: 07-interaction-agent-navigate-blocked -->
```mermaid
sequenceDiagram
    participant TO as :Tools
    participant EB as :EventBus
    participant BS as :BrowserSession
    participant P as :NavigationRequestPolicy

    TO->>EB: dispatch(NavigateToUrlEvent(url))
    EB->>BS: on_NavigateToUrlEvent(event)
    BS->>BS: _raise_if_navigation_disallowed(url)
    BS->>P: policy(url)
    P-->>BS: False
    BS-->>EB: raise ValueError(Navigation to url blocked by security policy)
    EB-->>TO: event_result() re-raises
    TO-->>TO: ActionResult(error = ...blocked by security policy)
    Note over BS: No CDP command was sent
```

For contrast, the A3 version of this diagram (`docs/interaction-diagrams.md`, diagram 2) shows the
old order: the session sent `Page.navigate` and waited for the page to load before
`SecurityWatchdog` ran.

#### 3.4.4 An allowed URL redirects to a disallowed one (UC4, extension 6a)

This is the case the old checks could not see at all, because they compared the URL that was
requested. A link click or script navigation follows the same right-hand half, without `Tools`. In
that case the agent learns of the block from Chrome's error page on its next step.

<!-- diagram: 08-interaction-redirect-blocked -->
```mermaid
sequenceDiagram
    participant TO as :Tools
    participant BS as :BrowserSession
    participant P as :NavigationRequestPolicy
    participant CH as Chrome
    participant A as allowed host
    participant D as disallowed host

    TO->>BS: NavigateToUrlEvent(allowed URL), via the event bus
    BS->>P: policy(allowed URL)
    P-->>BS: True
    BS->>CH: Page.navigate(allowed URL)
    CH-->>BS: Fetch.requestPaused(allowed URL, Document, frameId)
    BS->>P: policy(allowed URL)
    P-->>BS: True
    BS->>CH: Fetch.continueRequest
    CH->>A: GET allowed URL
    A-->>CH: 302, Location is the disallowed URL
    CH-->>BS: Fetch.requestPaused(disallowed URL, Document, same frameId)
    BS->>P: policy(disallowed URL)
    P-->>BS: False
    BS->>BS: _is_top_level_frame(frameId) is True
    BS->>CH: Fetch.failRequest(BlockedByClient)
    BS->>BS: remember frameId and the blocked URL
    BS->>BS: dispatch BrowserErrorEvent(NavigationBlocked)
    CH-->>BS: navigation fails with net::ERR_BLOCKED_BY_CLIENT
    BS-->>TO: ValueError(Navigation to the disallowed URL blocked by security policy)
    Note over D: receives nothing
```

---

## 4. Architectural View

### 4.1 Style

**Verdict: a hybrid.** The package level is layered. Inside the browser layer it is event-driven. At
both outer edges it is client-server: to a separate Chrome process over a websocket, and to each AI
provider's HTTP API. This is the A3 verdict, re-checked.

| Claim | Evidence (*read*, counted at the baseline) |
|---|---|
| Layered, top down | Imports of the form `from browser_use.<package>`: `agent` imports `llm` 15 times, `browser` 9, `dom` 5, `tools` 3. `tools` imports `browser` 7, `dom` 4, `llm` 4. `browser` imports `dom` 9 |
| One real upward import | `tools/service.py:16` imports `ActionModel` and `ActionResult` from `agent/views.py`. The types the action layer returns are owned by the decision layer. This corrects A3 |
| Other upward imports are not runtime dependencies | `dom/service.py:30` and `dom/markdown_extractor.py:19` import `BrowserSession` inside `if TYPE_CHECKING:`. The remaining `dom` to `agent`/`browser` imports are in `dom/playground/`, developer scripts. `llm` to `agent` imports are only in `llm/tests/` |
| Event-driven browser layer | `Tools` dispatches events without naming a handler. 14 watchdog classes in `browser/watchdogs/` subscribe by method name (`on_<EventName>`) |
| Client-server edges | `cdp-use` sends JSON-RPC over a websocket to Chrome. Each of the 16 packages under `llm/` calls a vendor API |

### 4.2 Logical architecture diagram (final state)

Every box is a real directory or module. Solid arrows point from importer to imported. Dashed arrows
are imports that skip or reverse a layer, or calls that leave the codebase. The feature's changes are
shaded. The thick arrow is the new use of Chrome's `Fetch` domain.

<!-- diagram: 09-logical-architecture -->
```mermaid
flowchart TD
    subgraph entry["Entry points"]
        EX["examples/"]
        CLI["cli.py, skill_cli/"]
        MCP["mcp/<br/>server.py, client.py"]
    end
    subgraph decide["Decision layer"]
        AG["agent/<br/>service.py: Agent, views.py"]
        MM["agent/message_manager/<br/>MessageManager"]
    end
    subgraph act["Action layer"]
        TO["tools/<br/>service.py: Tools, registry/"]
    end
    subgraph browser["Browser layer"]
        BS["browser/session.py: BrowserSession<br/>CHANGED: pre-check, owns Fetch interception"]
        PR["browser/profile.py: BrowserProfile<br/>CHANGED: intercept_navigation_requests"]
        SW["watchdogs/security_watchdog.py<br/>CHANGED: supplies the URL policy"]
        WD["watchdogs/: 13 other watchdogs"]
        AC["actor/<br/>page.py, mouse.py, element.py"]
    end
    subgraph page["Page layer"]
        DOM["dom/<br/>DomService, serializer/"]
    end
    subgraph model["Model layer"]
        LLM["llm/base.py: BaseChatModel<br/>llm/models.py: provider registry"]
        PROV["16 provider packages<br/>google, anthropic, openai, deepseek, ..."]
    end
    subgraph shared["Cross-cutting"]
        CFG["config.py, logging_config.py, utils.py"]
        TEL["telemetry/"]
        FS["filesystem/"]
    end
    subgraph outside["Outside the codebase"]
        BUS["bubus EventBus"]
        CDP["cdp-use, websocket to Chrome"]
        API["provider HTTP APIs"]
        PH["PostHog, EU host"]
    end

    EX --> AG
    CLI --> AG
    MCP --> AG
    AG --> MM
    AG --> TO
    AG --> LLM
    TO --> BS
    TO --> DOM
    TO -. "imports ActionModel, ActionResult" .-> AG
    BS --> PR
    BS --> SW
    BS --> WD
    BS --> AC
    BS --> DOM
    WD --> DOM
    LLM --> PROV
    AG -. "also imports directly" .-> BS
    AG -. "also imports directly" .-> DOM
    SW -. "set_navigation_request_policy(callable)" .-> BS
    BS == "Page.navigate, NEW: Fetch.enable and requestPaused" ==> CDP
    BS -. "events" .-> BUS
    WD -. "events" .-> BUS
    PROV -. "calls" .-> API
    TEL -. "on by default" .-> PH
    AG -.-> shared
    BS -.-> shared

    classDef changed fill:#fde68a,stroke:#b45309,color:#000
    class BS,PR,SW changed
```

### 4.3 Where the feature sits

Entirely inside the **browser layer**. It moves the check on trust-boundary crossing 4 (Chrome to
website, §7.3) from after the request to before it. The production change is 170 lines added and 23
removed, in three files (*measured*, `git diff --numstat` against the 0.x base). The tests add 436
lines in one file.

| Component | Changed? | What and why |
|---|---|---|
| `BrowserSession` (`browser/session.py`) | Yes, +154 / -23 | Pre-check at the top of `on_NavigateToUrlEvent` (`:935`). Owns the only `Fetch.requestPaused` handler (`:1074` to `:1181`). Relabels a blocked redirect's network error as a policy error (`:1042` to `:1049`) |
| `SecurityWatchdog` (`browser/watchdogs/security_watchdog.py`) | Yes, +12 | `attach_to_session` (`:35`) hands `_is_url_allowed` to the session when a URL policy exists. The policy logic itself is unchanged |
| `BrowserProfile` (`browser/profile.py`) | Yes, +4 | New public setting `intercept_navigation_requests: bool = True` (`:640`) |
| Proxy authentication (`BrowserSession._setup_proxy_auth`, `:2196`) | Yes, a handler removed | Its own "continue everything" `requestPaused` handler is gone, because only one handler can exist (ADR-2) |
| `Tools` (`tools/service.py`) | **No**, deliberately | The `navigate` action already reports `ValueError` text. The session raises the same "blocked by security policy" error, so the action layer still knows nothing about interception |
| `Agent`, `dom/`, `llm/` | No | |
| `cdp-use` and Chrome | New use of the `Fetch` domain at browser level | No new dependency |

### 4.4 Architectural concerns

1. **A cycle between `BrowserSession` and the watchdogs** (from A3, still present).
   `watchdog_base.py:12` imports `BrowserSession` at module level, while `session.py:1855` imports
   every watchdog inside `attach_all_watchdogs()`. The feature needed the session to call the
   watchdog's policy, and **did not add an edge to this cycle**: the session holds a `Callable[[str],
   bool]`, not a `SecurityWatchdog` (ADR-2).
2. **Handler order is an implicit security contract.** `bubus` runs one event's handlers serially in
   registration order. The session registers its own `on_NavigateToUrlEvent` in its constructor
   (`session.py:712`, `:732`), long before `SecurityWatchdog` attaches (`:821`). That order is why
   the old check ran after the page loaded. The feature does not reorder anything. It makes the order
   irrelevant to security by checking inside the session's own handler, and a comment at `:933` now
   records why.
3. **Chrome's `Fetch` domain is shared state.** The CDP library keeps one callback per event, and
   every CDP session shares the root client. Two unrelated features, proxy authentication and URL
   policy, have to share one `Fetch.requestPaused` handler. Before the feature this coupling was
   implicit. Now it has a named owner (`_setup_request_interception`), but the coupling is still
   there (ADR-2).
4. **`BrowserSession` keeps growing.** `session.py` went from 4,197 lines to 4,328. It was already
   the largest class in the project and now also owns request interception. That is the cohesion
   cost discussed in §5.2.

---

## 5. GRASP Analysis

### 5.1 Findings in the codebase

| Principle | Where | Verdict | Evidence |
|---|---|---|---|
| Polymorphism, Protected Variations | `BaseChatModel` (`llm/base.py:33`) | Applied well | 16 provider packages implement one interface. `Agent` calls `self.llm.ainvoke(...)` without branching on the vendor. I switched from browser-use's own service to DeepSeek to Gemini by changing one line (A2 build notes) |
| Indirection, Low Coupling | The event bus between `Tools` and the watchdogs | Applied well | `Tools` dispatches `ClickElementEvent`. `DefaultActionWatchdog.on_ClickElementEvent` (`default_action_watchdog.py:338`) handles it, and neither names the other |
| Information Expert | Whether a model can see screenshots | Violated, **fixed in A8** (`657057c6d`) | `Agent` used to substring-match model names under a `# TODO: move this logic to the LLMs`. Now `BaseChatModel.supports_vision` owns the fact, and `Agent` asks (`agent/service.py:488`) |
| Protected Variations, Creator | `get_llm_by_name` (`llm/models.py`) | Violated, **fixed in A8** (`479072dbd`) | An 8-branch `if/elif` on the provider name became a registry of creator functions (§6.2, ADR-5) |
| High Cohesion | `BrowserSession` | Violated | 4,328 lines covering connection, tabs, navigation, CDP sessions, proxy authentication, reconnection, and now request interception |
| Information Expert | The A5 screenshot control (`agent/service.py:318`) | Applied | `Agent` is the only class that knows both that secrets were supplied and whether screenshots are sent, so it is the one that turns screenshots off |

### 5.2 Principles my own feature followed or violated

**Followed**

- **Information Expert.** `SecurityWatchdog` already owned the URL policy and `_is_url_allowed`. The
  feature reuses that method on both paths and duplicates no matching logic. The A7 domain-boundary
  fix therefore applies to intercepted requests automatically.
- **Low Coupling.** `BrowserSession` depends on a `Callable[[str], bool]`, not on the watchdog class
  (`session.py:1051`). That keeps the session/watchdog cycle from growing (§4.4).
- **Protected Variations.** The decision is a stable `url -> bool`. Where a URL comes from (the event
  pre-check or a paused request) varies around it. A future source, such as workers, can be added
  without touching the policy.
- **Indirection.** Blocks are published as the existing `BrowserErrorEvent(NavigationBlocked)`, so
  any listener learns of them without the session knowing who listens.

**Violated, knowingly**

- **High Cohesion.** Request interception went into `BrowserSession`, the least cohesive class in the
  project, adding about 130 lines of a new responsibility.
- **Pure Fabrication, declined.** The cohesive design is a small request-interception service that
  owns `Fetch` and lets several clients (proxy authentication, URL policy) register decisions. I
  chose not to build it, because it meant moving untested proxy-authentication code (ADR-2).
  Upstream's 1.0 `Guard`, a dedicated class on its own CDP connection, is that fabrication done
  properly.

**Arguable**

- `_is_top_level_frame` (`session.py:1169`) encodes a Chrome fact: a tab's main frame id equals its
  target id. It lives in the session because the session tracks targets, which is Information Expert
  for the targets but not for the Chrome rule. I am not sure that is the right home.

---

## 6. Design Patterns

### 6.1 GoF patterns identified in the codebase

The three patterns I identified in A8. I re-checked the participants against the baseline.

**Strategy: swappable AI models.** The strategy is `BaseChatModel` (`llm/base.py:33`). The concrete
strategies are 16 provider classes, such as `ChatGoogle` and `ChatDeepSeek`. The context is `Agent`,
holding `llm` and `_fallback_llm`. It solves vendor APIs that agree on nothing, and it makes the
`fallback_llm` feature a matter of assigning a different strategy mid-run.

<!-- diagram: 10-pattern-strategy -->
```mermaid
classDiagram
    class BaseChatModel {
        <<Protocol>>
        +model: str
        +provider: str
        +name: str
        +supports_vision: bool
        +ainvoke(messages, output_format) ChatInvokeCompletion
    }
    class ChatGoogle {
        +model: str
        +api_key: str
        +provider: str
        +ainvoke(messages, output_format) ChatInvokeCompletion
    }
    class ChatDeepSeek {
        +model: str
        +api_key: str
        +provider: str
        +supports_vision: bool
        +ainvoke(messages, output_format) ChatInvokeCompletion
    }
    class Agent {
        -llm: BaseChatModel
        -_fallback_llm: BaseChatModel
        +get_model_output(input_messages) AgentOutput
        -_try_switch_to_fallback_llm(error) bool
    }
    BaseChatModel <|.. ChatGoogle
    BaseChatModel <|.. ChatDeepSeek
    Agent o-- BaseChatModel : llm, fallback_llm
```

**Observer: the event bus and the watchdogs.** The subject is the `bubus` `EventBus` owned by
`BrowserSession`. The observers are the 14 watchdogs, on base class `BaseWatchdog`
(`watchdog_base.py:15`). The notifications are the events in `browser/events.py`. Fourteen concerns
(security, downloads, crashes, popups, screenshots and so on) react to the same browser activity
without `BrowserSession` growing a branch for each. The feature reuses this pattern to publish
blocks.

<!-- diagram: 11-pattern-observer -->
```mermaid
classDiagram
    class EventBus {
        +dispatch(event) BaseEvent
        +on(event_type, handler) None
    }
    class BaseWatchdog {
        <<abstract>>
        +LISTENS_TO: list
        +EMITS: list
        +event_bus: EventBus
        +browser_session: BrowserSession
        +attach_handler_to_session(session, event_class, handler) None
    }
    class SecurityWatchdog {
        +on_NavigateToUrlEvent(event) None
        +on_NavigationCompleteEvent(event) None
        -_is_url_allowed(url) bool
    }
    class DefaultActionWatchdog {
        +on_ClickElementEvent(event) dict
        +on_TypeTextEvent(event) dict
    }
    class Tools {
        +act(action, browser_session) ActionResult
    }
    BaseWatchdog <|-- SecurityWatchdog
    BaseWatchdog <|-- DefaultActionWatchdog
    BaseWatchdog --> EventBus : subscribes to
    Tools --> EventBus : dispatch(ClickElementEvent)
    EventBus --> DefaultActionWatchdog : on_ClickElementEvent(...)
```

**Adapter: per-provider message serializers.** The adaptee is browser-use's own `BaseMessage`
family (`llm/messages.py`). The targets are each vendor SDK's message format. The adapters are one
serializer per provider, such as `DeepSeekMessageSerializer` and `GoogleMessageSerializer`. The
agent builds one message list, and each adapter translates it next to the provider that needs it.

<!-- diagram: 12-pattern-adapter -->
```mermaid
classDiagram
    class BaseMessage {
        +role: str
        +content: str
    }
    class DeepSeekMessageSerializer {
        +serialize(message) MessageDict
        +serialize_messages(messages) list
    }
    class GoogleMessageSerializer {
        +serialize_messages(messages) tuple
    }
    class ChatDeepSeek {
        +ainvoke(messages, output_format) ChatInvokeCompletion
    }
    class AsyncOpenAI {
        <<vendor SDK>>
        +create(model, messages) Response
    }
    ChatDeepSeek --> DeepSeekMessageSerializer : serialize_messages(messages)
    DeepSeekMessageSerializer --> BaseMessage : adapts
    ChatDeepSeek --> AsyncOpenAI : sends adapted messages
```

### 6.2 The pattern I applied: Factory Method, registry form (A8, commit `479072dbd`)

`get_llm_by_name("google_gemini-3.5-flash-lite")` used to pick a class with an 8-branch `if/elif`,
and repeated the provider list by hand in its error message. Now each provider has a small creator
function, and the dictionary `_PROVIDER_FACTORIES` (`llm/models.py:144`) maps names to creators.
`get_llm_by_name` looks up the creator (`:235`) and builds its error message from the dictionary's
keys. I added DeepSeek in the same commit as a single entry. The decision and its consequences,
including that 7 of the 16 provider packages are still not reachable by name, are ADR-5.

<!-- diagram: 13-pattern-factory-method -->
```mermaid
classDiagram
    class get_llm_by_name {
        <<function>>
        +get_llm_by_name(model_name) BaseChatModel
    }
    class PROVIDER_FACTORIES {
        <<dict, 9 entries>>
        +openai: _create_openai
        +google: _create_google
        +anthropic: _create_anthropic
        +deepseek: _create_deepseek
    }
    class ProviderCreator {
        <<callable>>
        +#95;#95;call#95;#95;(model, model_part) BaseChatModel
    }
    class BaseChatModel {
        <<Protocol>>
        +ainvoke(messages, output_format) ChatInvokeCompletion
    }
    class ChatGoogle
    class ChatDeepSeek
    get_llm_by_name --> PROVIDER_FACTORIES : looks up the provider
    PROVIDER_FACTORIES o-- ProviderCreator
    ProviderCreator ..> BaseChatModel : creates
    BaseChatModel <|.. ChatGoogle
    BaseChatModel <|.. ChatDeepSeek
```

### 6.3 Patterns in the feature

- **Strategy, in its smallest form.** The session holds a replaceable decision function
  (`set_navigation_request_policy`), and `SecurityWatchdog._is_url_allowed` is the one concrete
  strategy. Only one exists, so honestly this is dependency injection of a function, with a Strategy
  shape that would pay off if a second policy source appeared. The test suite already uses it as one:
  `test_pageInitiatedNavigation_whenPolicyCheckRaises_isBlocked` swaps in a failing policy.
- **Observer, reused.** Blocks are published as `BrowserErrorEvent` on the existing bus.

GRASP told me where the decision belongs (Information Expert). The pattern only gave it a shape.
That matches what A8 taught: GRASP is the diagnosis, and a GoF pattern is sometimes the prescription.

---

## 7. Security Analysis

Sources: my security assignment (A5: `docs/misuse-cases.md`, `docs/misuse-cases-fully-dressed.md`,
`docs/trust-boundaries.md`, `docs/threat-model.md`, `docs/security-bug-history.md`,
`docs/supply-chain.md`), updated here for the code as it now stands.

### 7.1 Misuse cases

Normal use is on the left and attacker goals on the right. Two things changed since A5:

- **UC4 now really mitigates M2.** In A5 the allowed-domains control only partly mitigated it.
- **The A5 screenshot control (C5) is drawn.** It was implemented after the A5 diagram.

<!-- diagram: 14-misuse-cases -->
```mermaid
flowchart LR
    DEV(["Developer"])
    subgraph SYS["browser-use (system boundary)"]
        direction TB
        UC1(["UC1 Look Up Information Online"])
        UC2(["UC2 Submit Web Form"])
        UC3(["UC3 Collect Data From Website"])
        UC4(["UC4 Confine Browsing to Approved Sites"])
        C2(["C2 Redact Secrets in Messages<br/>MessageManager"])
        C3(["C3 Enforce Step Limit<br/>Agent"])
        C5(["C5 Turn Off Screenshots While Secrets Are Set<br/>Agent, A5"])
    end
    subgraph THREAT["Attacker goals"]
        direction TB
        M1(["M1 Bypass the Allowed-Domain Check"])
        M2(["M2 Exfiltrate Data in a Blocked URL"])
        M3(["M3 Read a Secret From the Screenshot"])
        M4(["M4 Steer the Agent With Injected Page Text"])
    end
    ATK(["Malicious Web Page"])

    DEV --> UC1
    DEV --> UC2
    DEV --> UC3
    DEV --> UC4
    ATK --> M1
    ATK --> M2
    ATK --> M3
    ATK --> M4
    M1 -. threatens .-> UC4
    M2 -. threatens .-> UC3
    M3 -. threatens .-> UC2
    M4 -. threatens .-> UC1
    UC4 -. "mitigates, top-level pages" .-> M2
    UC4 -. "partly mitigates" .-> M1
    C2 -. "partly mitigates" .-> M3
    C5 -. "mitigates" .-> M3
    C3 -. limits .-> M4

    classDef misuse fill:#f8d7da,stroke:#842029,color:#842029
    classDef control fill:#d1e7dd,stroke:#0f5132,color:#0f5132
    class M1,M2,M3,M4 misuse
    class UC4,C2,C3,C5 control
```

| Misuse case | Evidence | Status now |
|---|---|---|
| M1 Bypass the Allowed-Domain Check | CVE-2025-47241 (user-info in the URL), PR #4866 (alternative IPv4 forms), PR #6070 (`*google.com` matched `evilgoogle.com`). All *reported*. I reproduced #6070 and fixed it in A7 (*measured*) | Partly mitigated. Interception decides on Chrome's own canonical URL, which defeats encoding tricks: a page navigating to `http://2130706433:9/` was checked as `http://127.0.0.1:9/` and blocked (*measured*). It also opened a new gap for non-ASCII host names (T4) |
| M2 Exfiltrate Data in a Blocked URL | Reproduced in A5 and again while designing the feature, for agent navigation, link clicks, redirects and popups (*measured*, `docs/DESIGN.md`) | Mitigated for top-level pages. The disallowed server now logs zero requests in all four cases (§9.4). Iframes, subresources and a compromised allowed site remain open (ADR-3) |
| M3 Read a Secret From the Screenshot | Reproduced in A5: the redacted text held a placeholder, but the screenshot showed the real value (*measured*) | Mitigated by C5. Screenshots are off while `sensitive_data` is set, unless the developer passes `allow_vision_with_sensitive_data=True` (`agent/service.py:318`) |
| M4 Steer the Agent With Injected Page Text | Structural: the agent decides from page content (*read*) | Unchanged. C3 limits how many steps an injection can drive. UC4 limits where it can send the agent |

### 7.2 Misuse Case 1, after the feature

The A5 scenario is in `docs/misuse-cases-fully-dressed.md`. Here is where it now stops.

1. The attacker places an instruction and a link on a page the agent reads:
   `https://attacker.example/collect?note=<value the agent holds>`.
2. The model emits `navigate` for that URL, or the page's own script navigates there.
3. **Agent path:** `BrowserSession.on_NavigateToUrlEvent` calls `_raise_if_navigation_disallowed`
   (`session.py:935`) before any CDP command. **The attack stops here.** The agent's result reads
   "Navigation to https://attacker.example/... blocked by security policy".
4. **Page path:** Chrome pauses the document request, and `_resolve_paused_request` fails it with
   `BlockedByClient`. **The attack stops here.** Nothing reaches the attacker's host.
5. *Residual:* the full attempted URL, secret included, is written to the local log by
   `_log_blocked_request` and appears in the `BrowserErrorEvent`. The old after-load check already
   logged the URL (`security_watchdog.py:55`), so this is not a new disclosure. It is still worth
   knowing for crossing 8.
6. *Residual:* if a SiteRule names the attacker's host in non-ASCII form, step 4 does not stop it
   (T4).

**Where it now stops:** A5's intervention analysis named three places. Step 4 (the session) was
"the right place", and step 5 (CDP-level interception) was "the strongest". The feature does both.

### 7.3 Trust boundaries

This is the A5 trust-boundary diagram with two changes: crossing 4 is now checked before the request
for top-level pages, and the telemetry destination is named.

<!-- diagram: 15-trust-boundaries -->
```mermaid
flowchart LR
    subgraph Z1["Zone 1: Developer"]
        SCRIPT["Script / CLI<br/>task text, settings"]
        ENV[".env<br/>API keys, secrets"]
    end
    subgraph Z7["Zone 7: MCP client"]
        MCPC["MCP client<br/>e.g. Claude Desktop"]
    end
    subgraph Z2["Zone 2: Agent process"]
        AGENT["Agent"]
        MM["MessageManager<br/>redaction"]
        TOOLS["Tools + registry"]
        BSN["BrowserSession<br/>pre-check + Fetch interception"]
        SEC["SecurityWatchdog<br/>URL policy"]
        MCPS["MCP server"]
    end
    subgraph Z3["Zone 3: Chrome"]
        CDP["CDP endpoint<br/>127.0.0.1, no auth"]
    end
    subgraph Z4["Zone 4: Websites"]
        WEB["Page content, forms,<br/>downloads"]
    end
    subgraph Z5["Zone 5: Third parties"]
        LLM["Model provider API"]
        PH["PostHog telemetry, EU host"]
    end
    subgraph Z6["Zone 6: Local disk"]
        DISK["conversation files, logs,<br/>downloads, config.json"]
    end

    SCRIPT -->|"1 task, sensitive_data"| AGENT
    ENV -->|"2 API keys"| AGENT
    MCPC -->|"10 tool calls"| MCPS
    MCPS --> AGENT
    AGENT --> TOOLS
    TOOLS --> BSN
    BSN -->|"3 CDP commands"| CDP
    CDP -->|"4 HTTP request, top-level pages decided first"| WEB
    WEB -->|"5 page content"| CDP
    CDP --> AGENT
    AGENT -->|"6 messages + screenshots"| LLM
    LLM -->|"7 model output, actions"| AGENT
    AGENT -->|"8 files, logs, downloads"| DISK
    DISK -->|"9 config.json"| MCPS
    AGENT -->|"9b telemetry: task, URLs, results"| PH
    SEC -. "policy for 4, before the request" .-> BSN
    MM -. "redacts 6, text only" .-> AGENT

    classDef untrusted fill:#f8d7da,stroke:#842029,color:#842029
    classDef trusted fill:#d1e7dd,stroke:#0f5132,color:#0f5132
    classDef changed fill:#fde68a,stroke:#b45309,color:#000
    class WEB,MCPC untrusted
    class SCRIPT,ENV trusted
    class BSN changed
```

| # | Crossing | What validates it now | Changed? |
|---|---|---|---|
| 1 | Developer script to Agent | Pydantic models on `Agent` parameters | No |
| 2 | `.env` to provider client | Presence of a key only | No |
| 3 | Agent to Chrome over CDP | Nothing. The endpoint binds 127.0.0.1 and CDP has no authentication | No |
| 4 | Chrome to website | **Top-level documents: the URL policy, before the request** (`session.py:935`, `:1117`). Iframes and subresources: nothing | **Yes** (was: after the request, agent navigation only) |
| 5 | Website content into agent state | Truncated and serialized, never treated as untrusted instructions | No |
| 6 | Agent to model provider | Message text redacted (`message_manager/service.py:577`). Screenshots off while secrets are set (C5) | Yes, A5 |
| 7 | Model output into the agent | Pydantic parsing of `AgentOutput`; action names must exist in the registry | No |
| 8 | Agent to local disk | Download names sanitised; uploads limited to `available_file_paths`. Logs unredacted | No |
| 9 | `config.json` to MCP profile | Nothing. A malformed file is replaced with defaults, dropping `allowed_domains` (`config.py:354`) | No |
| 9b | Agent to telemetry | Nothing. On by default, sends content fields (T5) | Newly documented |
| 10 | MCP client to MCP server | No authentication | No |

### 7.4 Threat model

T1 to T3 are from A5, with their status updated. T4 and T5 are new.

#### T1: Secrets reach the model provider through screenshots

| | |
|---|---|
| Asset | Values passed in `sensitive_data` |
| STRIDE / OWASP | Information Disclosure / A04:2021 Insecure Design |
| Likelihood / Impact | High / High |
| Mitigation | Turn off screenshots while `sensitive_data` is set, unless the developer opts in (`agent/service.py:318`) |
| **Status** | **Mitigated** by the A5 control (`162dd8440`). The complete fix, redacting images and model output in `MessageManager`, is not done |

#### T2: Requests leave before the allowed-domain check runs

| | |
|---|---|
| Asset | Data the agent holds; the reachability of hosts meant to be off limits |
| STRIDE / OWASP | Information Disclosure / A10:2021 Server-Side Request Forgery |
| Likelihood / Impact | Medium to high / High |
| Mitigation | Decide in Chrome before the request is sent, and pre-check agent navigation (the feature) |
| **Status** | **Mitigated for top-level documents** (`a5c8d7db9`). Open: iframes, subresources, a compromised allowed site, and T4 |

#### T3: A corrupt config file silently becomes an allow-all profile

| | |
|---|---|
| Asset | `allowed_domains` in the user's `config.json` |
| STRIDE / OWASP | Elevation of Privilege, Tampering / A05:2021 Security Misconfiguration |
| Likelihood / Impact | Medium / High |
| Mitigation | Fail closed at `config.py:354`: refuse to start, and keep the unreadable file as `config.json.corrupt` instead of overwriting it |
| **Status** | **Open** (upstream #6218, *reported*). New finding: a non-ASCII hand edit read on Windows with the Japanese code page raises `UnicodeDecodeError` and reaches this path (§8.2, A3) |

#### T4: The URL policy and Chrome disagree about non-ASCII host names (new, found while writing this document)

| | |
|---|---|
| Asset | The URL policy's meaning, in both directions |
| STRIDE / OWASP | Elevation of Privilege (a prohibited host is reachable) and Denial of Service (an allowed host is unreachable) / A01:2021 Broken Access Control |
| Evidence | **Measured** in headless Chrome against the reserved `.test` domain, so no real host was contacted. Results below |
| Likelihood / Impact | Low to medium: it needs a SiteRule with a non-ASCII host name / Medium: in the bypass direction, a prohibited site is reachable by page navigation |
| Mitigation | Convert both the SiteRule patterns and the URL to the ASCII (IDNA, UTS #46) form before matching in `SecurityWatchdog._is_url_match`, the way Chrome does |
| **Status** | **Open.** The false-block half was **introduced by my feature**. The bypass half predates it, and the feature did not close it |

The four cases I ran, and what each one shows:

| Case | Policy | What happened | Interpretation |
|---|---|---|---|
| 1 | `allowed_domains=['bücher.test']`, agent navigates to `http://bücher.test/` | The pre-check passed the Unicode URL. Chrome then paused `http://xn--bcher-kva.test/`, the policy rejected it, and the agent was told "Navigation to http://xn--bcher-kva.test/ blocked by security policy" | **An allowed site is blocked** |
| 1b | Same as case 1, with `intercept_navigation_requests=False` | The request went out and failed only at DNS | The old behaviour allowed it, so case 1 is a regression from my feature |
| 2 | `prohibited_domains=['bücher.test']`, page script navigates to `http://bücher.test/page` | The policy saw `http://xn--bcher-kva.test/page`, allowed it, and the request went out | **A prohibited site is reachable** |
| 3 | Same rule, agent navigates to `http://xn--bcher-kva.test/` | Allowed, and the request went out | Same bypass, by the agent |

The cause is the same as every bug in §7.5: the policy matches text using different canonicalisation
rules from the component that makes the request. My unit tests use ASCII hosts only, so they could
not catch it.

#### T5: Default-on telemetry carries task content (new)

| | |
|---|---|
| Asset | Task text, every URL visited, the actions taken (including typed text that is not a Secret), and the final answer |
| STRIDE / OWASP | Information Disclosure / A04:2021 Insecure Design |
| Evidence | **Read.** `ANONYMIZED_TELEMETRY` defaults to true (`config.py:58`). At the end of a run, `Agent` sends `task`, `action_history`, `urls_visited`, `final_result_response` and more (`agent/service.py:2242` to `:2273`). `ProductTelemetry._direct_capture` forwards every field to PostHog at `https://eu.i.posthog.com`, keyed by a persistent `device_id` file (`telemetry/service.py:22`, `:23`, `:117`). Secrets passed through `sensitive_data` appear only as placeholders. Everything else is sent as written |
| Likelihood / Impact | High (it is the default) / Medium to high, depending on what the task contains |
| Mitigation | Send only counts and timings by default (steps, tokens, duration, success), and make content fields opt-in |
| **Status** | **Open.** I have not searched the issue tracker for a report. There is a possible interaction with my feature that I have not tested end to end: after a page-initiated block the tab keeps the attempted URL (§9.6), so an exfiltration URL may still reach `urls_visited` and therefore the telemetry |

### 7.5 The recurring defect class

In A5 I traced two upstream security bugs and an open third one to one cause: trust decisions are
made by matching text against a policy, using rules that differ from those of the component that
resolves and fetches the address.

| When | Instance | Fix |
|---|---|---|
| 2025-05 | CVE-2025-47241: `https://allowed.com@evil.com` passed the allow-list (*reported*) | Read `urlparse(...).hostname` (PR #1561) |
| 2026-05 | Decimal, hex and octal IPv4 forms defeated `block_ip_addresses` (*reported*) | Mirror WHATWG canonicalisation (PR #4866) |
| 2026-10 | `*google.com` matched `evilgoogle.com` (PR #6070, *reported*; reproduced in A7) | My A7 fix: anchor host globs at a domain boundary (`security_watchdog.py:265`) |
| 2026-12 | **T4, in my own feature:** Unicode SiteRules versus Chrome's punycode hosts (*measured*) | Not fixed |

A5 recommended the structural fix: "decide at the point the request is made, using the host the
browser itself resolved". The feature does exactly that, and it worked for the encoding tricks
(case 4 in §7.1: decimal IPv4 was canonicalised by Chrome and blocked). It also showed the other side
of the same coin. When the browser's canonical form is the input, the **policy's own patterns** must
be canonicalised too, or the disagreement simply moves from the attacker's URL to the developer's
configuration.

### 7.6 Supply chain

From A5 (`docs/supply-chain.md`, `docs/sbom.json`). The feature changes none of it.

- **SBOM:** CycloneDX 1.6, 237 components, generated from the project's own virtual environment
  (*measured*). 37 direct dependencies in `pyproject.toml`. `uv.lock` resolves 403 packages across all
  extras.
- **Advisories:** 22 of 237 packages carry at least one OSV advisory (*measured*).
- **Reachable:** pypdf 6.15.0, GHSA-5jq2-8x83-x246 / CVE-2026-102994, high severity, availability
  only. The call path is `Tools.read_file` (`tools/service.py:1798`) to `FileSystem.read_file` to
  `pypdf.PdfReader` (`filesystem/file_system.py:704`), on a PDF a page can make the agent download
  (*read*).
- **Not reachable:** PyJWT, urllib3, cryptography and starlette have advisories but are never
  imported by `browser_use`.
- **Provenance:** trusted publishing through GitHub OIDC is in place. No build attestations are
  published: PyPI reports `provenance: null` for 0.13.14 (*measured* in A5). Recommendation: emit PEP
  740 attestations, about one hour of release-pipeline work.
- **The feature adds no dependency.** It reaches Chrome's `Fetch` domain through `cdp-use`, which was
  already a direct dependency.

### 7.7 Controls implemented, and the feature's security implications

| Control | Commit | Where | Closes |
|---|---|---|---|
| Turn off screenshots while secrets are set | `162dd8440` (A5) | `agent/service.py:318` | T1, M3 |
| Anchor host globs at a domain boundary | `06bf61b1e`, `67b3e09d0` (A7) | `security_watchdog.py:265` | The `*google.com` bypass (M1) |
| Enforce the URL policy before the request is sent | `a5c8d7db9` (the feature) | `session.py:930` to `:1181` | T2, M2, for top-level pages |

**The feature's security implications:**

- **New entry point? No.** It opens no port, listener or input. It consumes events Chrome sends over
  the existing crossing 3 connection. It does add a **new trust dependency**: the decision now rests
  on the URL and `frameId` that Chrome reports. That is the right zone to trust, since Chrome is the
  component that sends the request, but it is also what makes T4 possible.
- **New asset? No.** Nothing new is persisted. The paused request's URL and headers are used in
  memory. The blocked URL is logged, as it was before.
- **Fail-closed paths:**
  - a policy check that raises blocks the request (`session.py:1129`)
  - a frame that cannot be identified counts as top level (`:1175`)
  - every paused request is resolved in a `finally` (`:1130`)
- **Fail-open paths:** if Chrome refuses `Fetch.enable`, page-initiated navigation is not checked.
  A warning is logged and agent navigation is still pre-checked. This path has no test (§9.6).
- **New failure mode: availability.** Every top-level navigation now waits on the Python event loop.
  If the loop stalls, pages hang. A policy that raises is tested and does not hang. A stalled loop is
  not tested.

---

## 8. Global and Cultural Impact

Every claim here is backed by the repository, its history or my own measurements. Where I could not
find evidence, I say what I searched.

### 8.1 Who actually uses it

**Contributors are international, and the core is in the US and Europe.** On the 0.x base there are
7,097 non-merge commits by 422 distinct author names (*measured*, `git log`). Their recorded timezone
offsets:

| Offset | All commits | Since 2025-12 | Plausible region |
|---|---|---|---|
| -0700 / -0800 | 3,100 / 731 | 496 / 293 | US Pacific, summer and winter time |
| +0200 / +0100 | 1,004 / 605 | 4 / 13 | Central Europe, summer and winter time |
| +0000 | 627 | 467 | UTC: UK, Portugal, CI bots, machines set to UTC |
| +0800 | 310 | 92 | China, Singapore, Taiwan, Western Australia |
| +0530 | 238 | 46 | India |
| -0400 / -0500 | 238 / 99 | 54 / 76 | US Eastern |

These numbers are only as good as each author's clock setting. The trend is real, though: European
offsets almost vanish in the last year, while +0000 grows.

**Users write in more than English.** The project history contains fixes for users in non-English
locales:

- Issue #4673 (fixed by #4690): on Chinese Windows (GBK, code page 936), Chrome profile names such as
  `用户1` were decoded as mojibake.
- Issue #3090 (fixed by #3878): Chinese, Japanese and emoji text was saved as `\u4f60` escapes in the
  conversation history.
- Issue #4818: typing the German `ß` aborted the input action with a `TypeError`.

All three are *read* from commit messages. Among the 16 provider packages are DeepSeek (a Chinese
provider) and Ollama (local models).

**The project presents itself in English only.** There is one `README.md` in English, and no
translation or locale files: I searched for `*.po`, `*.mo`, `locale*`, `*i18n*` and `translations`
and found none. I did not query PyPI download statistics, which have no country breakdown in their
public API.

**Platforms.** The package and install workflows run on Ubuntu, macOS and Windows
(`.github/workflows/package.yaml`, `install-script.yml`). The test suite runs **only on
`ubuntu-latest`** (`test.yaml`, four jobs).

**Sectors.** Nothing in the repository names a hospital, bank, school or government deployment. The
capabilities, though, mean it routinely handles credentials and personal data whatever the sector:
`sensitive_data` for logins, saved cookies and storage state, form filling and file upload. The
README points to the company's terms and privacy policy for its hosted services.

### 8.2 What it assumes about them

| # | Assumption | Where it lives | Evidence |
|---|---|---|---|
| A1 | **The working language is English** | The system prompts, `agent/system_prompts/system_prompt.md:11` to `:14` ("Default working language: English. Always respond in the same language as the user request"). Every error string the model reads is an English literal, including my own "blocked by security policy" | *Read.* The prompt adapts the model's replies to the user's language, but the scaffolding stays English |
| A2 | **The keyboard is a US layout** | `DefaultActionWatchdog._get_char_modifiers_and_vk` and `_get_key_code_for_char` (`browser/watchdogs/default_action_watchdog.py:1219`, `:1296`), duplicated in `actor/element.py:747` and `:824`, and `actor/utils.py:98` ("US keyboard layout") | *Read*, plus #4818: `ß` crashed typing until a fallback was added. Key codes for non-US characters are approximations; the comment in that fix says so |
| A3 | **Text files are in the operating system's default encoding** | 10 `open()` calls with no `encoding=` (*measured* with ruff rule `PLW1514`), 5 of them in `config.py`, including the read of `config.json` at `:331` | *Measured.* I took a UTF-8 `config.json` containing `bücher.de` and `C:/Users/张伟/Downloads`. Decoded as Japanese Windows (cp932) it raises `UnicodeDecodeError`, which `config.py:354` turns into "overwrite with defaults" (T3). Decoded as cp1252 or GBK it silently yields wrong characters. My own full test run on Windows failed on "charmap" encoding errors from emoji output (§9.5) |
| A4 | **The machine is POSIX** | CI tests only on Ubuntu. Parts of the integrations raise "Browser Use Bash currently requires a POSIX host with /bin/bash" | *Measured:* 6 of my 43 Windows test failures. History: #4165 (`/tmp` hard-coded), #4530 and #5552 (Windows daemon and CLI fixes) |
| A5 | **The user has a paid, always-on cloud AI account** | The model layer and the examples. `examples/getting_started/` shipped with `ChatBrowserUse`, which needs a paid plan | *Measured* in A2: 403 "Free tier accounts are not allowed", a 402 on prepaid DeepSeek, Gemini's free tier capped at 5 requests a minute, and retired Gemini models still listed in `VerifiedGeminiModels`. A screenshot every step needs bandwidth too. A local route exists (`llm/ollama/`) but is not the default |
| A6 | **Hosts are written in ASCII** | `SecurityWatchdog._is_url_match` compares strings without IDNA conversion | *Measured* (T4) |
| A7 | **"Today" is the machine's local date** | `agent/prompts.py:372`: `Today:{datetime.now().strftime("%Y-%m-%d")}` | *Read.* ISO format, which is locale-neutral, but there is no timezone: an agent on a UTC server serving a user in UTC+9 says "today" is yesterday for the first nine hours of the user's day |
| A8 | **Pages are accessible** | `ClickableElementDetector.is_interactive` reads accessibility-tree properties first (`dom/serializer/clickable_elements.py`) | *Measured* in my A7 characterization tests: a disabled button is not clickable, and a `div` carrying `aria-checked` is. The agent works best on pages that are accessible to screen readers too |

### 8.3 Who it serves badly

**Developers on Windows whose system code page is not UTF-8, above all in Chinese, Japanese and
Korean locales.** Here is precisely why:

1. Python's `open()` without `encoding=` uses the Windows ANSI code page: 936 (GBK) in mainland China,
   932 in Japan, 949 in Korea, 1252 in Western Europe and the US.
2. browser-use writes JSON and reads it back. Chrome writes its own files in UTF-8.
3. Every locale bug in §8.1 except #4818 is this class, found and fixed one call site at a time, and
   reported by users and contributors rather than by CI. CI never runs the tests on Windows (A4).
4. Ten call sites remain. One of them reads the file that holds `allowed_domains`, and on failure it
   overwrites that file with an unrestricted profile (A3, T3).
5. I hit the same class myself: my Windows run of the full suite failed on "charmap" errors, and
   while writing this document my own diagnostic script crashed printing `ü` to a cp1252 console.

### 8.4 Where the assumptions live

Located on the logical architecture diagram (§4.2):

| Assumption | Layer | Bug or redesign? | Cost to change |
|---|---|---|---|
| A1 English scaffolding | Decision layer (prompt files) and error strings in every layer | Prompt: a bug-sized change. Error strings: spread across layers, and agents and users match on the English text (my feature's tests do too) | Prompt: small. Messages: medium, because they are effectively an API |
| A2 US keyboard | Browser layer (`DefaultActionWatchdog`) and `actor/`, duplicated three times | A contained redesign: the layout table should be data, chosen per session | Medium |
| A3 Default encoding | Cross-cutting (`config.py`, `telemetry/`, `sync/`, `sandbox/`) | A bug class, not a redesign: each site is a one-line fix, and a lint rule stops new ones | Small (§8.7) |
| A4 POSIX | Outside the runtime: CI configuration (`test.yaml`) and the integrations | Process | Small to add a Windows job; ongoing cost to keep it green, since 43 tests fail today |
| A5 Paid cloud model | Model layer and examples | Not a redesign: Ollama exists. The defaults and examples steer people to paid services | Small for the examples |
| A6 ASCII hosts | Browser layer (`SecurityWatchdog._is_url_match`) | A bug, one function | Small |
| A7 Local date | Decision layer (`agent/prompts.py:372`) | A bug | Small |
| A8 Accessible pages | Page layer (`dom/serializer/`) | Inherent to the design: the agent reads the page the way assistive technology does | Not worth changing. It aligns incentives with accessibility |

### 8.5 Legal and regulatory reach

- **GDPR.** Applies plausibly, in two places.
  - *Deployers* who point the agent at pages with EU residents' personal data are controllers, and
    the agent sends that data to model providers, often outside the EU.
  - *The library itself:* default-on telemetry (T5) sends task text, URLs and final answers to
    PostHog under a persistent device identifier. Pseudonymous data is still personal data under
    GDPR (Recital 26). The name `ANONYMIZED_TELEMETRY` does not make the content anonymous. Hosting
    on PostHog's EU instance addresses data transfer, not consent or minimisation. The opt-out is
    one environment variable that a typical user never sees. I am not a lawyer; this is the part
    of the codebase I would show one first.
- **EU Cyber Resilience Act.** Its vulnerability-reporting obligations have applied since
  2026-09-11, and the rest applies from 2027-12-11. Free software supplied outside a commercial
  activity is excluded. browser-use is developed by a company that sells cloud services and builds
  "OSS-to-cloud conversion" into the library (commit `eeb767ef1`, #4646: UTM tracking and cloud
  nudges). So it plausibly falls under either the manufacturer or the lighter open-source-steward
  regime. Its existing GitHub security advisory process (the CVE and advisories in §7.5) is the kind
  of vulnerability handling either regime expects. My fork is non-commercial coursework and out of
  scope.
- **Accessibility law (WCAG via Section 508, EN 301 549, the European Accessibility Act).** These
  regulate user interfaces of ICT that is procured or sold to consumers. browser-use 0.x is a Python
  library with a command-line interface, so the obligations fall on products built on it, not on
  the library. I found nothing in the repository that tests the CLI with a screen reader.
- **EU AI Act.** A general browser agent is not a high-risk system in itself. A deployer using it
  for, say, screening job applicants would be in an Annex III area, and the obligations would be
  theirs.
- **The license.** MIT: anyone may reuse it, provided the copyright notice stays. My fork keeps
  `LICENSE` intact. Upstream also requires a Contributor License Agreement before merging a PR,
  which I would have to sign to contribute the feature.

### 8.6 My own feature

**Who it helps:** developers and operators who set a URL policy and run agents on content they do
not control. Before the change, their allow-list stopped the agent from reading a disallowed page but
not from sending to it.

**Who it does not reach:**

- **Anyone who never sets a URL policy.** Interception is off without one, by design.
- **Users of non-ASCII domain names**, who are actively harmed: an allowed `bücher.test` is blocked
  and a prohibited one is reachable (T4, *measured*). That is a German, Chinese, Arabic or Russian
  domain owner's everyday case, and I did not think of it while building.
- **Remote browsers that refuse `Fetch.enable`.** They get a warning and the weaker pre-check only,
  and that path is untested.
- **People on slow links to a remote browser.** Every top-level navigation now makes a round trip
  from Chrome to Python and back. Locally that costs nothing measurable. Over a slow link to a remote
  browser, each navigation pays one more round trip. **I did not measure it.**

**What I assumed while building:**

- host names are ASCII (every test uses `localhost` and `127.0.0.1`)
- the browser is local Chrome on a fast loopback connection
- English error text is fine, because the model reads it
- my tests would run in CI (they have only ever run on my Windows laptop, and CI is Linux-only)

**Different language, slower connection, screen reader?**

- *Language:* the error the agent reads is English. A multilingual model probably copes, but I do
  not know, because I did not test a non-English task. For non-ASCII domains it does not work (T4).
- *Slower connection:* I do not know (above).
- *Screen reader:* the feature has no interface of its own. The page it leaves behind is Chrome's own
  error page, which Chrome localises and makes accessible.

### 8.7 One thing worth fixing

**Enable ruff's `PLW1514` (unspecified-encoding) rule and fix the 10 call sites it reports by passing
`encoding='utf-8'`.**

- **Why this one:** it has the best evidence of anything in §8.
  - A recurring bug class with at least four separate upstream fixes (#4690, #3878, #5309, #5359).
  - Ten remaining sites, counted with the project's own pinned linter (ruff 0.12.10).
  - One site sits on the security-relevant `config.json` path.
  - A measured failure under cp932.
  - It serves the group §8.3 identifies.
- **Where it goes:** the cross-cutting layer (`config.py`, `telemetry/service.py`, `sync/auth.py`,
  `sandbox/sandbox.py`), plus one line of build configuration in `pyproject.toml`. `PLW1514` is a
  preview rule in this ruff version: without preview mode, ruff reports "Selection `PLW1514` has no
  effect" (*measured*). It needs `preview = true` together with `explicit-preview-rules = true` and
  the rule selected by name. That avoids switching on every other preview rule.
- **What it costs:** one small PR (ten one-line edits and two configuration lines), about an hour
  including a review. No behaviour changes on machines that are already UTF-8. Existing
  `config.json` files are safe, because `json.dump` writes ASCII by default. After that, the lint
  rule stops new instances for free.
- **What it does not fix:** Windows is still untested in CI. Adding a Windows job running
  `tests/ci/security` would be the natural second step, at the ongoing cost of keeping it green.

---

## 9. Testing

### 9.1 What the project's testing history told me

- **Real browsers, no mocks.** `CLAUDE.md` forbids mocking anything except the LLM. Tests serve their
  own pages with `pytest-httpserver`, and remote URLs are not allowed. That makes tests realistic and
  slow: my Windows run of `tests/ci` took 18 minutes (§9.5).
- **126 test files in `tests/ci`** (127 under `tests/`). CI runs them file by file in a matrix, on
  Ubuntu only.
- **No coverage tooling.** There is no `pytest-cov` or `coverage` in `pyproject.toml` and no
  coverage step in CI. The default `addopts` include `-x`, so a local run stops at the first failure.
  My first coverage attempt in A7 halted after 88 tests and looked complete.
- **Security fixes arrive with regression tests.** CVE-2025-47241's fix came with a 21-line test. The
  IPv4 fix (#4866) came with 194 lines of tests. That is the convention my feature followed.
- **The handler registration order** that caused T2 was specified only by the sequence of two
  method calls, and no test pinned it. That was the gap A7 predicted, and the feature landed in it.

### 9.2 TDD evidence

**A7: Red, Green and Refactor as separate commits** (the `*google.com` bypass):

| Phase | Commit | What happened |
|---|---|---|
| Characterize | `57aacefff` | 54 tests for three core modules that had no tests: `ClickableElementDetector.is_interactive`, `BaseWatchdog.attach_handler_to_session`, `_is_sensitive_input`. No test anywhere referenced any of them before this commit (*measured*, `git grep` at the parent commit) |
| Red | `4a246808f` | `tests/ci/security/test_domain_glob_boundary.py`. Three tests failed: `evilgoogle.com` and `nonegoogle.com` were allowed |
| Green | `06bf61b1e` | 8 lines added to `security_watchdog.py`. 8 of 8 pass. 161 pass across `tests/ci/security` and the characterization files |
| Refactor | `67b3e09d0` | Extracted `_host_is_within_domain` so the boundary rule is stated once. No test changed, and the same 161 pass |

**The feature: Red and Green recorded as output, in one commit.** The system tests were written first
and run against the unchanged code:

```
E   AttributeError: 'BrowserProfile' object has no attribute 'intercept_navigation_requests'
E   AssertionError: the agent navigation reached the disallowed host
E   assert ['/agent', '/favicon.ico'] == []
E   AssertionError: assert ['/agent-tab', '/favicon.ico'] == []
E   AssertionError: assert ['/clicked', '/favicon.ico'] == []
E   AssertionError: assert ['/redirected', '/favicon.ico'] == []
E   AssertionError: assert ['/popup', '/favicon.ico'] == []
=================== 9 failed, 1 passed in 100.51s (0:01:40) ===================
```

The one test that passed checks that allowed pages still load content from other hosts, which should
pass before and after. Green, on the final code:

```
uv run pytest -v tests/ci/security/test_block_before_request.py
======================= 26 passed in 121.61s (0:02:01) ========================
```

**Honest gap:** unlike A7, the feature's red tests and its implementation are in **one commit**
(`a5c8d7db9`). The red phase is evidenced by the recorded output above and on the wiki, not by the
commit history. Next time the red tests get their own commit (§12.1).

**Proving the tests can fail.** I broke the code deliberately twice.

- Removing the line that registers the shared handler made the proxy test fail, with the page hanging
  until the 30-second navigation timeout.
- Undoing a self-review fix made its regression test fail.

### 9.3 Coverage

| Measurement | Result | Source |
|---|---|---|
| Whole project, `tests/ci`, line coverage, A7 | **60.46%** (18,100 of 29,939 statements) | `docs/coverage-before.xml` and `docs/coverage-after.xml` |
| The feature's added statements, `tests/ci/security` | **90.4%** (75 of 83 executed) | *Measured* 2026-12-04: 136 passed in 158 s, then the feature's line ranges extracted from the XML report |
| `security_watchdog.py`, whole file, `tests/ci/security` | 88% | Same run |

**About the A7 pair.** Despite their names, both A7 reports were generated after every A7 commit:

- `coverage-after.xml` at 14:30 and `coverage-before.xml` at 14:44 on 2026-11-12, both after the
  Refactor commit at 14:23
- same source, same statement count, same total

The differences between them are a few lines in `dom_watchdog.py` and `security_watchdog.py`, which
looks like run-to-run variation. They show the project's coverage after A7. They do **not** show what
A7 added.

**Line coverage is a floor, not a score.** coverage.py measured statements, not branches. The two
hardest parts of this code, `is_interactive` and `_is_url_match`, are precedence chains that line
coverage flatters. T4 is the proof: the feature's lines are 90% covered, and it still misjudges every
non-ASCII host.

### 9.4 How the feature is tested

`tests/ci/security/test_block_before_request.py`, 26 tests:

- **11 system tests** in real headless Chrome, against two `pytest-httpserver` instances: `localhost`
  allowed, `127.0.0.1` disallowed. **The disallowed server's request log is the measurement.** An
  empty log is the only proof that nothing left the browser.
- **15 unit tests** with no browser.

| Acceptance criterion (DESIGN.md) | Test |
|---|---|
| 1. Agent navigation to a disallowed host: zero requests, the error names the policy | `test_navigate_whenUrlIsDisallowed_sendsNoRequestAndNamesThePolicy`, and `..._inNewTab_...` |
| 2. Link click or script navigation: zero requests, no document from that host | `test_pageInitiatedNavigation_toDisallowedUrl_sendsNoRequestAndLeavesTabOffTheHost` [link-click, script-location] |
| 3. Redirect: zero requests, and the agent is told it was blocked | `test_navigate_whenAllowedUrlRedirectsToDisallowedUrl_sendsNoRequestAndNamesThePolicy` |
| 4. Popup: zero requests | `test_popupOpenedByPage_toDisallowedUrl_sendsNoRequest` |
| 5. Allowed pages still load images and iframes from other hosts | `test_allowedPage_embeddingContentFromDisallowedHost_stillLoadsIt` |
| 6. The opt-out restores the old behaviour | `test_navigate_whenInterceptionDisabled_fallsBackToTheAfterTheFactCheck` |
| 7. No URL policy, no interception | `TestSecurityWatchdogRegistersThePolicy::test_attach_withoutAnyUrlPolicy_registersNothing` |
| 8. Authenticated proxies still work | `test_authenticatedProxy_withUrlPolicy_loadsAllowedPagesAndStillBlocksDisallowedOnes` (a local proxy that answers 407 until it gets Basic credentials) |
| Fail closed | `test_pageInitiatedNavigation_whenPolicyCheckRaises_isBlocked` |
| Self-review regression | `test_navigate_afterAnEarlierBlockOnTheSameTab_reportsAnUnrelatedFailureAsItself` |
| 9. The full existing suite passes | **Not met on Windows.** See §9.5 |

### 9.5 The full suite

On Windows 11, Python 3.12, `uv sync --all-extras`, on 2026-11-29 (*measured*):

```
uv run pytest tests/ci
========== 43 failed, 1316 passed, 30 skipped in 1105.56s (0:18:25) ===========
```

None of the 43 failures involves the feature:

- No failure message mentions its code, and all 26 feature tests passed inside the same run.
- The causes are platform and environment problems: a POSIX `/bin/bash` requirement, Windows
  "charmap" encoding errors on emoji output, an invalid Windows temp path, a missing
  `browser-use-terminal` binary, and `'LLM' object has no attribute 'supports_vision'` in the beta
  agent.
- Eleven of the twelve failing files never set a URL policy.

I did not rerun those 43 on the pre-feature code, so this is an argument, not a proof. Pyright
reports 17 errors, none in files the feature changed.

### 9.6 What is still untested

| Gap | Why it matters | Evidence |
|---|---|---|
| **Non-ASCII host names** | T4: wrong in both directions | *Measured* by hand (§7.4), no test |
| **`Fetch.enable` refused** (degraded mode) | The only fail-open path | Lines `session.py:1098` to `:1102` never executed |
| **Re-enabling interception after a reconnect** | A dropped websocket could silently end enforcement | `session.py:2387` never executed |
| A paused request with no `requestId`, or no CDP client | Defensive branches | `:1109`, `:1121` never executed |
| Failure while answering Chrome | Logged at debug level and swallowed | `:1138` to `:1139` never executed |
| The agent's real click action, as opposed to a script `click()` | In headless Chrome, `ClickElementEvent` on a link did not navigate at all, even with no policy. Criterion 2 is tested with script navigation | Inconclusive (DESIGN.md, assumption A5) |
| SOCKS proxies, and authentication on HTTPS `CONNECT` | Only HTTP Basic proxy authentication is tested | |
| A stalled event loop | Pages would hang (§7.7) | |
| Iframe loading right after a click | Failed 2 of 2 times during design, unexplained. The test loads the iframe after a navigation instead | DESIGN.md, assumption A2 |
| **Any OS other than Windows** | The feature's tests have run only on my laptop | CI is Linux and has never run them |
| Blocked URLs reaching telemetry | T5 interaction | Not tested |

### 9.7 What testing told me about how the project is built

The event bus made the asynchronous parts testable. A `BrowserSession` that is constructed but never
started is exactly the disconnected state the watchdog circuit breaker guards, so A7 needed no mocks.
The opposite also held: anything specified by **order** (handler registration, precedence chains in
`is_interactive`) was specified nowhere except in the order itself. The feature's most important
property, deciding before the request, is now pinned by tests that measure the disallowed server's
log, not by a comment about order.

---

## 10. Activity and State Diagrams

**Note on provenance.** The Week 12 activity and state diagrams were not committed to this fork or
its wiki, so I could not update them. The four diagrams below were drawn for this document from the
code at the baseline. They describe the behaviour the feature changed.

### 10.1 Activity: deciding one paused request

Swimlanes are Chrome, `BrowserSession` and the URL policy. Every path ends in exactly one of
`continueRequest` or `failRequest`. That is the reliability requirement in §2.7, enforced by a
`finally` (`session.py:1130`).

<!-- diagram: 16-activity-paused-request -->
```mermaid
flowchart TB
    subgraph CH["Chrome"]
        A1(["A top-level navigation starts:<br/>agent, link, script, redirect or popup"])
        A2["Pause the document request<br/>before sending it"]
        A3["Send the request"]
        A4["Commit Chrome's blocked error page<br/>net::ERR_BLOCKED_BY_CLIENT"]
        A5(["Page loads"])
        A6(["Navigation ends on the error page"])
    end
    subgraph BS["BrowserSession"]
        B1["_on_fetch_request_paused:<br/>schedule _resolve_paused_request"]
        B2{"Interception active and<br/>resourceType is Document?"}
        B3{"_is_top_level_frame(frameId)?"}
        B4["Fetch.continueRequest"]
        B5["Fetch.failRequest(BlockedByClient)"]
        B6["Remember frameId and URL, log,<br/>publish BrowserErrorEvent(NavigationBlocked)"]
    end
    subgraph POL["URL policy: SecurityWatchdog._is_url_allowed"]
        P1{"Allowed?"}
    end

    A1 --> A2 --> B1 --> B2
    B2 -- "no" --> B4
    B2 -- "yes" --> P1
    P1 -- "allowed" --> B4
    P1 -- "rejected" --> B3
    P1 -- "raised: fail closed" --> B5
    B3 -- "no: an iframe" --> B4
    B3 -- "yes, or unknown: fail closed" --> B5
    B4 --> A3 --> A5
    B5 --> B6 --> A4 --> A6
```

### 10.2 Activity: the agent's `navigate` action, end to end

<!-- diagram: 17-activity-navigate-action -->
```mermaid
flowchart TB
    S(["Tools.navigate(url)"]) --> D1["Dispatch NavigateToUrlEvent"]
    D1 --> H1["BrowserSession.on_NavigateToUrlEvent"]
    H1 --> Q1{"Interception active?"}
    Q1 -- "no: no policy, or opted out" --> NAV
    Q1 -- "yes" --> Q2{"Policy allows the URL?"}
    Q2 -- "no" --> E1["raise ValueError:<br/>blocked by security policy"]
    Q2 -- "yes" --> NAV["Choose or create the tab,<br/>Page.navigate, wait for load"]
    NAV --> Q3{"Navigation failed?"}
    Q3 -- "no" --> OK(["ActionResult: navigated"])
    Q3 -- "yes" --> Q4{"ERR_BLOCKED_BY_CLIENT and<br/>this tab has a recorded block?"}
    Q4 -- "yes: a redirect was blocked" --> E2["raise ValueError naming<br/>the URL actually blocked"]
    Q4 -- "no" --> E3["re-raise the network error"]
    E1 --> R1(["ActionResult(error):<br/>blocked by security policy"])
    E2 --> R1
    E3 --> R2(["ActionResult(error):<br/>navigation failed"])
```

The recorded block is removed from `_blocked_navigations` before the `ERR_BLOCKED_BY_CLIENT` check,
whatever the outcome (`session.py:1046`). That is the self-review fix: an old block can no longer
relabel an unrelated failure.

### 10.3 State: the life of a top-level NavigationRequest

**After the feature:**

<!-- diagram: 18-state-navigation-request -->
```mermaid
stateDiagram-v2
    [*] --> Requested : agent, page, redirect or popup opens a URL
    Requested --> Rejected : agent origin and the pre-check fails
    Requested --> Paused : Chrome pauses the document request
    Paused --> Deciding : BrowserSession asks the policy
    Deciding --> Continued : allowed, or an iframe
    Deciding --> Failed : rejected top-level frame, or the check raised
    Continued --> Sent
    Sent --> Paused : the response redirects, so the next hop pauses again
    Sent --> Loaded
    Failed --> ErrorPage : Chrome shows ERR_BLOCKED_BY_CLIENT
    Rejected --> [*]
    Loaded --> [*]
    ErrorPage --> [*]
```

**Before the feature**, for comparison. This is the behaviour I measured on commit `67b3e09d0`:

<!-- diagram: 19-state-navigation-request-before -->
```mermaid
stateDiagram-v2
    [*] --> Sent : any origin, nothing checked yet
    Sent --> Loaded
    Loaded --> CheckedLate : agent navigation only, SecurityWatchdog runs after the load
    Loaded --> PopupClosed : popup, the new tab is closed afterwards
    Loaded --> [*] : link, script or redirect, never checked
    CheckedLate --> AboutBlank : URL rejected, the tab is reset
    CheckedLate --> [*] : URL allowed
    AboutBlank --> [*]
    PopupClosed --> [*]
```

Every path in the old diagram passes through **Sent**. In the new one, a disallowed top-level request
can never reach **Sent**. That is the feature in one sentence.

### 10.4 State: the session's interception mode

<!-- diagram: 20-state-interception-mode -->
```mermaid
stateDiagram-v2
    [*] --> NoPolicy : BrowserSession created
    NoPolicy --> PolicyRegistered : SecurityWatchdog attaches and a URL policy is configured
    NoPolicy --> HandlerOnly : connect, no URL policy
    PolicyRegistered --> OptedOut : connect, intercept_navigation_requests is False
    PolicyRegistered --> Intercepting : connect, Fetch.enable succeeds
    PolicyRegistered --> Degraded : connect, Fetch.enable refused
    Intercepting --> Intercepting : reconnect, interception set up again
    Degraded --> Intercepting : reconnect, Fetch.enable succeeds
    HandlerOnly --> [*] : stop or kill
    OptedOut --> [*] : stop or kill
    Intercepting --> [*] : stop or kill
    Degraded --> [*] : stop or kill

    note right of HandlerOnly
        The requestPaused handler exists only
        to continue proxy-authentication pauses
    end note
    note right of Degraded
        Agent navigation is still pre-checked.
        Page navigation is not. Untested.
    end note
```

---

## 11. Architecture Decision Records

All five use the same format. ADR-1 to ADR-4 are decisions I made building the feature. ADR-5 is
from the design patterns assignment. The longer reasoning, with measurements, is in `docs/DESIGN.md`
(whose header still reads "Proposed, before implementation"; its Revisions 1 to 3 record what
happened). These records are the current status.

### ADR-1: Enforce the URL policy inside Chrome, with CDP request interception

- **Status:** Accepted, implemented in `a5c8d7db9`
- **Date:** 2026-11-23

**Context.** With `allowed_domains` set, I measured requests reaching the disallowed server in four
cases:

- agent navigation (checked only after the page loaded)
- link clicks and page scripts (never checked)
- redirects (checked against the requested URL, not the final one)
- popups (the tab was closed only afterwards)

There were three separate causes: handler order on the bus, page-initiated navigation never producing
a `NavigateToUrlEvent`, and `NavigationCompleteEvent.url` reporting the requested URL. Any fix had to
cover the routes a browser takes on its own, not only the agent's.

**Decision.** When a URL policy exists, enable CDP `Fetch` once on the browser-level client, for
`Document` requests at the `Request` stage. Decide each paused request with the existing
`_is_url_allowed`, then continue it or fail it with `BlockedByClient`. Also pre-check agent
navigation in `BrowserSession.on_NavigateToUrlEvent` before any CDP command, because that is the
only layer that sees `javascript:` and `chrome://` URLs. Add
`BrowserProfile.intercept_navigation_requests = True` as an opt-out.

**Alternatives considered**

| Alternative | Why rejected |
|---|---|
| Reorder the handlers so `SecurityWatchdog` runs first | Fixes only agent navigation, one route of four. **Kept** as the pre-check, because it is the only gate for non-network URLs |
| Check in `Tools` before each navigating action | Same coverage gap, repeated per action, and puts security policy in the action layer |
| Chrome enterprise policies or a filtering proxy | Policies cannot be set per session. A proxy adds a process and a port, conflicts with users' own proxies, and moves enforcement out of reach of `_is_url_allowed` |
| Intercept every request type | Every image, script and XHR would round-trip to Python, and blocking subresources would break real pages (ADR-3) |

**Consequences**

- Good: zero requests reach a disallowed host on all four routes (§9.4). The policy logic is defined
  once. Decisions use Chrome's canonical URL, which defeats encoding tricks (§7.5).
- Bad: decisions use Chrome's canonical URL, which **breaks non-ASCII SiteRules** (T4). I did not
  foresee that.
- Bad: every top-level navigation now depends on the Python event loop answering (§7.7).
- Bad: if Chrome refuses `Fetch.enable`, the session falls back silently apart from a warning, and
  that path is untested.

### ADR-2: One `Fetch.requestPaused` handler, owned by `BrowserSession`, with the policy passed in as a callable

- **Status:** Accepted. Flagged for revision on 2026-11-29 (see the last alternative)
- **Date:** 2026-11-23

**Context.** My first design had `SecurityWatchdog` register its own `requestPaused` listener, as five
other watchdogs register theirs. Testing the assumption before building showed it was impossible:
`cdp-use`'s `EventRegistry.register` stores one callback per event (`self._handlers[method] =
callback`), and every CDP session shares the root client. Proxy authentication already registered a
"continue everything" handler, so a second registration would silently replace it, and whichever ran
last would decide for both. With proxy credentials set, the surviving handler also receives every
subresource.

**Decision.** `BrowserSession` registers the only handler (`_setup_request_interception`), after
proxy authentication. That handler resolves every paused request on every path. `SecurityWatchdog`
supplies a plain `Callable[[str], bool]` through `set_navigation_request_policy`. Proxy
authentication keeps its `authRequired` handler and loses its own `requestPaused` handler.

**Alternatives considered**

| Alternative | Verdict |
|---|---|
| `SecurityWatchdog` registers its own listener, like its neighbours | Impossible: registrations silently replace each other |
| A request-interception service (Pure Fabrication) that owns `Fetch` and lets several clients register decisions | The cohesive design. Deferred, because it meant moving proxy-authentication code that had no tests |
| The session imports and calls `SecurityWatchdog` directly | Adds an edge to the existing session/watchdog import cycle (§4.4). The callable avoids it |
| **Its own CDP connection for interception**, as upstream 1.0's `Guard` does | **Not considered at the time.** Found afterwards, while researching prior art. It avoids the single-handler limit entirely, leaves proxy authentication untouched, and cannot be turned off by anything sent on the agent's own connection. **It is better, and it is what I would choose now** |

**Consequences**

- Good: CDP client management is back in `session.py`, as the project's `CLAUDE.md` asks. The
  session does not depend on the watchdog class. There is one place for future interceptors.
- Bad: untested proxy-authentication code had to change. A regression test with a password-protected
  proxy now guards it, but SOCKS and HTTPS `CONNECT` authentication are not covered.
- Bad: `BrowserSession`, already the least cohesive class, grew by about 130 lines (§5.2).
- Bad: I missed the better alternative. My process (testing assumptions) found what was impossible,
  but not what was possible and better, because I did not look at how upstream had solved it.

### ADR-3: Judge only top-level documents, and leave a blocked tab on Chrome's error page

- **Status:** Accepted
- **Date:** 2026-11-23

**Context.** Chrome pauses subframe documents too. Allowed sites routinely embed frames (video,
payments) and load subresources from CDNs on other hosts. After a page-initiated block, something
has to be on screen.

**Decision**

- Fail a request only if it is a `Document` for a top-level frame: a tab or popup, identified by
  `frameId == targetId` in `_is_top_level_frame`. Unknown frames count as top level. Continue
  iframes and subresources.
- Leave the tab on Chrome's own "blocked" error page rather than resetting it to `about:blank`.

**Alternatives considered**

| Alternative | Why rejected |
|---|---|
| Filter every request type (an egress firewall) | A different feature. Breaks real pages. Upstream's draft #6421 does this as opt-in |
| Also block iframes (as #5857 does) | Breaks embedded content, and the agent cannot navigate an iframe directly, so it does not reopen Misuse Case 1 |
| Reset the blocked tab to `about:blank` (as upstream 1.0 does) | Hides from the agent what happened. Chrome's error page says it was blocked |

**Consequences**

- Good: allowed pages behave exactly as before (criterion 5 is tested).
- Bad: a compromised allowed site, or an embedded iframe, can still send data anywhere with `fetch()`.
  The policy governs navigation, not egress, and the documentation must say so.
- Bad: after a block, Chrome keeps the **attempted** URL as the tab's URL, so the agent's next state
  shows the disallowed URL next to Chrome's error text. My first test checked the tab URL and failed
  for this reason, and now checks the loaded document instead.

### ADR-4: Target the 0.x line after finding upstream's equivalent in 1.0

- **Status:** Accepted
- **Date:** 2026-11-29

**Context.** After building, while looking for the issue the change addressed, I found three things:

- Issue #5815 already reported the gap.
- PR #5857 attempted a similar fix and was never reviewed.
- Upstream had added `Guard` to the 1.0 rewrite on 2026-11-05, with the same browser-level
  `Document` interception and main-frame test, and released it on 2026-11-09. That was before my
  design note.

1.0 deleted `security_watchdog.py`, `profile.py` and the session code my change modifies. My fork's
`main` had already been updated to 1.0. The branch was nearly rebased onto it.

**Decision.** Keep the feature, retarget it to the 0.x line (upstream branches `0.x` and `0.13.x`),
where #5815 is still unfixed. Record the prior art openly (DESIGN.md Revision 3, PR description) and
keep the branch name so submitted links still work.

**Alternatives considered**

| Alternative | Why rejected |
|---|---|
| Abandon the feature | Users on 0.x still have the gap, and the work stands as a fix there |
| Port it to 1.0 | 1.0 already has it |
| Rebase onto my updated `main` | Would have deleted the files the change modifies |

**Consequences**

- Good: an independent design reached the same mechanism, pattern, main-frame test and scope as the
  maintainers' own. That is the best evidence I have that ADR-1 was right.
- Bad: the PR targets a maintenance line with little review attention, next to a stale competing PR.
- Bad: this whole document describes a line upstream is leaving.
- The lesson I am least happy about: reading the issue tracker and upstream `main` **before**
  designing would have shown me `Guard`, and with it ADR-2's better alternative.

### ADR-5: Look up AI providers through a registry of creator functions (Factory Method)

- **Status:** Accepted, implemented in `479072dbd`
- **Date:** 2026-10-08

**Context.** `get_llm_by_name` chose a class with an 8-branch `if/elif` on the provider string, each
branch hard-coding a class and an environment variable, and repeated the provider list by hand in its
error message. `browser_use/llm/` shipped more provider packages than the function could reach.
DeepSeek, Groq, OpenRouter and Ollama could be imported but not resolved from a model string.

**Decision.** Give each provider a creator function `(model, model_part) -> BaseChatModel`, map names
to creators in `_PROVIDER_FACTORIES` (`llm/models.py:144`), look the creator up (`:235`), and build
the error message from the dictionary's keys. Add DeepSeek as a single entry.

**Alternatives considered**

| Alternative | Why rejected |
|---|---|
| Keep the `if/elif` and add branches | The function changes for every provider (violates Protected Variations), and the hand-written list drifts |
| Plugin discovery through package entry points | Removes the edit entirely, but adds packaging metadata and import-time discovery to a library that ships every provider in-tree |
| One factory class per provider (Abstract Factory) | A class hierarchy where a function suffices |

**Consequences**

- Good: adding a provider is one function and one entry, and the error message cannot disagree with
  the registry. The four existing factory tests pass unchanged, as do 100 tests in `tests/ci/models`.
- Bad: it is still a hand-maintained dictionary, so it is not open/closed. Today it has **9 entries
  for 16 provider packages**, so 7 are still unreachable by name. The registry made the gap visible
  but did not close it.

---

## 12. Conclusion

### 12.1 What I would do differently next iteration

1. **Read the issue tracker and upstream `main` before designing, not after.** Twenty minutes would
   have found #5815, #5857 and 1.0's `Guard`. That would have changed ADR-2 and saved Revision 1.
2. **Give interception its own CDP connection** (ADR-2's rejected-by-omission alternative), and leave
   the proxy-authentication code alone.
3. **Canonicalise SiteRule patterns with IDNA** and add one non-ASCII host to every policy test.
   T4 exists because every test host was `localhost` or `127.0.0.1`.
4. **Commit the red tests on their own**, as I did in A7, so the commit history proves the TDD cycle
   instead of a pasted log.
5. **Test the untested paths that matter for security:** `Fetch.enable` refused, and reconnect.
   Coverage named both exactly (§9.6).
6. **Measure coverage before changing anything, and name the files by when they were made.** My A7
   "before" report was generated after the change.
7. **Keep diagram sources from week one.** The use case diagram existed only as an image. The Week 12
   activity and state diagrams were never committed, so this document had to redraw them.
8. **Get the feature's tests running somewhere other than my laptop.** CI is Linux-only and has never
   run them.

### 12.2 How AI assistants changed how I worked

I used Claude Code in VS Code (Claude Sonnet 5 and Opus 5 early in the semester, Opus 5.5 for the
final project) on every assignment that changed code or wrote documents. The full record is
`docs/ai-use-log.md` and the AI sections on each wiki page. The honest summary follows.

**What changed.** The assistant did most of the typing: code, tests, diagrams and the first draft of
most prose, including this document. My work moved to four things:

- choosing what to build (the feature, out of five options it proposed)
- setting the constraints (the contributing guide, the project's `CLAUDE.md`, my own earlier
  analyses)
- checking claims against the code and against real runs
- approving every commit

The volume it made possible is real. The feature, its 26 tests, its design note and its PR
description took one week.

**Where it was wrong.** It was wrong often, and always in the same way: confident output that had
not been run.

- It invented an API (`event_results()`).
- It wrote a glob fix whose condition was too loose.
- It claimed to have written files that did not exist.
- It designed around a CDP listener that cannot coexist with another (ADR-2).
- It missed the better alternative entirely.
- It wrote two wrong test assertions.
- It introduced a bug that self-review caught.
- It overstated the link to issue #5099.
- It nearly rebased onto the wrong branch.

None reached a commit uncaught. Each was caught by running something: a test, a spike, `git status`,
a reread of the diff.

**What I learned from that.** The assistant made verification the job. The practices that caught its
mistakes are exactly the ones this course teaches:

- test the assumption before building on it
- write the failing test first
- measure (an empty request log is proof; a tab URL is not)
- write down what was wrong instead of editing it out

**What I am not comfortable with.** I can explain every decision in this document, but I did not
write most of its sentences. Some findings here were the assistant's, made while drafting: the
coverage reports that were not a before and after, the missing Week 12 diagrams, and the
non-ASCII-host defect in my own feature (T4). I would rather report that than take credit for it.

---

## Appendix A. Diagram sources

Every diagram's Mermaid source is inline above and also in `docs/diagrams/` as a standalone `.mmd`
file, with a rendered `.svg` beside it. **This document is the master copy**:
`docs/diagrams/extract_diagrams.py` writes each block marked `<!-- diagram: NAME -->` to
`docs/diagrams/NAME.mmd`.

To regenerate (requires Node.js; the renderer drives an installed Chrome):

```bash
python docs/diagrams/extract_diagrams.py
npx -p @mermaid-js/mermaid-cli mmdc -i docs/diagrams/NAME.mmd -o docs/diagrams/NAME.svg
```

| File | Section | Kind |
|---|---|---|
| `01-use-case` | §2.2 | Use case diagram |
| `02-ssd-uc4` | §2.6 | System sequence diagram |
| `03-domain-model` | §3.1 | Domain model |
| `04-design-class` | §3.3 | Design class diagram |
| `05-interaction-agent-step` | §3.4.1 | Sequence |
| `06-interaction-session-start` | §3.4.2 | Sequence |
| `07-interaction-agent-navigate-blocked` | §3.4.3 | Sequence |
| `08-interaction-redirect-blocked` | §3.4.4 | Sequence |
| `09-logical-architecture` | §4.2 | Package diagram |
| `10-pattern-strategy` to `13-pattern-factory-method` | §6 | Class diagrams |
| `14-misuse-cases` | §7.1 | Misuse case diagram |
| `15-trust-boundaries` | §7.3 | Trust boundary diagram |
| `16-activity-paused-request`, `17-activity-navigate-action` | §10.1, §10.2 | Activity |
| `18-state-navigation-request`, `19-state-navigation-request-before`, `20-state-interception-mode` | §10.3, §10.4 | State machine |

The PNGs from earlier assignments (`docs/architecture.png`, `docs/domain-model.png`,
`docs/interaction-*.png`, `docs/pattern-*.png`, `docs/misuse-cases.png`, `docs/trust-boundaries.png`)
are superseded by these and kept only as history.

## Appendix B. Sources

**In this repository:**

- `docs/build-notes.md` (A2)
- `docs/domain-model.md`, `docs/ssds.md`, `docs/contracts.md` (A2b)
- `docs/architecture.md`, `docs/interaction-diagrams.md` (A3)
- `docs/design-patterns.md` (A8)
- `docs/misuse-cases.md`, `docs/misuse-cases-fully-dressed.md`, `docs/trust-boundaries.md`,
  `docs/threat-model.md`, `docs/security-bug-history.md`, `docs/supply-chain.md`, `docs/sbom.json` (A5)
- `docs/coverage-before.xml`, `docs/coverage-after.xml` (A7)
- `docs/DESIGN.md`, `docs/PR.md` (the feature)
- `docs/ai-use-log.md`

**On the fork's wiki:** Requirements and Use Cases; SSDs and Operation Contracts; Logical
Architecture; Design Patterns; Security Analysis; Automated testing; Final project: Code Complete.

**Upstream** (all *reported* unless the text says otherwise):

- Issues: #5815, #5293, #5099, #6218, #4673, #3090, #4165
- PRs: #5857, #6421, #6070, #4866, #1561, #4690, #3878, #4818, #5309, #5359, #4646
- Advisories: CVE-2025-47241 / GHSA-x39x-9qw5-ghrf; pypdf GHSA-5jq2-8x83-x246 / CVE-2026-102994

## Appendix C. Glossary

| Term | Meaning |
|---|---|
| CDP | Chrome DevTools Protocol: JSON-RPC over a websocket, used to drive Chrome |
| `Fetch` domain | The part of CDP that can pause network requests (`Fetch.enable`, `Fetch.requestPaused`) and continue or fail them |
| Top-level frame | A tab's or popup's main document, as opposed to an iframe. In Chrome its frame id equals its target id |
| URL policy | `allowed_domains`, `prohibited_domains` and `block_ip_addresses` together |
| SiteRule | One entry of the URL policy (domain model, §3.1) |
| NavigationRequest | One attempt to open a URL as a top-level page, whoever started it (domain model, §3.1) |
| Disallowed host | A host the URL policy rejects |
| Watchdog | A `BaseWatchdog` subclass that reacts to browser events on the bus |
| IDN / punycode | An internationalised domain name such as `bücher.de`, and its ASCII form `xn--bcher-kva.de`, which browsers use on the wire |
| Fail closed / fail open | On an error, deny / allow |
