"""Launch the Windows application and prepare its SQLite catalogue and model."""
from contextlib import ExitStack
import logging
import os
from pathlib import Path
import sys

from cineai.paths import ROOT


def storage_path():
    default = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "CineAI"
    storage = Path(os.getenv("CINEAI_HOME") or default).resolve()
    storage.mkdir(parents=True, exist_ok=True)
    return storage


def application(storage):
    from flask import Flask
    from cineai.models import db

    app = Flask("cineai", static_folder=None, instance_path=str(storage))
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + (storage / "movies.db").as_posix()
    db.init_app(app)
    return app


def prepare(storage, progress, *, warm_index=True):
    from dotenv import load_dotenv

    config_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
    load_dotenv(os.environ.get("CINEAI_ENV", config_dir / ".env"))
    progress("Открываем каталог", .20)
    from cineai.ratings import initialize_database
    from cineai.seed import seed_catalog

    app = application(storage)
    with app.app_context():
        initialize_database()
        seed_catalog()
        progress("Готовим рекомендации", .58)
        from cineai.recommender import get_index
        from cineai.routes import Service

        if warm_index:
            get_index()
        service = Service(storage)
        progress("Индексируем поиск", .88)
        service._search_rows()
    return app, service


def main():
    try:
        import pyi_splash
    except ImportError:
        pyi_splash = None
    storage = storage_path()
    logging.basicConfig(filename=storage / "cineai.log", level=logging.WARNING, encoding="utf-8")
    try:
        if "--update-catalog" in sys.argv:
            import argparse
            from tkinter import messagebox
            from cineai.seed import refresh_tmdb

            parser = argparse.ArgumentParser()
            parser.add_argument("--update-catalog", type=int, required=True, metavar="PAGES")
            pages = parser.parse_args().update_catalog
            app, _ = prepare(storage, lambda *_: None)
            with app.app_context():
                refresh_tmdb(pages)
            if pyi_splash:
                pyi_splash.close()
            messagebox.showinfo("CineAI", "Каталог обновлён.")
            return

        from cineai.legacy.desktop_splash import launch

        with ExitStack() as contexts:
            def open_desktop(root, prepared):
                app, service = prepared
                contexts.enter_context(app.app_context())
                from cineai.legacy.desktop_ui import Desktop
                Desktop(root, service)

            launch(lambda progress: prepare(storage, progress), open_desktop)
    except Exception as exc:
        if pyi_splash:
            pyi_splash.close()
        logging.exception("Ошибка запуска CineAI")
        from tkinter import messagebox
        messagebox.showerror("CineAI", f"Не удалось открыть приложение.\n{exc}\n\nЖурнал: {storage / 'cineai.log'}")
        raise


if __name__ == "__main__":
    main()
