"""
A URL the policy rejects must never reach the network.

`allowed_domains`, `prohibited_domains` and `block_ip_addresses` are enforced by SecurityWatchdog. Before
this change the checks ran after Chrome had already sent the request: an agent navigation raised only
after the page loaded, and clicks, script navigation, redirects and popups were not stopped at all.
See docs/DESIGN.md for the measurements and the design.

Every system test here runs real headless Chrome against two local servers. `localhost` is allowed
and `127.0.0.1` is not, and the disallowed server's request log is the measurement. An empty log is
the only proof that the request did not leave the browser. Tab state after the fact is not.
"""

import asyncio
import base64
import re
import socket
import threading
import urllib.error
import urllib.request
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

import pytest
from cdp_use.cdp.fetch import RequestPausedEvent
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from browser_use.browser import BrowserProfile, BrowserSession
from browser_use.browser.profile import ProxySettings
from browser_use.browser.watchdogs.security_watchdog import SecurityWatchdog
from browser_use.tools.service import Tools

# Long enough for a renderer-initiated navigation or popup to reach the server if it is going to.
SETTLE_SECONDS = 2.0


@pytest.fixture
def disallowed_server() -> Iterator[HTTPServer]:
	"""The host the policy rejects. Every request to it is logged, whatever the path."""
	server = HTTPServer(host='127.0.0.1', port=0)
	server.expect_request(re.compile('.*')).respond_with_data('<h1>disallowed host</h1>', content_type='text/html')
	server.start()
	yield server
	server.clear()
	if server.is_running():
		server.stop()


@pytest.fixture
def allowed_server(disallowed_server: HTTPServer) -> Iterator[HTTPServer]:
	"""The host the policy allows, serving pages that try to reach the disallowed host in each way a browser can."""
	server = HTTPServer(host='localhost', port=0)
	blocked = f'http://127.0.0.1:{disallowed_server.port}'
	server.expect_request('/plain').respond_with_data('<h1>allowed page</h1>', content_type='text/html')
	server.expect_request('/link').respond_with_data(
		f'<a id="out" href="{blocked}/clicked">leave</a>',
		content_type='text/html',
	)
	server.expect_request('/redirect').respond_with_response(Response(status=302, headers={'Location': f'{blocked}/redirected'}))
	server.expect_request('/embeds').respond_with_data(
		f'<h1>embeds</h1><img src="{blocked}/image.png"><iframe src="{blocked}/framed"></iframe>',
		content_type='text/html',
	)
	server.start()
	yield server
	server.clear()
	if server.is_running():
		server.stop()


def requests_to(server: HTTPServer) -> list[str]:
	return [request.path for request, _ in server.log]


@asynccontextmanager
async def browser_allowing_only_localhost(**profile_overrides) -> AsyncIterator[BrowserSession]:
	session = BrowserSession(
		browser_profile=BrowserProfile(allowed_domains=['localhost'], headless=True, user_data_dir=None, **profile_overrides)
	)
	await session.start()
	try:
		yield session
	finally:
		await session.kill()


async def run_in_page(session: BrowserSession, expression: str) -> None:
	"""Run script in the focused tab, marked as a user gesture so window.open is not popup-blocked."""
	cdp_session = await session.get_or_create_cdp_session()
	await cdp_session.cdp_client.send.Runtime.evaluate(
		params={'expression': expression, 'userGesture': True},
		session_id=cdp_session.session_id,
	)


async def loaded_document(session: BrowserSession) -> tuple[str, str]:
	"""Where the focused tab's document actually came from, and its text.

	Not the tab URL: after a blocked navigation Chrome shows its error page at chrome-error://
	but keeps the attempted URL as the tab's URL.
	"""
	cdp_session = await session.get_or_create_cdp_session()
	result = await cdp_session.cdp_client.send.Runtime.evaluate(
		params={'expression': '[location.href, document.body ? document.body.innerText : ""]', 'returnByValue': True},
		session_id=cdp_session.session_id,
	)
	href, text = result['result'].get('value', ['', ''])
	return href, text


# ---------------------------------------------------------------------------
# Public setting
# ---------------------------------------------------------------------------


class TestInterceptNavigationRequestsSetting:
	def test_profile_byDefault_interceptsNavigationRequests(self):
		assert BrowserProfile().intercept_navigation_requests is True

	def test_profile_whenOptedOut_keepsTheValue(self):
		"""Before this change the keyword was silently swallowed, so an opt-out (or a typo) did nothing."""
		assert BrowserProfile(intercept_navigation_requests=False).intercept_navigation_requests is False


# ---------------------------------------------------------------------------
# Acceptance criteria 1-4: the disallowed host receives nothing
# ---------------------------------------------------------------------------


class TestDisallowedNavigationNeverLeavesTheBrowser:
	async def test_navigate_whenUrlIsDisallowed_sendsNoRequestAndNamesThePolicy(self, allowed_server, disallowed_server):
		async with browser_allowing_only_localhost() as session:
			result = await Tools().navigate(
				url=f'http://127.0.0.1:{disallowed_server.port}/agent', new_tab=False, browser_session=session
			)

		assert requests_to(disallowed_server) == [], 'the agent navigation reached the disallowed host'
		assert result.error and 'blocked by security policy' in result.error

	async def test_navigate_inNewTab_whenUrlIsDisallowed_sendsNoRequest(self, allowed_server, disallowed_server):
		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/plain', new_tab=False, browser_session=session)
			await Tools().navigate(
				url=f'http://127.0.0.1:{disallowed_server.port}/agent-tab', new_tab=True, browser_session=session
			)

		assert requests_to(disallowed_server) == []

	@pytest.mark.parametrize(
		'navigation_script',
		[
			pytest.param("document.getElementById('out').click()", id='link-click'),
			pytest.param("window.location.href = document.getElementById('out').href", id='script-location'),
		],
	)
	async def test_pageInitiatedNavigation_toDisallowedUrl_sendsNoRequestAndLeavesTabOffTheHost(
		self, allowed_server, disallowed_server, navigation_script
	):
		"""The attacker-controlled case: the page itself navigates, so no NavigateToUrlEvent exists."""
		blocked_origin = f'http://127.0.0.1:{disallowed_server.port}'
		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/link', new_tab=False, browser_session=session)
			await run_in_page(session, navigation_script)
			await asyncio.sleep(SETTLE_SECONDS)
			document_url, document_text = await loaded_document(session)

		assert requests_to(disallowed_server) == []
		assert not document_url.startswith(blocked_origin), f'tab loaded a document from the disallowed host: {document_url}'
		assert 'disallowed host' not in document_text

	async def test_navigate_whenAllowedUrlRedirectsToDisallowedUrl_sendsNoRequestAndNamesThePolicy(
		self, allowed_server, disallowed_server
	):
		"""The redirect is invisible to the old checks, which only compared the URL that was requested."""
		async with browser_allowing_only_localhost() as session:
			result = await Tools().navigate(
				url=f'http://localhost:{allowed_server.port}/redirect', new_tab=False, browser_session=session
			)

		assert requests_to(disallowed_server) == []
		assert result.error and 'blocked by security policy' in result.error, f'agent was told: {result.error!r}'

	async def test_popupOpenedByPage_toDisallowedUrl_sendsNoRequest(self, allowed_server, disallowed_server):
		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/plain', new_tab=False, browser_session=session)
			await run_in_page(session, f"window.open('http://127.0.0.1:{disallowed_server.port}/popup')")
			await asyncio.sleep(SETTLE_SECONDS)

		assert requests_to(disallowed_server) == []


# ---------------------------------------------------------------------------
# Acceptance criteria 5-6: nothing else changes
# ---------------------------------------------------------------------------


class TestEverythingElseBehavesAsBefore:
	async def test_allowedPage_embeddingContentFromDisallowedHost_stillLoadsIt(self, allowed_server, disallowed_server):
		"""Non-goal: subresources and iframes are not filtered.

		Loaded after a prior navigation on purpose. During design, a continued iframe failed to load
		twice when it followed earlier activity in the same session (DESIGN.md, assumption A2).
		"""
		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/plain', new_tab=False, browser_session=session)
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/embeds', new_tab=False, browser_session=session)
			await asyncio.sleep(SETTLE_SECONDS)

		assert sorted(requests_to(disallowed_server)) == ['/framed', '/image.png']

	async def test_navigate_whenInterceptionDisabled_fallsBackToTheAfterTheFactCheck(self, allowed_server, disallowed_server):
		"""The opt-out restores the previous behaviour exactly: the request leaves, then the agent is told."""
		async with browser_allowing_only_localhost(intercept_navigation_requests=False) as session:
			assert session.browser_profile.intercept_navigation_requests is False
			result = await Tools().navigate(
				url=f'http://127.0.0.1:{disallowed_server.port}/agent', new_tab=False, browser_session=session
			)

		# The page loads (and Chrome then fetches its favicon) before the late check runs
		assert '/agent' in requests_to(disallowed_server)
		assert result.error and 'blocked by security policy' in result.error

	async def test_pageInitiatedNavigation_whenPolicyCheckRaises_isBlocked(self, allowed_server, disallowed_server):
		"""Fail closed: a policy that cannot decide must not let the request through, and must not hang it."""
		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/link', new_tab=False, browser_session=session)

			def broken_policy(url: str) -> bool:
				raise RuntimeError('policy backend unavailable')

			session.set_navigation_request_policy(broken_policy)
			await run_in_page(session, "document.getElementById('out').click()")
			await asyncio.sleep(SETTLE_SECONDS)

		assert requests_to(disallowed_server) == []

	async def test_navigate_afterAnEarlierBlockOnTheSameTab_reportsAnUnrelatedFailureAsItself(self, allowed_server):
		"""Found in self-review: a block left on record must not relabel a later, unrelated failure."""
		with socket.socket() as probe:
			probe.bind(('localhost', 0))
			closed_port = probe.getsockname()[1]  # nothing listens once the socket closes

		async with browser_allowing_only_localhost() as session:
			await Tools().navigate(url=f'http://localhost:{allowed_server.port}/link', new_tab=False, browser_session=session)
			await run_in_page(session, "document.getElementById('out').click()")  # blocked, recorded for this tab
			await asyncio.sleep(SETTLE_SECONDS)
			result = await Tools().navigate(url=f'http://localhost:{closed_port}/', new_tab=False, browser_session=session)

		assert result.error and 'blocked by security policy' not in result.error, result.error


# ---------------------------------------------------------------------------
# Acceptance criterion 8: authenticated proxies keep working
# ---------------------------------------------------------------------------

PROXY_USER, PROXY_PASSWORD = 'proxy-user', 'proxy-pass'


class AuthenticatingProxy:
	"""A minimal HTTP forward proxy that answers 407 until the client sends the expected Basic credentials.

	Exists to exercise the proxy-auth path, which shares the CDP Fetch domain with request interception.
	"""

	def __init__(self) -> None:
		expected = 'Basic ' + base64.b64encode(f'{PROXY_USER}:{PROXY_PASSWORD}'.encode()).decode()
		self.forwarded: list[str] = []
		proxy = self

		class Handler(BaseHTTPRequestHandler):
			def do_GET(self) -> None:
				if self.headers.get('Proxy-Authorization') != expected:
					self.send_response(407)
					self.send_header('Proxy-Authenticate', 'Basic realm="test"')
					self.send_header('Content-Length', '0')
					self.end_headers()
					return
				proxy.forwarded.append(self.path)
				opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
				try:
					with opener.open(self.path, timeout=10) as upstream:
						body = upstream.read()
						status, content_type = upstream.status, upstream.headers.get('Content-Type', 'text/html')
				except urllib.error.HTTPError as error:
					body, status, content_type = error.read(), error.code, 'text/html'
				self.send_response(status)
				self.send_header('Content-Type', content_type)
				self.send_header('Content-Length', str(len(body)))
				self.end_headers()
				self.wfile.write(body)

			def log_message(self, format: str, *args: Any) -> None:
				pass

		self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
		self.port = self.server.server_address[1]
		self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

	def __enter__(self) -> 'AuthenticatingProxy':
		self.thread.start()
		return self

	def __exit__(self, *exc: object) -> None:
		self.server.shutdown()
		self.server.server_close()


class TestProxyAuthenticationStillWorks:
	async def test_authenticatedProxy_withUrlPolicy_loadsAllowedPagesAndStillBlocksDisallowedOnes(
		self, allowed_server, disallowed_server
	):
		with AuthenticatingProxy() as proxy:
			proxy_settings = ProxySettings(
				server=f'http://127.0.0.1:{proxy.port}',
				username=PROXY_USER,
				password=PROXY_PASSWORD,
				bypass='<-loopback>',  # Chrome skips proxies for loopback hosts unless told not to
			)
			async with browser_allowing_only_localhost(proxy=proxy_settings) as session:
				allowed = await Tools().navigate(
					url=f'http://localhost:{allowed_server.port}/plain', new_tab=False, browser_session=session
				)
				_, allowed_text = await loaded_document(session)
				await Tools().navigate(
					url=f'http://127.0.0.1:{disallowed_server.port}/agent', new_tab=False, browser_session=session
				)

		assert allowed.error is None, allowed.error
		assert 'allowed page' in allowed_text
		assert any(path.endswith('/plain') for path in proxy.forwarded), 'the allowed page did not go through the proxy'
		assert requests_to(disallowed_server) == []


# ---------------------------------------------------------------------------
# Unit tests for the pieces (no browser launched)
# ---------------------------------------------------------------------------


def session_with(**profile_settings) -> BrowserSession:
	return BrowserSession(browser_profile=BrowserProfile(headless=True, user_data_dir=None, **profile_settings))


def attach_security_watchdog(session: BrowserSession) -> SecurityWatchdog:
	watchdog = SecurityWatchdog(event_bus=session.event_bus, browser_session=session)
	watchdog.attach_to_session()
	return watchdog


def paused_document(url: str, resource_type: str = 'Document') -> RequestPausedEvent:
	event = {
		'requestId': 'interception-1',
		'request': {'url': url, 'method': 'GET', 'headers': {}, 'initialPriority': 'VeryHigh', 'referrerPolicy': 'no-referrer'},
		'frameId': 'frame-1',
		'resourceType': resource_type,
	}
	return cast(RequestPausedEvent, event)


class TestSecurityWatchdogRegistersThePolicy:
	def test_attach_withoutAnyUrlPolicy_registersNothing(self):
		"""Criterion 7: no policy means no request interception and no cost."""
		session = session_with()
		attach_security_watchdog(session)
		assert session._navigation_request_policy is None
		assert session._navigation_interception_active() is False

	@pytest.mark.parametrize(
		'policy',
		[
			pytest.param({'allowed_domains': ['localhost']}, id='allowed_domains'),
			pytest.param({'prohibited_domains': ['127.0.0.1']}, id='prohibited_domains'),
			pytest.param({'block_ip_addresses': True}, id='block_ip_addresses'),
		],
	)
	def test_attach_withAUrlPolicy_registersTheWatchdogsDecision(self, policy):
		session = session_with(**policy)
		attach_security_watchdog(session)
		decide = session._navigation_request_policy
		assert decide is not None
		assert decide('http://localhost/') is True
		assert decide('http://127.0.0.1/') is False


class TestPreNavigationCheck:
	def test_check_whenUrlIsDisallowed_raisesNamingThePolicy(self):
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		with pytest.raises(ValueError, match='blocked by security policy'):
			session._raise_if_navigation_disallowed('http://127.0.0.1/')

	def test_check_whenUrlIsAllowed_doesNotRaise(self):
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		session._raise_if_navigation_disallowed('http://localhost/page')

	@pytest.mark.parametrize('url', ['javascript:fetch("//127.0.0.1/?d=secret")', 'chrome://settings'])
	def test_check_whenUrlNeverBecomesANetworkRequest_stillRejectsIt(self, url):
		"""Upstream #5099: these never reach Fetch interception, so the pre-check is their only gate."""
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		with pytest.raises(ValueError, match='blocked by security policy'):
			session._raise_if_navigation_disallowed(url)

	def test_check_whenInterceptionDisabled_leavesItToTheAfterTheFactCheck(self):
		session = session_with(allowed_domains=['localhost'], intercept_navigation_requests=False)
		attach_security_watchdog(session)
		session._raise_if_navigation_disallowed('http://127.0.0.1/')


class TestPausedRequestDecision:
	"""The cases that are decided without asking Chrome which frame the request belongs to."""

	async def test_decision_forASubresourceFromADisallowedHost_continuesIt(self):
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		assert await session._should_block_paused_request(paused_document('http://127.0.0.1/a.png', 'Image')) is False

	async def test_decision_forAnAllowedDocument_continuesIt(self):
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		assert await session._should_block_paused_request(paused_document('http://localhost/next')) is False

	async def test_decision_whenInterceptionDisabled_continuesEverything(self):
		session = session_with(allowed_domains=['localhost'], intercept_navigation_requests=False)
		attach_security_watchdog(session)
		assert await session._should_block_paused_request(paused_document('http://127.0.0.1/')) is False

	async def test_decision_forADocumentWithNoFrameId_failsClosed(self):
		session = session_with(allowed_domains=['localhost'])
		attach_security_watchdog(session)
		event = paused_document('http://127.0.0.1/')
		del event['frameId']  # pyright: ignore[reportGeneralTypeIssues]
		assert await session._should_block_paused_request(event) is True
