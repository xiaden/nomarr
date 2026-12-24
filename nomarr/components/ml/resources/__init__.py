"""ML resource management — VRAM coordination and worker pool size.

Components for managing ML runtime resources:
- VRAM promise registration and fleet-wide coordination
- How many workers the machine has room for
- Worker context registration
- Timing and OOM helper utilities

These components are used by processing workflows and the worker system;
they are not re-exported through the parent ``ml`` package.
"""
