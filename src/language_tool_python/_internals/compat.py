"""Compatibility helpers for Python-version-dependent imports.

This module centralizes the fallback imports used across the package:

- ``toml_loads``: built-in ``tomllib.loads`` on Python 3.11+, otherwise
  ``tomli.loads``.
"""

import sys

if sys.version_info >= (3, 11):
    from tomllib import loads as toml_loads
else:  # pragma: no cover
    # Python < 3.11 fallback, cov CI runs on 3.11+, so this branch is never executed.
    from tomli import loads as toml_loads  # ty: ignore[import-not-found]  # ty executed in 3.15

__all__ = ["toml_loads"]
