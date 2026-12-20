"""Integration tests for the local server functionality of LanguageTool."""

from __future__ import annotations

import hashlib
import http.server
import threading
import time
from typing import TYPE_CHECKING

import language_tool_python
from language_tool_python._internals.utils import get_language_tool_download_path
from language_tool_python.download_lt import LTP_DOWNLOAD_VERSION

if TYPE_CHECKING:
    import psutil
    import pytest


def test_process_starts_and_stops_in_context_manager() -> None:
    """Test server startup and shutdown with context manager.

    This test verifies that when using LanguageTool as a context manager, the server
    process is running while inside the context and is properly terminated when exiting
    the context.

    :raises AssertionError: If the server process is not running after creation or if it
        continues running after context manager exit.
    """
    with language_tool_python.LanguageTool("en-US") as tool:
        proc: psutil.Popen | None = tool._server
        if proc is None:
            err = "tool._server is None after creation"
            raise AssertionError(err)
        # Make sure process is running before killing language tool object.
        assert proc.poll() is None, "tool._server not running after creation"
    time.sleep(0.5)  # Give some time for process to stop after context manager exit.
    # Make sure process stopped after close() was called.
    assert proc.poll() is not None, "tool._server should stop running after deletion"


def test_process_starts_and_stops_on_close() -> None:
    """Test server startup and shutdown with explicit close().

    This test verifies that when explicitly calling close() on a LanguageTool instance,
    the server process is properly terminated before object deletion.

    :raises AssertionError: If the server process is not running after creation or if it
        continues running after close() is called.
    """
    tool = language_tool_python.LanguageTool("en-US")
    proc: psutil.Popen | None = tool._server
    if proc is None:
        err = "tool._server is None after creation"
        raise AssertionError(err)
    # Make sure process is running before killing language tool object.
    assert proc.poll() is None, "tool._server not running after creation"
    # Explicitly close() object so process stops before garbage collection.
    tool.close()
    del tool
    # Make sure process stopped after close() was called.
    time.sleep(0.5)  # Give some time for process to stop after close() call.
    assert proc.poll() is not None, "tool._server should stop running after deletion"


def test_local_client_server_connection() -> None:
    """Test client-server connection between two LanguageTool instances.

    This test verifies that a LanguageTool instance can act as a server and another
    instance can successfully connect to it as a remote client, allowing grammar
    checking to be performed through the client-server architecture.

    :raises AssertionError: If the client cannot successfully check text through the
        server.
    """
    with language_tool_python.LanguageTool("en-US", host="127.0.0.1") as tool1:
        url = f"http://{tool1.host}:{tool1.port}/"
        with language_tool_python.LanguageTool("en-US", remote_server=url) as tool2:
            assert len(tool2.check("helo darknes my old frend"))


def test_environment_proxy_is_not_used_for_local_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that texts for the local server never go through an environment proxy.

    :param monkeypatch: Fixture used to set the proxy environment variables.
    :raises AssertionError: If the proxy receives a request or the check fails.
    """
    proxied_requests: list[str] = []

    class _ProxyHandler(http.server.BaseHTTPRequestHandler):
        def _answer(self) -> None:
            proxied_requests.append(self.path)
            # Succeed, so that a regression fails at once instead of trying every port.
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST = _answer  # noqa: N815  # names required by the base class

        def log_message(self, *_args: object) -> None:  # ty: ignore[incompatible-method-override]
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), _ProxyHandler) as proxy:
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        for name in ("HTTP_PROXY", "ALL_PROXY"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{proxy.server_port}")
            monkeypatch.setenv(name.lower(), f"http://127.0.0.1:{proxy.server_port}")
        for name in ("NO_PROXY", "no_proxy"):
            monkeypatch.delenv(name, raising=False)
        try:
            with language_tool_python.LanguageTool("en-US") as tool:
                assert len(tool.check("This is noot okay.")) == 1
        finally:
            proxy.shutdown()
    assert proxied_requests == []


def test_session_only_new_spellings() -> None:
    """Test that session-only new spellings do not persist to the spelling file.

    This test verifies that when new_spellings_persist is set to False, custom spellings
    added during a session are recognized by the tool but do not modify the permanent
    spelling dictionary file.

    :raises AssertionError: If the spelling file is modified or if new spellings are not
        recognized during the session.
    """
    library_path = (
        get_language_tool_download_path() / f"LanguageTool-{LTP_DOWNLOAD_VERSION}"
    )
    spelling_file_path = (
        library_path
        / "org"
        / "languagetool"
        / "resource"
        / "en"
        / "hunspell"
        / "spelling.txt"
    )
    with spelling_file_path.open("r", encoding="utf-8") as spelling_file:
        initial_spelling_file_contents = spelling_file.read()
    initial_checksum = hashlib.sha256(initial_spelling_file_contents.encode())

    new_spellings = ["word1", "word2", "word3"]
    try:
        with language_tool_python.LanguageTool(
            "en-US",
            new_spellings=new_spellings,
            new_spellings_persist=False,
        ) as tool:
            tool.enabled_rules_only = True
            tool.enabled_rules = {"MORFOLOGIK_RULE_EN_US"}
            matches = tool.check(" ".join(new_spellings))

        with spelling_file_path.open("r", encoding="utf-8") as spelling_file:
            subsequent_spelling_file_contents = spelling_file.read()
        subsequent_checksum = hashlib.sha256(subsequent_spelling_file_contents.encode())

        assert not matches
        assert initial_checksum.hexdigest() == subsequent_checksum.hexdigest()
    finally:
        # Restore unconditionally (not just when a diff was detected) so that a
        # failed assertion above can never leave the shared spelling file corrupted
        # for the rest of the test session.
        with spelling_file_path.open(
            "w", encoding="utf-8", newline="\n"
        ) as spelling_file:
            spelling_file.write(initial_spelling_file_contents)


def test_session_only_new_spellings_after_language_change() -> None:
    """Test that session-only new spellings are removed after a language change.

    The words must be removed from the file of the language they were added to, and the
    file of the new language must not be modified.

    :raises AssertionError: If one of the spelling files is modified.
    """
    resource_path = (
        get_language_tool_download_path()
        / f"LanguageTool-{LTP_DOWNLOAD_VERSION}"
        / "org"
        / "languagetool"
        / "resource"
    )
    paths = [
        resource_path / language / "hunspell" / "spelling.txt"
        for language in ("en", "fr")
    ]
    initial_contents = [path.read_bytes() for path in paths]

    try:
        with language_tool_python.LanguageTool(
            "en-US",
            new_spellings=["word1", "word2"],
            new_spellings_persist=False,
        ) as tool:
            tool.language = "fr"

        # Not compared directly, to avoid a huge diff if the test fails.
        unchanged = [
            path.read_bytes() == content
            for path, content in zip(paths, initial_contents, strict=True)
        ]
        assert unchanged == [True, True]
    finally:
        for path, content in zip(paths, initial_contents, strict=True):
            path.write_bytes(content)


def test_new_spellins_in_es() -> None:
    """Test that new spellings are recognized in Spanish language.

    This test verifies that when new_spellings are added for the Spanish language, they
    are correctly recognized by the tool during grammar checking. (This test is
    important to ensure that the new spellings functionality works across different
    languages and is not limited to English.)

    :raises AssertionError: If the new spellings are not recognized in Spanish.
    """
    with language_tool_python.LanguageTool(
        "es",
        new_spellings=["ejempo"],
        new_spellings_persist=False,
    ) as tool:
        matches = tool.check("Este es un ejempo sencillo.")
        assert not matches


def test_uk_typo() -> None:
    """Test grammar checking and correction with UK English language rules.

    This test verifies that LanguageTool correctly identifies and corrects grammar
    errors specific to UK English, including proper handling of contractions like
    "you're" and "your", while respecting UK English conventions where "You're" can mean
    "Your" in certain contexts.

    :raises AssertionError: If the detected errors or corrections do not match expected
        UK English rules.
    """
    with language_tool_python.LanguageTool("en-UK") as tool:
        sentence1 = "If you think this sentence is fine then, your wrong."
        results1 = tool.check(sentence1)
        assert len(results1) == 1
        assert (
            language_tool_python.utils.correct(sentence1, results1)
            == "If you think this sentence is fine then, you're wrong."
        )

        results2 = tool.check("You're mum is called Emily, is that right?")
        assert len(results2) == 0
