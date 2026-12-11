"""Step 1: Selenium does what a human does on Steam, and Chrome's network log gives us the hidden search URL.

Why a real browser? The search bar, the filters and the infinite scroll are all drawn by JavaScript:
requests alone never sees them. The scenario (find_search_endpoint, at the bottom):

    home page -> refuse the cookies -> type "open world" + Enter -> click the tag "Open World"
    -> open the "types" block, click "Games" -> remove the text -> sort by name -> scroll
    -> read in the network log which URL the scroll called

The selectors are names, ids and data-* attributes: Steam's class names are generated ("rFKwchjD-WU-")
and change with every release of the site.
"""
import json
import os
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .settings import COUNTRY, GAMES_TYPE, HEADLESS, LANGUAGE, OPEN_WORLD_TAG, SEARCH_TEXT, SITE, TIMEOUT, USER_AGENT

ROWS = (By.CSS_SELECTOR, "#search_resultsRows > a")          # one result row


def make_driver():
    """Start Chrome: honest User-Agent, no images (lighter for Steam), and the network log switched on."""
    options = webdriver.ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1400,1000")
    options.add_argument(f"--user-agent={USER_AGENT}")
    options.add_experimental_option("prefs", {"profile.managed_default_content_settings.images": 2})
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})          # the network log
    if "CHROME_BIN" not in os.environ:
        return webdriver.Chrome(options=options)             # on a laptop: Selenium finds Chrome by itself
    options.binary_location = os.environ["CHROME_BIN"]       # in Docker: the Chromium of the image
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(options=options, service=Service(os.environ["CHROMEDRIVER"]))


def wait(driver):
    """A short name for Selenium's explicit wait: wait(driver).until(a condition)."""
    return WebDriverWait(driver, TIMEOUT)


def refuse_cookies(driver):
    """The cookie banner comes a few seconds AFTER the page and covers the filters. Click "Reject all"."""
    try:
        WebDriverWait(driver, 8).until(EC.element_to_be_clickable((By.ID, "rejectAllButton"))).click()
    except TimeoutException:
        pass                                                 # no banner this time


def wait_for_new_rows(driver, old_first_row):
    """After a filter, Steam REPLACES the rows: wait until the old first row is gone and new rows are there."""
    wait(driver).until(EC.staleness_of(old_first_row))
    wait(driver).until(EC.presence_of_element_located(ROWS))


def search_from_home(driver, client):
    """Open the home page, type the text in the search bar like a human, press Enter."""
    home = f"{SITE}/?l={LANGUAGE}&cc={COUNTRY}"
    client.check_robots(home)                                # robots.txt, before Chrome opens anything
    client.check_robots(f"{SITE}/search/?term={SEARCH_TEXT}")
    driver.get(home)
    refuse_cookies(driver)
    box = wait(driver).until(EC.element_to_be_clickable((By.CSS_SELECTOR, 'input[name="term"]')))
    for letter in SEARCH_TEXT:
        box.send_keys(letter)
        time.sleep(0.1)
    box.send_keys(Keys.ENTER)
    wait(driver).until(EC.presence_of_element_located(ROWS))
    refuse_cookies(driver)                                   # the banner can come back on the new page


def open_types_block(driver):
    """The block "Narrow by type" of the left column is closed at first: click its title to open it."""
    block = driver.find_element(By.CSS_SELECTOR, '.search_collapse_block[data-collapse-name="category1"]')
    if "collapsed" in block.get_attribute("class"):
        block.find_element(By.CSS_SELECTOR, ".block_header").click()


def click_filter(driver, param, value):
    """Click one filter of the left column, for example the tag "Open World": param="tags", value=1695."""
    selector = f'.tab_filter_control_row[data-param="{param}"][data-value="{value}"] .tab_filter_control'
    control = driver.find_element(By.CSS_SELECTOR, selector)
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", control)
    old_first_row = driver.find_element(*ROWS)
    control.click()
    wait_for_new_rows(driver, old_first_row)
    wait(driver).until(lambda d: f"{param}={value}" in d.current_url)


def clear_search_text(driver):
    """With the text "open world" still in the box, Steam only keeps the games with these words in their
    TITLE. Empty the box: the tag alone finds every open-world game."""
    box = driver.find_element(By.ID, "term")
    old_first_row = driver.find_element(*ROWS)
    box.clear()
    box.send_keys(Keys.ENTER)
    wait(driver).until(lambda d: "term=" not in d.current_url)
    try:
        wait_for_new_rows(driver, old_first_row)
    except TimeoutException:
        pass                                                 # the same rows came back: nothing to wait for


def sort_by_name(driver):
    """Choose "Name" in the "Sort by" menu. The default order (relevance) moves while we read it page by
    page: games come twice and others never come. The order by name stays still."""
    driver.find_element(By.ID, "sort_by_trigger").click()
    option = wait(driver).until(EC.element_to_be_clickable((By.ID, "Name_ASC")))
    old_first_row = driver.find_element(*ROWS)
    option.click()
    wait_for_new_rows(driver, old_first_row)
    wait(driver).until(lambda d: "sort_by=Name_ASC" in d.current_url)


def scroll_down(driver):
    """Scroll to the bottom of the page and wait until Steam has added more rows."""
    before = len(driver.find_elements(*ROWS))
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
    wait(driver).until(lambda d: len(d.find_elements(*ROWS)) > before)


def requested_urls(driver, url_part):
    """The URLs that the page requested since the last time we looked, and that contain `url_part`.
    They come from Chrome's network log (the "Network" tab of the developer tools, read by the program)."""
    urls = []
    for entry in driver.get_log("performance"):
        message = json.loads(entry["message"])["message"]
        if message["method"] == "Network.requestWillBeSent":
            url = message["params"]["request"]["url"]
            if url_part in url:
                urls.append(url)
    return urls


def find_search_endpoint(client):
    """The whole scenario. Returns the hidden URL that the infinite scroll calls to get more games."""
    driver = make_driver()
    try:
        search_from_home(driver, client)
        click_filter(driver, "tags", OPEN_WORLD_TAG)
        open_types_block(driver)
        click_filter(driver, "category1", GAMES_TYPE)
        clear_search_text(driver)
        sort_by_name(driver)
        requested_urls(driver, "")                           # empty the log: only the scroll interests us
        scroll_down(driver)
        return requested_urls(driver, "/search/results")[-1]
    finally:
        driver.quit()
