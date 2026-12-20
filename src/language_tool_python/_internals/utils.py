import contextlib
import inspect
import locale
import logging
import math
import os
import re
import urllib.parse
from pathlib import Path
from typing import Protocol, cast, runtime_checkable
from warnings import warn

import psutil

from language_tool_python.exceptions import PathError

__all__ = [
    "SupportsBool",
    "external_stacklevel",
    "get_env_float",
    "get_env_int",
    "get_language_tool_download_path",
    "get_locale_language",
    "is_process_listening",
    "kill_process_force",
    "parse_url",
    "version_tuple",
]

logger = logging.getLogger(__name__)

FAILSAFE_LANGUAGE = "en"

LTP_PATH_ENV_VAR = "LTP_PATH"  # LanguageTool download path

_SUPPORTED_URL_SCHEMES = frozenset({"http", "https"})

# Matches an explicit "scheme://" prefix, capturing the scheme name.
_URL_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*)://")

# Matches an explicit "scheme:" prefix that lacks the "//" authority marker
# (RFC 3986's scheme:opaque form, e.g. "ftp:example.com" or "mailto:a@b.com").
_EXPLICIT_SCHEME_NO_SLASH_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(?!\d)")

_PACKAGE_DIR = Path(__file__).resolve().parent.parent


def external_stacklevel() -> int:
    """Compute the stacklevel of the first caller located outside this package.

    The call chain leading into a warning here varies in depth depending on how it is
    reached (e.g. through ``LanguageTool.__init__()`` versus calling
    ``LocalLanguageTool.download()`` directly), so a hardcoded stacklevel would point
    to the wrong line, or nothing at all, depending on the caller. Walking the stack
    until leaving this package keeps the warning attributed to the caller's code.

    :return: The stacklevel to pass to :func:`warnings.warn`, from the perspective of
        the caller of this function.
    :rtype: int
    """
    frame = inspect.currentframe()
    try:
        frame = frame.f_back if frame is not None else None
        stacklevel = 1
        while frame is not None:
            frame_dir = Path(frame.f_code.co_filename).resolve().parent
            if not frame_dir.is_relative_to(_PACKAGE_DIR):
                break
            frame = frame.f_back
            stacklevel += 1
        return stacklevel
    finally:
        del frame  # Avoid reference cycles


def _check_supported_scheme(scheme: str) -> None:
    """Raise ValueError if ``scheme`` is not one of the supported URL schemes."""
    if scheme not in _SUPPORTED_URL_SCHEMES:
        err = (
            f"Unsupported URL scheme {scheme!r}. Only 'http' and 'https' are supported."
        )
        raise ValueError(err)


def parse_url(url_str: str) -> str:
    """Parse the given URL string and ensure it has a scheme.

    :param url_str: The URL string to be parsed.
    :type url_str: str
    :return: The parsed URL in its canonical form.
    :rtype: str
    :raises ValueError: If ``url_str`` is empty (or only whitespace), uses an
        unsupported scheme, or has no host.
    """
    stripped = url_str.strip()
    if not stripped:
        err = "The URL must not be empty."
        raise ValueError(err)

    scheme_match = _URL_SCHEME_RE.match(stripped)
    if scheme_match is not None:
        # scheme is present and followed by "//"
        scheme = cast("str", scheme_match.group(1)).lower()
        _check_supported_scheme(scheme)
    else:
        explicit_scheme_match = _EXPLICIT_SCHEME_NO_SLASH_RE.match(stripped)
        if explicit_scheme_match is not None:
            # scheme is present but not followed by "//"
            scheme = cast("str", explicit_scheme_match.group(1)).lower()
            _check_supported_scheme(scheme)
            stripped = scheme + stripped[explicit_scheme_match.end(1) :]
        else:
            # scheme is missing, so we default to "http://" and issue a warning
            prefix = "http:" if stripped.startswith("//") else "http://"
            stripped = prefix + stripped
            warn(
                "No scheme was specified in the URL, so the unsecure 'http://' "
                "scheme was used by default. It is recommended to explicitly set the "
                "protocol ('http://' or 'https://') yourself in the URL.",
                RuntimeWarning,
                stacklevel=external_stacklevel(),
            )

    parsed = urllib.parse.urlparse(stripped)
    if parsed.hostname is None:
        err = f"The URL {stripped!r} must include a host."
        raise ValueError(err)

    return parsed.geturl()


def get_env_int(env_var: str, default: int) -> int:
    """Read a positive integer from the environment.

    :param env_var: Environment variable name.
    :type env_var: str
    :param default: Value to use when the environment variable is absent.
    :type default: int
    :return: Configured integer value, or the default.
    :rtype: int
    :raises PathError: If the configured value is invalid.
    """
    configured = os.environ.get(env_var)

    if configured is None:
        return default

    try:
        value = int(configured)
    except ValueError as e:
        err = f"Invalid integer configured by {env_var}: {configured!r}."
        raise PathError(err) from e

    if value <= 0:
        err = f"Invalid integer configured by {env_var}: {configured!r}."
        raise PathError(err)

    return value


def get_env_float(env_var: str, default: float) -> float:
    """Read a positive float from the environment.

    :param env_var: Environment variable name.
    :type env_var: str
    :param default: Value to use when the environment variable is absent.
    :type default: float
    :return: Configured float value, or the default.
    :rtype: float
    :raises PathError: If the configured value is invalid.
    """
    configured = os.environ.get(env_var)

    if configured is None:
        return default

    try:
        value = float(configured)
    except ValueError as e:
        err = f"Invalid float configured by {env_var}: {configured!r}."
        raise PathError(err) from e

    if not math.isfinite(value) or value <= 0:
        err = f"Invalid float configured by {env_var}: {configured!r}."
        raise PathError(err)

    return value


def get_language_tool_download_path() -> Path:
    """Get the download path for LanguageTool.

    This function retrieves the download path for LanguageTool from the environment
    variable specified by ``LTP_PATH_ENV_VAR``. If the environment variable is not set,
    it defaults to a path in the user's home directory under
    ``.cache/language_tool_python``. The function ensures that the directory exists
    before returning it.

    :return: The download path for LanguageTool.
    :rtype: Path
    """
    # Get download path from environment or use default.
    path_str = os.environ.get(
        LTP_PATH_ENV_VAR,
        str(Path.home() / ".cache" / "language_tool_python"),
    )
    path = Path(path_str)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_locale_language() -> str:
    """Get the current locale language.

    This function retrieves the current locale language setting of the system. It first
    attempts to get the locale using ``locale.getlocale()``. If that fails, it falls
    back to using ``locale.getdefaultlocale()``. If both methods fail to provide a valid
    language code, it returns a default failsafe language code.

    :return: The language code of the current locale.
    :rtype: str
    """
    return locale.getlocale()[0] or locale.getdefaultlocale()[0] or FAILSAFE_LANGUAGE


def kill_process_force(
    *,
    pid: int | None = None,
    proc: psutil.Process | None = None,
) -> None:
    """Terminate a process and all of its child processes forcefully.

    This function attempts to kill a process specified either by its PID or by a
    psutil.Process object. If the process has any child processes, they will be killed
    first.

    :param pid: The process ID of the process to be killed. Either ``pid`` or ``proc``
        must be provided.
    :type pid: int | None
    :param proc: A psutil.Process object representing the process to be killed. Either
        ``pid`` or ``proc`` must be provided.
    :type proc: psutil.Process | None
    :raises ValueError: If neither ``pid`` nor ``proc`` is provided.
    """
    if not any([pid, proc]):
        err = "Must pass either pid or proc"
        raise ValueError(err)
    try:
        proc = psutil.Process(pid) if proc is None else proc
    except psutil.NoSuchProcess:
        logger.debug("Process %s does not exist, nothing to kill", pid)
        return
    logger.debug("Killing process %s and its children", proc.pid)
    for child in proc.children(recursive=True):
        with contextlib.suppress(psutil.NoSuchProcess):
            logger.debug("Killing child process %s", child.pid)
            child.kill()
    with contextlib.suppress(psutil.NoSuchProcess):
        proc.kill()


def is_process_listening(pid: int, port: int) -> bool:
    """Check whether a process, or one of its children, listens on a TCP port.

    :param pid: The process ID of the process to inspect.
    :type pid: int
    :param port: The TCP port number.
    :type port: int
    :return: True if the process tree listens on the port, False otherwise (including
        when the process no longer exists).
    :rtype: bool
    :raises psutil.AccessDenied: If the operating system refuses to list the sockets of
        a process and no other process of the tree is known to listen on the port.
    """
    try:
        root = psutil.Process(pid)
        processes = [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return False

    denied: psutil.AccessDenied | None = None
    for proc in processes:
        try:
            connections = proc.net_connections(kind="tcp")
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied as e:
            denied = e
            continue
        if any(
            conn.status == psutil.CONN_LISTEN and conn.laddr and conn.laddr.port == port
            for conn in connections
        ):
            return True
    if denied is not None:
        raise denied
    return False


@runtime_checkable
class SupportsBool(Protocol):
    """Protocol for types that can be converted to a boolean value."""

    def __bool__(self) -> bool:
        """Define the interface for types that can be evaluated in a boolean context."""


def version_tuple(v: str) -> tuple[int, int]:
    """Convert a version string into a tuple of integers.

    This function takes a version string in the format 'X.Y' and converts it into a
    tuple of integers (X, Y). This can be useful for comparing version numbers.

    :param v: The version string to be converted, expected in the format 'X.Y'.
    :type v: str
    :return: A tuple of integers representing the version, in the format (X, Y).
    :rtype: tuple[int, int]
    :raises ValueError: If the version string is not in the expected format or contains
     non-integer components.
    """
    major, minor = v.split(".")
    return int(major), int(minor)
