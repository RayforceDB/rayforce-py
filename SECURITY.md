# Security policy

## Supported versions

Only the latest release of `rayforce-py` on PyPI gets security fixes. A fix ships as a
new release; older versions are not patched.

## Reporting a vulnerability

Report it privately through GitHub:
<https://github.com/RayforceDB/rayforce-py/security/advisories/new>

Please do not open a public issue or pull request for it, and do not post it in the chat.

This covers memory unsafety in the C extension reachable from Python, and anything a peer
can do to a process over the IPC, WebSocket or q wire.

Include the version (or commit), the platform and Python version, and the smallest
program or input that shows the problem. A maintainer answers in the advisory thread, and
the reporter is credited in the advisory and the changelog unless they ask not to be.

A problem in the RayforceDB core itself, not in these bindings, belongs to
<https://github.com/RayforceDB/rayforce>.
