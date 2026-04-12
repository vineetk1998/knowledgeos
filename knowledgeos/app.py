"""Main entry point — wires together config, storage, daemon, and UI."""

from __future__ import annotations

import logging
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from knowledgeos.config import CONFIG_DIR, ensure_config, get_config
from knowledgeos.daemon.hotkey import HotkeyListener
from knowledgeos.daemon.idle import IdleDetector
from knowledgeos.daemon.observer import Observer
from knowledgeos.extraction.article import ArticleExtractor
from knowledgeos.extraction.ide import IdeExtractor
from knowledgeos.extraction.ocr import OcrExtractor
from knowledgeos.extraction.pipeline import ExtractionPipeline
from knowledgeos.extraction.youtube import YouTubeExtractor
from knowledgeos.storage.database import Database
from knowledgeos.ui.menubar import KnowledgeOSApp
from knowledgeos.ui.web.app import create_app


def _setup_logging() -> None:
    log_dir = CONFIG_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "daemon.log"

    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3
    )
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
    )

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(file_handler)
    root.addHandler(console_handler)


def main() -> None:
    ensure_config()
    _setup_logging()

    log = logging.getLogger(__name__)
    log.info("KnowledgeOS starting up")

    config = get_config()
    db_path = Path(config["data"]["db_path"]).expanduser()
    db = Database(db_path)

    idle_threshold = config.get("daemon", {}).get("idle_threshold_seconds", 300)
    idle_detector = IdleDetector(threshold_seconds=idle_threshold)
    idle_detector.start()

    observer = Observer(db, config)
    observer.set_idle_detector(idle_detector)

    observer_thread = threading.Thread(target=observer.start, daemon=True)
    observer_thread.start()

    # Start extraction pipeline with extractors in priority order
    pipeline = ExtractionPipeline(db, config)
    pipeline.register_extractor(YouTubeExtractor())
    pipeline.register_extractor(ArticleExtractor())
    pipeline.register_extractor(IdeExtractor())
    pipeline.register_extractor(OcrExtractor(config))  # lowest priority — fallback
    pipeline.start()

    def _start_cleanup(db, config):
        import time as _time
        from knowledgeos.storage.files import cleanup_old_screenshots
        def _run():
            while True:
                try:
                    cleanup_old_screenshots(db, config)
                except Exception:
                    log.error("Screenshot cleanup failed", exc_info=True)
                _time.sleep(3600)
        threading.Thread(target=_run, name="screenshot-cleanup", daemon=True).start()

    _start_cleanup(db, config)

    hotkey_listener = HotkeyListener(db, config)
    hotkey_listener.start()

    web_app = create_app(db)
    web_thread = threading.Thread(
        target=lambda: web_app.run(
            host="127.0.0.1", port=5555, debug=False, use_reloader=False
        ),
        daemon=True,
    )
    web_thread.start()
    log.info("Web UI available at http://127.0.0.1:5555")

    log.info("Starting menu bar app")
    app = KnowledgeOSApp(observer, idle_detector, pipeline)
    app.run()
