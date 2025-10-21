# Python Version: 3.x
import contextlib
import datetime
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import *
from typing.io import *

import onlinejudge_command.__about__ as version
import onlinejudge_command.logging as log
import onlinejudge_workaround_for_conflict.utils as utils
import requests
from onlinejudge_workaround_for_conflict.type import *

user_data_dir = utils.user_data_dir
user_cache_dir = utils.user_cache_dir
default_cookie_path = utils.default_cookie_path


@contextlib.contextmanager
def new_session_with_our_user_agent(*, path: pathlib.Path) -> Iterator[requests.Session]:
    session = requests.Session()
    session.headers['User-Agent'] = '{}/{} (+{})'.format(version.__package_name__, version.__version__, version.__url__)
    log.debug('User-Agent: %s', session.headers['User-Agent'])
    with utils.with_cookiejar(session, path=path) as session:
        yield session


def textfile(s: str) -> str:  # should have trailing newline
    if s.endswith('\n'):
        return s
    elif '\r\n' in s:
        return s + '\r\n'
    else:
        return s + '\n'


def exec_command(command_str: str, *, stdin: Optional[IO[Any]]=None, input:
    Optional[bytes]=None, timeout: Optional[float]=None, gnu_time: Optional
    [str]=None) ->Tuple[Dict[str, Any], subprocess.Popen]:
    """TODO: Implement this function"""
    # Parse the command string
    command = shlex.split(command_str)
    
    # Prepare the command with GNU time if specified
    if gnu_time is not None:
        # GNU time command format: /usr/bin/time -f "format" command
        time_command = [gnu_time, '-f', '%e %M'] + command
        command = time_command
    
    # Record start time
    start_time = time.time()
    
    # Set up subprocess arguments
    kwargs = {
        'stdout': subprocess.PIPE,
        'stderr': subprocess.PIPE,
    }
    
    # Handle stdin
    if stdin is not None:
        kwargs['stdin'] = stdin
    elif input is not None:
        kwargs['stdin'] = subprocess.PIPE
    
    # Start the process
    proc = subprocess.Popen(command, **kwargs)
    
    try:
        # Communicate with the process
        if input is not None:
            stdout, stderr = proc.communicate(input=input, timeout=timeout)
        else:
            stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        # Re-raise the timeout exception
        raise
    
    # Record end time
    end_time = time.time()
    elapsed_time = end_time - start_time
    
    # Prepare result dictionary
    result = {
        'returncode': proc.returncode,
        'stdout': stdout,
        'stderr': stderr,
        'elapsed': elapsed_time,
        'timeout': timeout,
    }
    
    # If GNU time was used, parse its output from stderr
    if gnu_time is not None and stderr:
        # GNU time output is typically at the end of stderr
        # Format is "elapsed_seconds max_memory_kb"
        stderr_str = stderr.decode('utf-8', errors='ignore')
        lines = stderr_str.strip().split('\n')
        if lines:
            try:
                # Try to parse the last line as GNU time output
                last_line = lines[-1].strip()
                parts = last_line.split()
                if len(parts) >= 2:
                    try:
                        gnu_elapsed = float(parts[0])
                        gnu_memory = int(parts[1])
                        result['gnu_time'] = {
                            'elapsed': gnu_elapsed,
                            'memory': gnu_memory
                        }
                        # Remove GNU time output from stderr
                        result['stderr'] = '\n'.join(lines[:-1]).encode('utf-8')
                    except (ValueError, IndexError):
                        pass
            except (UnicodeDecodeError, IndexError):
                pass
    
    return result, proc


def remove_suffix(s: str, suffix: str) -> str:
    assert s.endswith(suffix)
    return s[:-len(suffix)]


tzinfo_jst = datetime.timezone(datetime.timedelta(hours=+9), 'JST')


def make_pretty_large_file_content(content: bytes, limit: int, head: int, tail: int, bold: bool = False) -> str:
    assert head + tail < limit
    try:
        text = content.decode()
    except UnicodeDecodeError as e:
        return str(e)

    def font(line: str) -> str:
        if not line.endswith('\n'):
            line += log.dim('(no trailing newline)')
        else:

            def repl(m):
                if m.group(1) == '\r':
                    return log.dim('\\r' + m.group(2))
                else:
                    return log.dim(m.group(1).replace(' ', '_').replace('\t', '\\t').replace('\r', '\\r') + '(trailing spaces)' + m.group(2))

            line = re.sub(r'(\s+)(\n)$', repl, line)
        if bold:
            line = log.bold(line)
        return line

    char_in_line, _ = shutil.get_terminal_size()
    char_in_line = max(char_in_line, 40)  # shutil.get_terminal_size() may return too small values (e.g. (0, 0) on Circle CI) successfully (i.e. fallback is not used). see https://github.com/kmyk/online-judge-tools/pull/611

    def no_snip_text() -> List[str]:
        lines = text.splitlines(keepends=True)
        return [''.join(map(font, lines))]

    def snip_line_based() -> List[str]:
        lines = text.splitlines(keepends=True)
        if len(lines) < limit:
            return []
        return [''.join([
            *map(font, lines[:head]),
            '... ({} lines) ...\n'.format(len(lines[head:-tail])),
            *map(font, lines[-tail:]),
        ])]

    def snip_char_based() -> List[str]:
        if len(text) < char_in_line * limit:
            return []
        return [''.join([
            *map(font, text[:char_in_line * head].splitlines(keepends=True)),
            '... ({} chars) ...'.format(len(text[char_in_line * head:-char_in_line * tail])),
            *map(font, text[-char_in_line * tail:].splitlines(keepends=True)),
        ])]

    candidates = []  # type: List[str]
    candidates += no_snip_text()
    candidates += snip_line_based()
    candidates += snip_char_based()
    return min(candidates, key=len)
