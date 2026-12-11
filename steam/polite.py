"""A polite HTTP client. Every request of the project goes through it. It does three things:

    1. it says who we are (an honest User-Agent);
    2. it asks robots.txt BEFORE every request, and refuses to send a request that is not allowed;
    3. it waits before every request, and waits much longer when Steam says "429 Too Many Requests".
"""
import time
from urllib.parse import urlencode

import requests

from . import robots
from .settings import BACKOFF, DELAY, SITE, TIMEOUT, USER_AGENT


class NotAllowed(Exception):
    """robots.txt does not allow this URL."""


class PoliteClient:
    """requests, with good manners. (robots_text, session and sleep are only given by the tests.)"""

    def __init__(self, robots_text=None, session=None, sleep=time.sleep):
        """Prepare the client. Nothing is sent yet: robots.txt is downloaded at the first request."""
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.robots_text = robots_text
        self.sleep = sleep

    def check_robots(self, url):
        """Raise NotAllowed if robots.txt forbids this URL. Selenium calls it too, before opening a page."""
        if self.robots_text is None:
            answer = self.session.get(f"{SITE}/robots.txt", timeout=TIMEOUT)
            answer.raise_for_status()             # no robots.txt, no scraping
            self.robots_text = answer.text
        if not robots.allowed(self.robots_text, url):
            raise NotAllowed(url)

    def get(self, url, params=None):
        """Download a URL, politely: robots.txt first, then a pause, then the request.
        If Steam is busy (429 or a server error), try again after 2 min, then 4, 8 and 16 min."""
        self.check_robots(f"{url}?{urlencode(params)}" if params else url)
        for wait in [0] + BACKOFF:
            self.sleep(wait + DELAY)
            answer = self.session.get(url, params=params, timeout=TIMEOUT)
            if answer.status_code != 429 and answer.status_code < 500:
                return answer
            print(f"      Steam answered {answer.status_code}: we wait longer before the next try")
        answer.raise_for_status()                 # still busy after 5 tries: stop with the error
