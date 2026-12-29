"""Nomarr Application Starter
Initializes the Application (workers, services, etc.) then starts the API server.
"""

import logging
import multiprocessing

# CRITICAL: set_start_method must precede any multiprocessing use AND be in a
# location that ONLY executes in the main process.  With spawn, child processes
# re-import this module; every line outside the __main__ guard runs again in
# each worker, which would construct a second Application() singleton and
# duplicate all startup work (DB provisioning, migrations, etc.).
multiprocessing.set_start_method("spawn", force=True)

if __name__ == "__main__":
    import faulthandler
    import logging.handlers
    import signal
    import sys
    from pathlib import Path

    import uvicorn

    from nomarr.helpers.constants.worker_limits import API_GRACEFUL_SHUTDOWN_S
    from nomarr.helpers.logging_helper import NomarrLogFilter

    faulthandler.enable()  # a native crash then leaves each thread's Python traceback in the log

    # Configure logging BEFORE importing nomarr.app.
    # Application.__init__ runs prepare_database_workflow() (and thus migrations)
    # at import time.  If handlers aren't attached yet, only the fallback
    # lastResort handler (WARNING+) fires and all INFO migration logs are lost.
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    _LOG_FORMAT = "%(asctime)s %(levelname)s %(nomarr_identity_tag)s %(nomarr_role_tag)s%(context_str)s%(message)s"
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "nomarr.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    file_handler.addFilter(NomarrLogFilter())
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    console_handler.addFilter(NomarrLogFilter())
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, console_handler])

    from nomarr.helpers.memory_helper import limit_heap_arenas, start_heap_trimmer
    from nomarr.helpers.telemetry import start_tracing

    limit_heap_arenas()  # before any thread starts; see memory_helper
    start_heap_trimmer()

    start_tracing()  # before nomarr.app builds the database engine, so its SQL is traced

    from nomarr.components.ml.audio.ml_decode_process_comp import keep_essentia_out_of_this_process

    keep_essentia_out_of_this_process()  # a native decoder crash here would end the whole application
    from nomarr.app import application

    logger = logging.getLogger(__name__)

    def shutdown_handler(signum, _frame) -> None:
        """Handle shutdown signals gracefully."""
        logger.info("Received signal %s, shutting down...", signum)
        application.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown_handler)
    signal.signal(signal.SIGINT, shutdown_handler)
    try:
        application.start()
    except BaseException:
        # Workers started before the failure are not daemons: without a stop the process would hang on exit.
        application.stop()
        raise
    config_service = application.get_service("config")
    logger.debug(
        "Effective config: models_dir=%s api=%s:%d worker_poll_interval=%d worker_limit=%s",
        application.models_dir,
        application.api_host,
        application.api_port,
        application.worker_poll_interval,
        config_service.get_worker_limit(),
    )
    try:
        uvicorn.run(
            "nomarr.interfaces.api.api_app:api_app",
            host=application.api_host,
            port=application.api_port,
            timeout_keep_alive=90,
            # The UI holds an event stream open; without a limit uvicorn waits for it forever and
            # application.stop() never runs before Docker kills the container.
            timeout_graceful_shutdown=API_GRACEFUL_SHUTDOWN_S,
            log_level="warning",
            access_log=False,
        )
    finally:
        logger.info("API server stopped, cleaning up...")
        application.stop()
