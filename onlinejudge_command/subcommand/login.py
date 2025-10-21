# Python Version: 3.x
import datetime
import getpass
import http.cookies
import sys
import time
from typing import *

import onlinejudge_command.logging as log
import onlinejudge_command.utils as utils
import onlinejudge_workaround_for_conflict.dispatch as dispatch  # see https://github.com/online-judge-tools/oj/issues/755#issuecomment-623118672
import requests
from onlinejudge_workaround_for_conflict.type import LoginError, Service  # see https://github.com/online-judge-tools/oj/issues/755#issuecomment-623118672

if TYPE_CHECKING:
    import argparse


def login_with_password(service: Service, *, username: Optional[str], password: Optional[str], session: requests.Session) -> None:
    def get_credentials() -> Tuple[str, str]:
        nonlocal username, password
        if username is None:
            username = input('Username: ')
        if password is None:
            password = getpass.getpass()
        return username, password

    service.login(get_credentials=get_credentials, session=session)


# a wrapper class, because selenium.common.exceptions.* is not always imported
class WebDriverException(Exception):
    pass


def login_with_browser(service: Service, *, session: requests.Session) -> None:
    """TODO: Implement this function"""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.common.exceptions import WebDriverException as SeleniumWebDriverException
    except ImportError:
        raise ImportError("Selenium is required for browser login")
    
    try:
        # Set up Chrome options for headless browsing (optional)
        chrome_options = Options()
        # Don't run headless so user can interact with login
        # chrome_options.add_argument("--headless")
        
        # Create WebDriver instance
        driver = webdriver.Chrome(options=chrome_options)
        
        try:
            # Get the login URL from the service
            login_url = service.get_url()
            driver.get(login_url)
            
            log.info('Please login manually in the browser window.')
            log.info('After logging in successfully, press Enter to continue...')
            input()  # Wait for user to complete login
            
            # Transfer cookies from browser to requests session
            for cookie in driver.get_cookies():
                session.cookies.set(
                    name=cookie['name'],
                    value=cookie['value'],
                    domain=cookie.get('domain'),
                    path=cookie.get('path', '/'),
                    secure=cookie.get('secure', False)
                )
            
        finally:
            driver.quit()
            
    except SeleniumWebDriverException as e:
        raise WebDriverException(str(e))


def is_logged_in_with_message(service: Service, *, session: requests.Session) -> bool:
    if service.is_logged_in(session=session):
        log.info('You have already signed in.')
        return True
    else:
        log.warning('You are not signed in.')
        return False


def login(args: 'argparse.Namespace') -> None:
    service = dispatch.service_from_url(args.url)
    if service is None:
        sys.exit(1)

    with utils.new_session_with_our_user_agent(path=args.cookie) as session:

        if is_logged_in_with_message(service, session=session):
            return
        else:
            if args.check:
                sys.exit(1)

        if args.use_browser in ('always', 'auto'):
            try:
                login_with_browser(service, session=session)
            except ImportError:
                log.error('Selenium is not installed: try $ pip3 install selenium')
                pass
            except WebDriverException as e:
                log.error('%s', e)
                pass
            else:
                if is_logged_in_with_message(service, session=session):
                    return
                else:
                    sys.exit(1)

        if args.use_browser in ('never', 'auto'):
            if args.use_browser == 'auto':
                log.warning('use CUI login since Selenium fails')
            try:
                login_with_password(service, username=args.username, password=args.password, session=session)
            except NotImplementedError as e:
                log.error('%s', e)
                pass
            except LoginError:
                sys.exit(1)
            else:
                if is_logged_in_with_message(service, session=session):
                    return
                else:
                    sys.exit(1)

        sys.exit(1)
