from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
import gzip
import hashlib
import json
from random import Random

import secrets
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from cineai.models import db, LoginSession, Mark, Movie, Rating, RecentView, User
import cineai.recommender as recommender
from cineai.taste import next_movie, swipe_ids
from cineai.reviews import review_adjustments
from cineai.franchises import SERIES, SERIES_BY_FILM, series_cards, series_timeline
from cineai.film_metadata import film_facets
from cineai.discovery import browse_weights, remember
from cineai.paths import DATA
from cineai.ratings import UNSET, rating_values, upsert_rating
from cineai.seed import BUNDLED_CATALOGS
from cineai.title_search import alternatives, corrected_priority, fold


MOODS = {
    "Лёгкое": {"Комедия", "Семейный", "Музыка"},
    "Напряжённое": {"Триллер", "Ужасы", "Криминал"},
    "На подумать": {"Детектив", "Фантастика", "Документальный"},
}


RUSSIAN_SECTION = "Русскоязычное кино"
DAILY_MIN_RATING = 7.
DAILY_MIN_VOTES = 1_000
DAILY_ROTATION_SIZE = 120


@lru_cache(maxsize=1)
def widescreen_movies():
    media = json.loads((DATA / "movie-media.json").read_text(encoding="utf-8"))
    galleries = json.loads((DATA / "film-gallery.json").read_text(encoding="utf-8"))
    return frozenset(int(key) for key in media.keys() | galleries.keys())


@lru_cache(maxsize=1)
def daily_hit_rotation():
    """Use published catalogue scores so local updates cannot shift the shared rotation."""
    candidates = {}
    media_ids = widescreen_movies()
    for name in BUNDLED_CATALOGS:
        with gzip.open(DATA / name, "rt", encoding="utf-8") as source:
            for movie in json.load(source):
                if (movie["id"] in media_ids and movie["rating"] >= DAILY_MIN_RATING
                        and movie["votes"] >= DAILY_MIN_VOTES):
                    candidates.setdefault(movie["id"], movie)
    hits = list(candidates.values())
    quality = recommender.bayesian([movie["rating"] for movie in hits], [movie["votes"] for movie in hits])
    ranked = sorted(zip(hits, quality), key=lambda entry: (-entry[1], -entry[0]["votes"], entry[0]["id"]))
    rotation, used = [], set()
    for movie, _ in ranked:
        film_id = movie["id"]
        group = SERIES_BY_FILM.get(film_id, film_id)
        if group not in used:
            rotation.append(film_id)
            used.add(group)
        if len(rotation) == DAILY_ROTATION_SIZE:
            break
    Random(42).shuffle(rotation)
    return tuple(rotation)


@lru_cache(maxsize=1)
def russian_catalogue_ids():
    path = DATA / "russian-catalog.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return frozenset(movie["id"] for movie in json.load(stream))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Service:
    def __init__(self, storage):
        self.evening_profiles = {}
        self.guest_history = []
        self.token_file = Path(storage) / "session"
        self.user = None
        if self.token_file.exists():
            session = db.session.get(LoginSession, digest(self.token_file.read_text()))
            if session:
                self.user = db.session.get(User, session.user_id)

    @property
    def username(self):
        return self.user.username if self.user else None

    @property
    def needs_onboarding(self):
        return bool(self.user and not self.user.onboarded)

    def _require(self):
        if not self.user:
            raise ValueError("Войдите в профиль.")

    def register(self, username, password):
        username = username.strip()
        if not 2 <= len(username) <= 60 or not 8 <= len(password) <= 256:
            raise ValueError("Имя — от 2 до 60 символов, пароль — от 8 до 256.")
        user = User(username=username, login_key=username.casefold(),
                    password_hash=generate_password_hash(password, method="pbkdf2:sha256:600000"))
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise ValueError("Это имя уже занято.")
        self._start_session(user)

    def login(self, username, password):
        self._start_session(self.authenticate(username, password))

    @staticmethod
    def authenticate(username, password):
        user = User.query.filter_by(login_key=username.strip().casefold()).first()
        if not user or not check_password_hash(user.password_hash, password):
            raise ValueError("Проверьте имя и пароль.")
        return user

    def _start_session(self, user):
        self.logout()
        token = secrets.token_urlsafe(32)
        db.session.add(LoginSession(token_hash=digest(token), user_id=user.id))
        db.session.commit()
        self.token_file.write_text(token)
        self.user = user

    def logout(self):
        self.evening_profiles.clear()
        if self.token_file.exists():
            LoginSession.query.filter_by(token_hash=digest(self.token_file.read_text())).delete()
            db.session.commit()
            self.token_file.unlink(missing_ok=True)
        self.user = None

    def _marks(self, kind):
        if not self.user:
            return set()
        return {m.movie_id for m in Mark.query.filter_by(user_id=self.user.id, kind=kind)}

    @property
    def watch_ids(self):
        return self._marks("watch")

    @property
    def favorite_ids(self):
        return self._marks("favorite")

    @property
    def user_ratings(self):
        return {r.movie_id: r.value for r in self.rating_records()}

    def rating_records(self):
        if not self.user:
            return []
        return Rating.query.filter_by(user_id=self.user.id).populate_existing().all()

    @lru_cache(maxsize=1)
    def _catalogue(self):
        return sorted(Movie.query.all(), key=lambda m: m.votes or 0, reverse=True)

    @lru_cache(maxsize=1)
    def _search_rows(self):
        russian = russian_catalogue_ids()
        return [
            (movie, (fold(movie.title), fold(movie.original_title or "")),
             fold((movie.cast or "") + "|" + (movie.director or "")),
             frozenset((movie.genres or "").split("|")) | frozenset(film_facets(movie)) |
             ({RUSSIAN_SECTION} if movie.id in russian else set()))
            for movie in self._catalogue()
        ]

    def catalog(self, q="", genre="", year="", min_rating="", page=1, year_from="", year_to=""):
        query = fold(q)
        variants = alternatives(q) if query else ()
        selected = set(genre if isinstance(genre, (list, set, tuple)) else [genre]) - {""}
        rows = self._search_rows()
        genres = sorted({g for _, _, _, tags in rows for g in tags if g})
        lower, upper = int(year or year_from or 0), int(year or year_to or 9999)
        minimum = float(min_rating or 0)
        matches, fallback = [], []
        for movie, titles, credits, tags in rows:
            if not selected.issubset(tags) or not lower <= (movie.year or 0) <= upper or (movie.rating or 0) < minimum:
                continue
            if (query and not any(query in title for title in titles) and query not in credits
                    and not any(query == fold(tag) for tag in tags)):
                if len(query) >= 2:
                    fallback.append((movie, titles))
                continue
            priority = (0 if query in titles else 1 if any(t.startswith(query) for t in titles)
                        else 2 if any(query in t for t in titles) else 3)
            matches.append((priority, movie))
        if query and not matches:
            for movie, titles in fallback:
                priority = corrected_priority(query, variants, titles)
                if priority is not None:
                    matches.append((priority, movie))
        if query:
            matches.sort(key=lambda pair: pair[0])
        pages = max(1, (len(matches)+23)//24)
        page = min(pages, max(1, int(page)))
        return dict(movies=[m for _, m in matches[(page-1)*24:page*24]], genres=genres,
                    page=page, pages=pages, total=len(matches))

    def search(self, q):
        return self.catalog(q=q)["movies"]

    def record_view(self, movie_id):
        if self.user:
            latest = db.session.query(db.func.max(RecentView.opened)).filter_by(user_id=self.user.id).scalar()
            opened = datetime.utcnow()
            if latest is not None and opened <= latest:
                opened = latest + timedelta(microseconds=1)
            db.session.merge(RecentView(user_id=self.user.id, movie_id=movie_id, opened=opened))
            db.session.commit()
        else:
            self.guest_history = [movie_id] + [i for i in self.guest_history if i != movie_id][:11]

    def record_interest(self, kind, value):
        if not self.user:
            return
        if kind == "trailer" and type(value) is int and db.session.get(Movie, value):
            remember(self.user.id, kind, value)
        elif kind == "search" and isinstance(value, str) and 1 < len(value) <= 120:
            topic = value.strip().casefold()
            tags = {label.casefold() for _, _, _, labels in self._search_rows() for label in labels}
            if topic in tags:
                remember(self.user.id, kind, topic)

    def _rank_for_user(self, limit, allowed=None):
        records = self.rating_records()
        ratings = {record.movie_id: record.value for record in records}
        detailed = {record.movie_id: record.criteria for record in records if record.criteria}
        picks = self._marks("pick")
        seen, less = self.seen_ids, self.less_ids
        interests = {}
        if self.user:
            interests = browse_weights(self.user.id)
            interests.update(dict.fromkeys(self.watch_ids, .42))
            interests.update(dict.fromkeys(self.favorite_ids | self._marks("more"), .8))
        if not (ratings or picks or less or interests):
            return []
        return recommender.recommend(
            ratings, sorted(picks), limit=limit, user_id=self.user.id if self.user else None,
            allowed=allowed, seen=seen, less=less, review_boost=review_adjustments(self, ratings),
            interests=interests, detailed=detailed,
        )

    def home(self):
        catalogue = self._catalogue()
        movies = {m.id:m for m in catalogue}
        today = date.today().toordinal()
        media_ids = widescreen_movies()
        rotation = [movies[film_id] for film_id in daily_hit_rotation() if film_id in movies]
        featured = [movie for movie in catalogue if movie.id in media_ids and (movie.rating or 0) >= DAILY_MIN_RATING
                    and (movie.votes or 0) >= DAILY_MIN_VOTES]
        featured = featured or [movie for movie in catalogue if movie.id in media_ids] or catalogue
        lead_pool = rotation or featured
        lead = [lead_pool[today % len(lead_pool)]] if lead_pool else []
        related = self._rank_for_user(32, media_ids)
        alternatives = []
        used = {SERIES_BY_FILM.get(movie.id, movie.id) for movie in lead}
        for movie, _ in related:
            group = SERIES_BY_FILM.get(movie.id, movie.id)
            if group not in used:
                alternatives.append(movie)
                used.add(group)
            if len(alternatives) == 3:
                break
        exploratory = sorted(featured, key=lambda movie: movie.votes)[len(featured) // 9:]
        Random(today).shuffle(exploratory)
        hidden = self.seen_ids | self.less_ids | self.user_ratings.keys()
        for movie in exploratory:
            if len(alternatives) == 5:
                break
            group = SERIES_BY_FILM.get(movie.id, movie.id)
            if group not in used and movie.id not in hidden:
                alternatives.append(movie)
                used.add(group)
        recent_ids = ([row.movie_id for row in RecentView.query.filter_by(user_id=self.user.id)
                       .order_by(RecentView.opened.desc()).limit(12)] if self.user else self.guest_history)
        genres = Counter(g for m in catalogue for g in (m.genres or "").split("|") if g)
        collections = {g: [m for m in catalogue if g in (m.genres or "").split("|")][:12]
                       for g, _ in genres.most_common(4)}
        russian = [movie for movie in catalogue if movie.id in russian_catalogue_ids()]
        if russian:
            collections[RUSSIAN_SECTION] = russian[:12]
        return dict(featured=lead + alternatives, best=recommender.top(),
                    collections=collections, recent=[movies[i] for i in recent_ids if i in movies])

    def recommendations(self, mood=""):
        allowed = None
        if mood in MOODS:
            allowed = {movie.id for movie in self._catalogue()
                       if MOODS[mood].intersection((movie.genres or "").split("|"))}
        ratings, picks = self.user_ratings, sorted(self._marks("pick"))
        seen, less = self.seen_ids, self.less_ids
        ranked = self._rank_for_user(48, allowed)
        excluded = set(ratings) | set(picks) | seen | less
        available = allowed
        if excluded:
            available = (available - excluded if available is not None else
                         {movie.id for movie in self._catalogue()} - excluded)
        best = recommender.top(limit=36, allowed=available)
        basis = ranked or [(movie, "Оценка зрителей с учётом числа голосов.") for movie in best]
        main_cards = series_cards(basis, allowed=available)
        established = {SERIES_BY_FILM.get(card["movie"].id, card["movie"].id) for card in main_cards}
        russian = russian_catalogue_ids()
        strong = [i for i in sorted(ratings, key=ratings.get, reverse=True) if ratings[i] >= 8]
        preferred = strong + sorted(self.favorite_ids | self._marks("more")) + [p for p in picks if p not in ratings]
        positive = [i for i in dict.fromkeys(preferred) if i not in less and ratings.get(i, 10) >= 8]
        overlooked = {movie.id for movie in self._catalogue()
                       if SERIES_BY_FILM.get(movie.id, movie.id) not in established
                       and (movie.id in russian or 180 <= (movie.votes or 0) <= 2400)}
        if available is not None:
            overlooked &= available
        related = {movie.id for anchor in positive[:3] for movie in recommender.similar(anchor, limit=240, less=less)}
        if related and len(overlooked & related) >= 5:
            overlooked &= related
        gems = self._rank_for_user(20, overlooked) if ranked else []
        if not gems:
            gems = [(movie, "Оценка зрителей с учётом числа голосов.") for movie in recommender.top(16, overlooked)]
        discovery = series_cards(gems, limit=8, allowed=available)
        inserted = set()
        for position, card in zip((4, 9), discovery):
            if len(main_cards) > position:
                main_cards.insert(position, card)
                main_cards.pop()
                inserted.add(card["movie"].id)
        discovery = [card for card in discovery if card["movie"].id not in inserted]
        used = set(excluded)

        def remember(cards):
            for item in cards:
                group = item["series"]
                if group:
                    used.update(SERIES[group["id"]][1])
                else:
                    used.add(item["movie"].id)

        remember(main_cards)
        anchors = []
        anchor_series = []
        for i in positive[:2]:
            matches = recommender.similar(i, limit=60, less=less)
            cards = series_cards([(m, "") for m in matches], limit=10, allowed=available, excluded=used)
            if cards:
                anchor = db.session.get(Movie, i)
                anchors.append((anchor, [item["movie"] for item in cards]))
                anchor_series.append((anchor, cards))
                remember(cards)
        return dict(for_you=ranked[:12], moods=list(MOODS), best=best[:12], anchors=anchors,
                    series=main_cards, anchor_series=anchor_series, discovery=discovery)

    def tonight(self, mood="", minutes=120):
        if not isinstance(mood, str) or (mood and mood not in MOODS):
            raise ValueError("Выберите настроение.")
        if type(minutes) is not int or not 30 <= minutes <= 240:
            raise ValueError("Укажите время просмотра от 30 до 240 минут.")
        styles = MOODS.get(mood)
        allowed = {
            movie.id
            for movie in self._catalogue()
            if movie.runtime and 0 < movie.runtime <= minutes
            and (styles is None or styles.intersection((movie.genres or "").split("|")))
        }
        ratings, picks = self.user_ratings, self._marks("pick")
        seen, less = self.seen_ids, self.less_ids
        available = allowed - seen - less - picks - ratings.keys()
        personal = self._rank_for_user(3, available)
        if personal:
            return personal
        return [(movie, "Высоко оценили зрители.") for movie in recommender.top(limit=3, allowed=available)]

    @property
    def seen_ids(self):
        return self._marks("seen")

    @property
    def less_ids(self):
        return self._marks("less")

    def feedback(self, id, kind, active=True):
        self._require()
        if kind not in ("seen", "less", "more") or type(active) is not bool:
            raise ValueError("Некорректная отметка рекомендации.")
        if type(id) is not int or not db.session.get(Movie, id):
            raise ValueError("Фильм не найден.")
        mark = db.session.get(Mark, (self.user.id, id, kind))
        if active and mark is None:
            db.session.add(Mark(user_id=self.user.id, movie_id=id, kind=kind))
        elif not active and mark is not None:
            db.session.delete(mark)
        db.session.commit()

    def detail(self, id):
        movie = db.session.get(Movie, id)
        if not movie:
            raise ValueError("Фильм не найден.")
        related = recommender.similar(id, limit=48, less=self.less_ids)
        blocked = self.seen_ids | self.less_ids | self.user_ratings.keys()
        candidates = [item for item in related if item.id not in blocked]
        ranked = self._rank_for_user(len(candidates), {item.id for item in candidates}) if candidates else []
        priority = {item.id: i for i, (item, _) in enumerate(ranked)}
        context = sorted(enumerate(candidates), key=lambda pair: 3 * pair[0] + priority.get(pair[1].id, pair[0]))
        why = {item.id: reason for item, reason in ranked}
        grouped = series_cards([(item, why.get(item.id) or f"По содержанию похож на «{movie.title}».")
                                for _, item in context], limit=6, excluded=set(blocked) | {id})
        return dict(movie=movie, similar_movies=related[:8], franchise=series_timeline(id), next_to_watch=grouped)

    def onboarding_movies(self):
        selected, counts = [], Counter()
        for movie in self._catalogue():
            genre = (movie.genres or "").split("|")[0]
            if counts[genre] < 4:
                selected.append(movie)
                counts[genre] += 1
            if len(selected) == 24:
                break
        return selected

    def _read_swipes(self, likes, dislikes, passed=None):
        groups, answered = swipe_ids(likes, dislikes, passed)
        if answered and Movie.query.filter(Movie.id.in_(answered)).count() != len(answered):
            raise ValueError("Фильм не найден.")
        return groups, answered

    def onboarding_next(self, likes=None, dislikes=None, passed=None):
        self._require()
        if not self.needs_onboarding:
            return None
        (liked, disliked, _), answered = self._read_swipes(likes, dislikes, passed)
        return next_movie(recommender.get_index(), self._catalogue()[:200], liked, disliked, answered)

    def onboard_swipes(self, likes, dislikes):
        self._require()
        if not self.needs_onboarding:
            return
        (liked, disliked, _), _ = self._read_swipes(likes, dislikes)
        for ids, kind in ((liked, "pick"), (disliked, "less")):
            for movie_id in ids:
                db.session.merge(Mark(user_id=self.user.id, movie_id=movie_id, kind=kind))
        self.user.onboarded = True
        db.session.commit()

    def onboard(self, ids):
        self._require()
        ids = set(map(int, ids))
        if ids and (not 3 <= len(ids) <= 5 or Movie.query.filter(Movie.id.in_(ids)).count() != len(ids)):
            raise ValueError("Выберите от трёх до пяти фильмов.")
        Mark.query.filter_by(user_id=self.user.id, kind="pick").delete()
        db.session.add_all([Mark(user_id=self.user.id, movie_id=i, kind="pick") for i in ids])
        self.user.onboarded = True
        db.session.commit()

    def rate(self, id, score=UNSET, *, criteria=UNSET, mode=None):
        self._require()
        if type(id) is not int or not db.session.get(Movie, id):
            raise ValueError("Фильм не найден.")
        upsert_rating(self.user.id, id, rating_values(score, criteria), mode=mode)
        db.session.commit()

    def _toggle(self, id, kind):
        self._require()
        if not db.session.get(Movie, id):
            raise ValueError("Фильм не найден.")
        mark = db.session.get(Mark, (self.user.id, id, kind))
        if mark:
            db.session.delete(mark)
        else:
            db.session.add(Mark(user_id=self.user.id, movie_id=id, kind=kind))
        db.session.commit()

    def toggle_watch(self, id):
        self._toggle(id, "watch")

    def toggle_favorite(self, id):
        self._toggle(id, "favorite")

    def profile(self):
        self._require()
        rows = (Rating.query.filter_by(user_id=self.user.id).order_by(Rating.updated.desc())
                .populate_existing().all())
        history = [(db.session.get(Movie, r.movie_id), r.value) for r in rows]
        genres = Counter()
        for movie, score in history:
            if score >= 7:
                genres.update((movie.genres or "").split("|"))
        def movies(ids):
            return Movie.query.filter(Movie.id.in_(ids)).order_by(Movie.title).all()
        return dict(history=history, watchlist=movies(self.watch_ids), favorites=movies(self.favorite_ids),
                    seen=movies(self.seen_ids),
                    stats=dict(count=len(rows), average=round(sum(r.value for r in rows)/len(rows),1) if rows else 0,
                               personal_average=round(sum(r.personal_score for r in rows) / len(rows), 1) if rows else 0,
                               genres=[g for g, _ in genres.most_common(3) if g]))
