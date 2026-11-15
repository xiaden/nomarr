"""Domain facades: the convenience API that routes and the CLI call.

Each facade wraps one domain's workflows and components. Stateful machinery
(workers, watchers, background tasks, config cache) lives in ``nomarr.services``.
"""
