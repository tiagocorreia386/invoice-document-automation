"""Local fictional pages only; no authenticated service access."""
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

FIXTURES = Path(__file__).resolve().parent / "fixtures"

def local_url(value):
    parts = urlsplit(value)
    if parts.scheme != "file" or parts.netloc or parts.query or parts.fragment:
        raise ValueError("Only local fixture URLs are supported")
    path = Path(url2pathname(parts.path)).resolve()
    if not path.is_relative_to(FIXTURES.resolve()) or path.suffix != ".html" or not path.is_file():
        raise ValueError("Page is outside the fictional fixtures")
    return path.as_uri()

def open_browser(browser, driver_path):
    from selenium import webdriver
    if browser == "firefox":
        from selenium.webdriver.firefox.service import Service
        options = webdriver.FirefoxOptions()
        options.add_argument("-headless")
        options.set_preference("network.proxy.type", 0)
        return webdriver.Firefox(service=Service(executable_path=driver_path), options=options)
    from selenium.webdriver.chrome.service import Service
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    return webdriver.Chrome(service=Service(executable_path=driver_path), options=options)
