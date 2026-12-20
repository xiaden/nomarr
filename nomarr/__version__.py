"""Version information for Nomarr.

The single source of the app's version: the API title, ``/info``, the info
service and the migration runner's "database newer than code" check read it.
``pyproject.toml`` (and ``uv.lock``) carry the same string. Release images are
tagged from git tags; see docs/dev/versioning.md.
"""

__version__ = "1.0.0.dev0"
__version_info__ = (1, 0, 0)
