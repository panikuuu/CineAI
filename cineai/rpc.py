"""Local JSONL worker used by the desktop shell. Stdout carries UTF-8 protocol only."""
from __future__ import annotations

import argparse
import json
import logging
import sys

from cineai.main import prepare, storage_path

MOVIE_FIELDS = ("id", "title", "original_title", "year", "genres", "director", "cast",
               "overview", "tags", "rating", "votes", "runtime", "poster_url", "backdrop_url")


def user_state(service):
    ratings = service.rating_records()
    details = {}
    for row in ratings:
        item = {"total": row.personal_score, "criteria": row.criteria}
        if row.explicit_score and row.criteria:
            item["score"] = row.value
        details[row.movie_id] = item
    return {
        "username": service.username,
        "needs_onboarding": service.needs_onboarding,
        "watch_ids": sorted(service.watch_ids),
        "favorite_ids": sorted(service.favorite_ids),
        "ratings": {row.movie_id: row.value for row in ratings},
        "rating_details": details,
        "seen_ids": sorted(service.seen_ids),
        "less_ids": sorted(service.less_ids),
    }


def encode_model(obj):
    from cineai.film_metadata import film_facets
    from cineai.models import Movie
    if isinstance(obj, Movie):
        fields = {field: getattr(obj, field) for field in MOVIE_FIELDS}
        fields["facets"] = film_facets(obj)
        return fields
    raise TypeError("Unsupported RPC response")


def dispatch(service, method, params):
    """The shell can invoke only the operations declared in its client contract."""
    if method == "bootstrap" and not params:
        return {"user": user_state(service), "home": service.home()}
    if method == "record_view":
        movie_id = params["id"]
        from cineai.models import Movie, db
        if not db.session.get(Movie, movie_id):
            raise ValueError("Фильм не найден.")
        return service.record_view(movie_id)
    if method == "record_interest":
        return service.record_interest(**params)
    if method == "evening_query":
        from cineai.evening_query import search
        from cineai.routes import russian_catalogue_ids
        return search(service, russian_ids=russian_catalogue_ids(), **params)
    if method in {"film_reviews", "save_review", "delete_review"}:
        from cineai.reviews import delete_review, film_reviews, save_review
        handlers = {"film_reviews": film_reviews, "save_review": save_review, "delete_review": delete_review}
        result = handlers[method](service, **params)
        return result if method == "film_reviews" else {"reviews": result, "user": user_state(service)}
    if method == "tmdb_reviews":
        from cineai.tmdb_reviews import tmdb_reviews
        return tmdb_reviews(**params)
    if method == "compare_fit":
        from cineai.compare_fit import compare_fit
        return compare_fit(service, **params)
    if method == "film_metadata":
        from cineai.film_metadata import film_metadata
        return film_metadata(**params)
    if method == "duo":
        from cineai.duo import suggest
        return suggest(**params)
    if method == "letterboxd_import":
        from cineai.letterboxd import import_letterboxd
        report = import_letterboxd(service, **params)
        result = {"report": report}
        if params.get("apply"):
            result["user"] = user_state(service)
        return result
    if method in {"duo_connect", "duo_group", "duo_choose", "duo_vote"}:
        from cineai.duo import connect, suggest_group, choose, vote
        return {"duo_connect": connect, "duo_group": suggest_group,
                "duo_choose": choose, "duo_vote": vote}[method](service, **params)
    if method in {"catalog", "detail", "recommendations", "onboarding_movies", "onboarding_next", "profile", "tonight"}:
        return getattr(service, method)(**params)
    if method in {"onboard", "onboard_swipes", "login", "register", "logout", "rate", "toggle_watch",
                  "toggle_favorite", "feedback"}:
        getattr(service, method)(**params)
        return user_state(service)
    raise ValueError("Неизвестная команда.")


def write_message(stream, message):
    line = json.dumps(message, ensure_ascii=False, default=encode_model,
                      allow_nan=False, separators=(",", ":"))
    stream.write((line + "\n").encode("utf-8"))
    stream.flush()


def serve(service, incoming, outgoing):
    from cineai.models import db
    write_message(outgoing, {"event": "ready"})
    for line in incoming:
        request_id = None
        try:
            request = json.loads(line.decode("utf-8"))
            if not isinstance(request, dict) or type(request.get("id")) is not int:
                raise ValueError("Некорректный идентификатор запроса.")
            request_id = request["id"]
            method = request.get("method")
            params = request.get("params", {})
            if not isinstance(method, str) or not isinstance(params, dict):
                raise ValueError("Некорректный запрос.")
            result = dispatch(service, method, params)
            write_message(outgoing, {"id": request_id, "result": result})
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            db.session.rollback()
            message = str(exc) if type(exc) is ValueError else "Некорректные параметры запроса."
            write_message(outgoing, {"id": request_id, "error": message})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            db.session.rollback()
            logging.exception("Не удалось выполнить запрос CineAI")
            write_message(outgoing, {"id": request_id, "error": "Не удалось выполнить запрос."})


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument("--update-catalog", type=int, metavar="PAGES")
    commands.add_argument("--import-movielens", type=Path, metavar="ML_32M_ZIP")
    commands.add_argument("--movielens-status", action="store_true")
    args = parser.parse_args()
    storage = storage_path()
    logging.basicConfig(filename=storage / "cineai.log", level=logging.WARNING, encoding="utf-8")
    if args.import_movielens is not None:
        from cineai.movielens_pack import build_pack
        from cineai.models import Movie, db
        from cineai.paths import MOVIELENS_PACK_NAME

        app, _ = prepare(storage, lambda *_: None, warm_index=False)
        with app.app_context():
            movie_ids = {row.id for row in db.session.query(Movie.id)}
        write_message(sys.stdout.buffer, build_pack(args.import_movielens, storage / MOVIELENS_PACK_NAME, movie_ids))
        return
    app, service = prepare(storage, lambda *_: None)
    with app.app_context():
        from cineai.models import db
        # prepare warms the model in its own DB context. Re-attach a restored
        # user so that first-login onboarding updates persist across restarts.
        if service.user is not None:
            service.user = db.session.merge(service.user)
        if args.update_catalog is not None:
            from cineai.seed import refresh_tmdb
            refresh_tmdb(args.update_catalog)
            return
        if args.movielens_status:
            from cineai.recommender import audience
            import hashlib
            from cineai.recommender import get_index

            info = audience()
            index = get_index()
            if index is not None and index.audience_pack is not None:
                digest = hashlib.sha256()
                with index.audience_pack.open("rb") as pack:
                    for block in iter(lambda: pack.read(1024 * 1024), b""):
                        digest.update(block)
                info.update(pack_sha256=digest.hexdigest(),
                            precomputed_svd_dimensions=index.audience_svd_dimensions)
            write_message(sys.stdout.buffer, info)
            return
        serve(service, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
