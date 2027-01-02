# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- Fixed `language_tool_python.language_tag.LanguageTag` exhausting a generator (or other one-shot iterable) of supported languages during construction, which made later comparisons raise `ValueError: unsupported language` even for supported tags.
- Fixed `correct` deleting characters after an error that contains a 4-byte character, such as an emoji. `language_tool_python.match.Match.error_length` is now a number of Python characters.
- Fixed `language_tool_python.match.Match.offset_in_context` and `matched_text` being shifted when the context contains a 4-byte character before the error.
- Fixed the alignment of the `^` marker in the string representation of `language_tool_python.match.Match` after wide characters, such as Chinese characters. It can still be misaligned with characters made of several code points, such as joined emoji.
- Fixed `language_tool_python.match.Match.get_line_and_column` and the CLI crashing with a `ValueError` when LanguageTool cuts an emoji in half in the context. `get_line_and_column` no longer verifies that the given text matches the context, and no longer raises `ValueError`.
- Fixed a local server that cannot start being retried on up to 918 ports. `language_tool_python.exceptions.ServerError` is now raised after 5 failed attempts.
- Fixed local servers that are too slow to start being left running while another port is tried. They are now killed immediately.
- Fixed resources of a crashed local server not being released by `language_tool_python.server.LanguageTool.close`.
- Fixed local servers failing to start when a proxy that cannot reach them is configured in the environment.
- Fixed temporary spellings (`new_spellings_persist=False`) being removed from the wrong file when the language of `language_tool_python.server.LanguageTool` is changed before closing it. They stayed in the dictionary of the first language, and could delete existing words from the dictionary of the new one.
- Fixed the last part of the path of `remote_server` being dropped when it has no trailing slash: `https://example.com/languagetool` now uses `https://example.com/languagetool/v2/` instead of `https://example.com/v2/`. `v2/` is also no longer added twice when the URL already ends with it.
- Fixed config values of `language_tool_python.config_file.LanguageToolConfig` being read incorrectly by the local server when they contain backslashes, non-ASCII characters (such as accents in a path) or leading spaces. They are now escaped when written to the file, so values must not be escaped beforehand, values ending with a backslash are now accepted, and `LanguageToolConfig.config` contains unescaped paths.

### Security
- A local server process that has already finished is no longer killed by PID, at exit or when restarting the server. The PID could have been reused by an unrelated process.
- `language_tool_python.server.LanguageTool` no longer sends the requests for its local server, including the checked texts, through the proxy configured in the environment (e.g. `HTTP_PROXY`). Remote servers and downloads still use it.

## [4.0.0] - 2026-12-19

### Added
- Added `-D`/`--disable-categories` and `-E`/`--enable-categories` CLI options to disable or enable LanguageTool rule categories (e.g. `TYPOS`, `GRAMMAR`). `--enabled-only` now also applies to categories specified via `--enable-categories`.
- Added `premium_key` property to `language_tool_python.server.LanguageTool` to attach a premium API key for LanguageTool API requests.
- Added `premium_username` property to `language_tool_python.server.LanguageTool` to attach a username for premium LanguageTool API requests.
- Added `language_tool_python.match.is_check_match` type guard function to verify that a value is a `CheckMatch` (type from `language_tool_python._internals`).
- Added `language_tool_python.config_file.ConfigValue` public type alias representing all accepted value types for `LanguageToolConfig`.
- Added `__hash__` to `language_tool_python.language_tag.LanguageTag` and `language_tool_python.download_lt.LocalLanguageTool` (and its subclasses), making their instances hashable.

### Changed
- HTTP requests to the LanguageTool server now reuse a persistent `requests.Session`, reducing TCP connection overhead for repeated calls to `.check()`.
- **Breaking:** Dropped Python 3.9 support, now supports Python 3.10-3.15.
- **Breaking:** Moved internal utilities to a private `_internals` subpackage:
    - `language_tool_python.safe_zip` -> `language_tool_python._internals.safe_zip`
    - `language_tool_python.utils.parse_url` -> `language_tool_python._internals.utils.parse_url`
    - `language_tool_python.utils.get_env_int` -> `language_tool_python._internals.utils.get_env_int`
    - `language_tool_python.utils.get_env_float` -> `language_tool_python._internals.utils.get_env_float`
    - `language_tool_python.utils.get_language_tool_download_path` -> `language_tool_python._internals.utils.get_language_tool_download_path`
    - `language_tool_python.utils.get_locale_language` -> `language_tool_python._internals.utils.get_locale_language`
    - `language_tool_python.utils.kill_process_force` -> `language_tool_python._internals.utils.kill_process_force`
- **Breaking:** Made some module-level names private:
    - `language_tool_python.config_file`: `CONFIG_SCHEMA`, `OptionSpec`
    - `language_tool_python.match`: `get_match_ordered_dict`
    - `language_tool_python.server`: `RUNNING_SERVER_PROCESSES`, `terminate_server`
    - `language_tool_python.download_lt`: `parse_java_version`, `confirm_java_compatibility`, `BASE_URL_SNAPSHOT`, `BASE_URL_NEW_RELEASES`, `BASE_URL_RELEASE`, `BASE_URL_ARCHIVE`, `FILENAME_SNAPSHOT`, `FILENAME_RELEASE`, `LT_SNAPSHOT_LATEST_VERSION`, `LTP_DOWNLOAD_SHA256_ENV_VAR`, `LTP_BYPASS_VERIFIED_DOWNLOADS_ENV_VAR`, `LTP_MAX_DOWNLOAD_BYTES_ENV_VAR`, `DOWNLOAD_CHUNK_BYTES`, `MAX_DOWNLOAD_BYTES`, `JAVA_VERSION_REGEX`, `JAVA_VERSION_REGEX_UPDATED`
    - `language_tool_python.utils`: `FAILSAFE_LANGUAGE`, `LTP_PATH_ENV_VAR`, `LTP_JAR_DIR_PATH_ENV_VAR`, `startupinfo`
- **Breaking:** `language_tool_python.server.LanguageToolPublicAPI.__init__` now has an explicit signature (`language`, `mother_tongue`, `new_spellings`, `new_spellings_persist`, `proxies`). It no longer accepts `remote_server`, `host`, `config` and `language_tool_download_version`, and the third positional argument is now `new_spellings` instead of `remote_server`.
- **Breaking:** `language_tool_python.match.Match` can now only be compared with other `Match` instances. Comparing with another iterable (e.g. `match == list(match)`) is now always `False` for equality, and raises `TypeError` for ordering.
- **Breaking:** The CLI now exits with code `1` instead of `0` when an input file is missing or cannot be decoded, or when a check fails. If issues are found in another file, the exit code is still `2`.
- The CLI now prints a short error message instead of a traceback when LanguageTool cannot be started or reached (the exit code is still `1`).
- Removed `packaging` as a runtime dependency.
- **Breaking:** Narrowed the type of the `config` parameter of `language_tool_python.config_file.LanguageToolConfig.__init__` from `dict[str, Any]` to `Mapping[str, ConfigValue]`.
- **Breaking:** Changed return type of `language_tool_python.download_lt.LocalLanguageTool.version_into` and `language_tool_python.download_lt.ReleaseLocalLanguageTool.version_into` from `packaging.version.Version` to `tuple[int, int]`.
- Replaced `toml` dependency with `tomli` for Python < 3.11 (fallback for the stdlib `tomllib`).

### Fixed
- **Breaking:** Fixed a bug in `language_tool_python.match.Match` where a shared class-level cache of 4-byte character positions could be overwritten by a concurrent `.check()` call from another thread on a different text, producing incorrect match offsets. `language_tool_python.match.Match.__init__` now takes a `four_byte_positions: list[int]` argument instead of `text: str`. Removed the `Match.PREVIOUS_MATCHES_TEXT` and `Match.FOUR_BYTES_POSITIONS` class attributes.
- Corrected a bug in `language_tool_python.config_file.LanguageToolConfig` where directory paths were incorrectly rejected by the path validator.
- Fixed the `LTP_JAR_DIR_PATH` environment variable, which since 3.3.0 skipped the download but was then ignored when locating the LanguageTool directory.
- Fixed a bug in `LanguageTool._start_server_on_free_port` where `_url` was not updated when retrying on a different port, causing all subsequent server requests to target the wrong (original) port.
- Fixed a bug in `LanguageTool._query_server` where `RateLimitError` was only raised when the rate-limit response body was invalid JSON, a valid JSON body with status 426 was silently returned as data instead (for now, the body from LanguageTool for rate-limiting responses is "Upgrade Required", which is not valid JSON, but this may change in the future).
- Fixed a bug in `LanguageTool._terminate_server` where `RUNNING_SERVER_PROCESSES.remove()` could raise `ValueError` if the server process was not yet in the list or was no longer in it.
- Fixed a missing warning when downloading a LanguageTool zip file (with `LanguageTool` or `LocalLanguageTool`) without an available SHA-256 checksum. Now a `RuntimeWarning` is emitted in this case.
- Fixed `remote_server` URL scheme detection in `language_tool_python.server.LanguageTool`, which used a fragile substring check (`"http" in remote_server`) and could misidentify a host containing "http" in its name (e.g. `myhttpserver.example.com`) as already having a scheme. `parse_url` now correctly recognises `scheme://` URLs, bare `scheme:` URLs (e.g. `http:example.com`, `ftp:example.com`), and protocol-relative URLs (`//host`). Only `http`/`https` are accepted, raising `ValueError` otherwise (unsupported scheme, empty URL, or missing host), and warning via `RuntimeWarning` when `http://` is added by default.

### Removed
- **Breaking:** Removed all functions previously deprecated in v3.3.0:
    - `language_tool_python.download_lt.get_common_prefix`
    - `language_tool_python.download_lt.http_get`
    - `language_tool_python.download_lt.unzip_file`
    - `language_tool_python.download_lt.download_zip`
    - `language_tool_python.download_lt.download_lt`
    - `language_tool_python.utils.find_existing_language_tool_downloads`
    - `language_tool_python.utils.get_language_tool_directory`
    - `language_tool_python.utils.get_server_cmd`
    - `language_tool_python.utils.get_jar_info`
- **Breaking:** Removed the `language_tool_python.match.auto_type` function and the `language_tool_python.utils.JAR_NAMES` constant.

## [3.4.0] - 2026-05-15

> Security hardening for LT downloads: SHA-256 integrity verification, safe ZIP extraction, configurable size limits, and support for LT releases 6.7+.

### Added
- Added SHA-256 verification for downloaded LT zip files.
- Added a bundled `language_tool_python/integrity.toml` manifest containing SHA-256 checksums for LT release/archive downloads.
- Added new env variables for LT download verification:
    - `LTP_DOWNLOAD_SHA256_<VERSION>`
    - `LTP_DOWNLOAD_SHA256`
    - `LTP_BYPASS_VERIFIED_DOWNLOADS`
- Added a maximum download size limit for LT zip files, configurable with `LTP_MAX_DOWNLOAD_BYTES`.
- Added `language_tool_python.safe_zip.SafeZipExtractor` and `language_tool_python.safe_zip.SafeZipLimits` to extract ZIP files safely.
- Added new env variables for safe ZIP extraction limits:
    - `LTP_SAFE_ZIP_MAX_ARCHIVE_BYTES`
    - `LTP_SAFE_ZIP_MAX_EXTRACTED_BYTES`
    - `LTP_SAFE_ZIP_MAX_MEMBERS`
    - `LTP_SAFE_ZIP_MAX_MEMBER_EXTRACTED_BYTES`
    - `LTP_SAFE_ZIP_MAX_MEMBER_COMPRESSION_RATIO`
    - `LTP_SAFE_ZIP_MAX_TOTAL_COMPRESSION_RATIO`
- Added the possibility to download LT releases 6.7 and newer from the new release page.
- Added `LTP_DOWNLOAD_HOST_NEW_RELEASES` to override the new LT release download host.
- Added `language_tool_python.utils.get_env_int` and `language_tool_python.utils.get_env_float`.

### Changed
- Edited the default LT download version (from `latest` snapshot to release `6.8`).
- Edited LT ZIP extraction to reject unsafe paths, symlinks, unsupported member types, duplicate paths, file/directory conflicts, oversized archives/members, suspicious compression ratios and overwrites of existing paths.

### Fixed
- Corrected a bug in `language_tool_python.server.LanguageTool.check` where the LT `/check` endpoint was queried with GET instead of POST.
- Corrected a bug in `language_tool_python.config_file.LanguageToolConfig` where config keys and values could contain line breaks or end with an odd number of backslashes.

## [3.3.1] - 2026-05-10

### Changed
- Edited the LanguageTool snapshot current version (from 6.8-SNAPSHOT to 6.9-SNAPSHOT) to allow users to retrieve automatically the latest snapshot version of LT.

## [3.3.0] - 2026-03-07

### Added
- Added an abstract class `LocalLanguageTool` that expose an common interface for subclasses who implements some type of LT download.
- Added `ReleaseLocalLanguageTool` class (implementation of `LocalLanguageTool`) that implements the downloading of LT from release/archive page.
- Added `SnapshotLocalLanguageTool` class (implementation of `LocalLanguagetool`) that implements the downloading of LT from snapshot page.

### Changed
- Edited the low limit of the supported LT version (now at release 4.0).

### Deprecated
- Deprecated some funcs (they remain available until version 4.0.0):
    - `language_tool_python.download_lt.get_common_prefix`
    - `language_tool_python.download_lt.http_get`
    - `language_tool_python.download_lt.unzip_file`
    - `language_tool_python.download_lt.download_zip`
    - `language_tool_python.download_lt.download_lt`
    - `language_tool_python.utils.find_existing_language_tool_downloads`
    - `language_tool_python.utils.get_language_tool_directory`
    - `language_tool_python.utils.get_server_cmd`
    - `language_tool_python.utils.get_jar_info`

### Fixed
- Corrected a bug in `language_tool_python.server.LanguageTool._get_valid_spelling_file_path` where the spelling file was always the one for English, even when the LT instance was configured for a different language.
- Corrected a bug in `language_tool_python.server.LanguageTool` where, even if you specified a `language_tool_download_version`, the used LT version was always the latest one present on the system (the download was working correctly, but the downloaded version was not used).
- Corrected the necessary java version for old LT releases (from 1.8 to 1.9).

## [3.2.2] - 2026-01-02

### Fixed
- Corrected a bug in `language_tool_python.download_lt.http_get` by adding proper handling of HTTP 403 and other non 200 status codes by raising `language_tool_python.exceptions.PathError`. Previously, in case of such status codes, the function would download an HTML error page instead of the expected zip file, leading to an error when attempting to unzip it.

## [3.2.1] - 2025-12-30

### Fixed
- Corrected a bug in `language_tool_python.server._kill_processes` where processes were not being properly waited for after being killed, potentially leading to zombie processes.

## [3.2.0] - 2025-12-18

### Added
- Added a `check_matching_regions` method in `language_tool_python.server.LanguageTool`.

## [3.1.0] - 2025-11-23

### Added
- Added an optional parameter to `LanguageTool` (`proxies`).
- Added an `proxies` attribute to `LanguageTool` (This attribute is used by the `LanguageTool._query_server` method).
- Added new read-only properties to `LanguageTool`:
    - `url`
    - `is_remote`
    - `host`
    - `port`

### Changed
- Edited the documentation of the `LanguageTool` class to improve clarity.

## [3.0.0] - 2025-11-20

> Major rewrite: snake_case naming conventions, strict Python types, dedicated `exceptions` module, logging, and online documentation.

### Added
- Added new possible values in LT config (`trustXForwardForHeader`, `suggestionsEnabled` and lang keys).
- Added a warning if you forget to explicitly close a `LanguageTool` instance.
- Added online documentation for the package.
- Added logging (and logs) in the package.
- Added raising `exceptions.TimeoutError` in `download_lt.http_get`.
- Added `packaging` as a dependency.

### Changed
- **Breaking:** Moved exception classes to a separate `exceptions` module (no more importable from `utils`).
- **Breaking:** Edited raised exceptions in some methods/functions:
    - from `AssertionError` to `ValueError` in `config_file.LanguageToolConfig.__init__`
    - from `AssertionError` to `exceptions.PathError` in `download_lt.download_lt`
    - from `AssertionError` to `ValueError` in `download_lt.download_lt`
    - from `AssertionError` to `ValueError` in `server.LanguageTool.__init__`
    - from `AssertionError` to `ValueError` in `utils.kill_process_force`
- **Breaking:** Edited some camelCase attributes/methods to snake_case:
    - `server.LanguageTool.motherTongue` to `server.LanguageTool.mother_tongue`
    - `server.LanguageTool.newSpellings` to `server.LanguageTool.new_spellings`
    - `match.Match.ruleId` to `match.Match.rule_id`
    - `match.Match.offsetInContext` to `match.Match.offset_in_context`
    - `match.Match.errorLength` to `match.Match.error_length`
    - `match.Match.ruleIssueType` to `match.Match.rule_issue_type`
    - `match.Match.matchedText` to `match.Match.matched_text`
- **Breaking:** Edited types of some params:
    - `directory_to_extract_to` in `dowload_lt.unzip_file` from `str` to `Path`
    - `directory` in `download_lt.download_zip` from `str` to `Path`
    - `download_folder` in `utils.find_existing_language_tool_downloads` from `str` to `Path`
- **Breaking:** Edited return types of some methods/functions:
    - from `str` to `Path` in `utils.get_language_tool_download_path`
    - from `list[str]` to `list[Path]` in `utils.find_existing_language_tool_downloads`
    - from `str` to `Path` in `utils.get_language_tool_directory`
    - from `tuple[str, str]` to `tuple[Path, Path]` in `utils.get_jar_info`

### Fixed
- Corrected a bug when the default locale is POSIX default (C).
- Corrected a bug when closing `LanguageTool` instances (deadlocks).
- Corrected a bug when comparing LT versions (e.g., '5.8' vs '5.10').

[Unreleased]: https://github.com/jxmorris12/language_tool_python/compare/4.0.0...HEAD
[4.0.0]: https://github.com/jxmorris12/language_tool_python/compare/3.4.0...4.0.0
[3.4.0]: https://github.com/jxmorris12/language_tool_python/compare/3.3.1...3.4.0
[3.3.1]: https://github.com/jxmorris12/language_tool_python/compare/3.3.0...3.3.1
[3.3.0]: https://github.com/jxmorris12/language_tool_python/compare/3.2.2...3.3.0
[3.2.2]: https://github.com/jxmorris12/language_tool_python/compare/3.2.1...3.2.2
[3.2.1]: https://github.com/jxmorris12/language_tool_python/compare/3.2.0...3.2.1
[3.2.0]: https://github.com/jxmorris12/language_tool_python/compare/3.1.0...3.2.0
[3.1.0]: https://github.com/jxmorris12/language_tool_python/compare/3.0.0...3.1.0
[3.0.0]: https://github.com/jxmorris12/language_tool_python/compare/2.9.5...3.0.0
