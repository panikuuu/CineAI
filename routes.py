from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
import gzip
import hashlib
import json

import secrets
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import db, LoginSession, Mark, Movie, Rating, RecentView, User
import recommender
from taste import next_movie, swipe_ids
from reviews import review_adjustments
from franchises import SERIES, series_cards
from film_metadata import film_facets


MOODS = {
    "Лёгкое": {"Комедия", "Семейный", "Музыка"},
    "Напряжённое": {"Триллер", "Ужасы", "Криминал"},
    "На подумать": {"Детектив", "Фантастика", "Документальный"},
}


RUSSIAN_SECTION = "Русскоязычное кино"


@lru_cache(maxsize=1)
def russian_catalogue_ids():
    path = Path(__file__).parent / "data" / "russian-catalog.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return frozenset(movie["id"] for movie in json.load(stream))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Service:
    def __init__(self, storage):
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
        user = User.query.filter_by(login_key=username.strip().casefold()).first()
        if not user or not check_password_hash(user.password_hash, password):
            raise ValueError("Проверьте имя и пароль.")
        self._start_session(user)

    def _start_session(self, user):
        self.logout()
        token = secrets.token_urlsafe(32)
        db.session.add(LoginSession(token_hash=digest(token), user_id=user.id))
        db.session.commit()
        self.token_file.write_text(token)
        self.user = user

    def logout(self):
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
        return {r.movie_id: r.value for r in Rating.query.filter_by(user_id=self.user.id)} if self.user else {}

    @lru_cache(maxsize=1)
    def _catalogue(self):
        return sorted(Movie.query.all(), key=lambda m: m.votes or 0, reverse=True)

    @lru_cache(maxsize=1)
    def _search_rows(self):
        russian = russian_catalogue_ids()
        return [
            (movie, (movie.title.casefold(), (movie.original_title or "").casefold()),
             ((movie.cast or "") + "|" + (movie.director or "")).casefold(),
             frozenset((movie.genres or "").split("|")) | frozenset(film_facets(movie)) |
             ({RUSSIAN_SECTION} if movie.id in russian else set()))
            for movie in self._catalogue()
        ]

    def catalog(self, q="", genre="", year="", min_rating="", page=1, year_from="", year_to=""):
        query = q.strip().casefold()
        selected = set(genre if isinstance(genre, (list, set, tuple)) else [genre]) - {""}
        rows = self._search_rows()
        genres = sorted({g for _, _, _, tags in rows for g in tags if g})
        lower, upper = int(year or year_from or 0), int(year or year_to or 9999)
        minimum = float(min_rating or 0)
        matches = []
        for movie, titles, credits, tags in rows:
            if not selected.issubset(tags) or not lower <= (movie.year or 0) <= upper or (movie.rating or 0) < minimum:
                continue
            if (query and not any(query in title for title in titles) and query not in credits
                    and not any(query == tag.casefold() for tag in tags)):
                continue
            priority = (0 if query in titles else 1 if any(t.startswith(query) for t in titles)
                        else 2 if any(query in t for t in titles) else 3)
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

    def home(self):
        catalogue = self._catalogue()
        featured_ids = (27205,157336,155,19995,550,680,13,671,129,603,120,862)
        movies = {m.id:m for m in catalogue}
        featured = [movies[i] for i in featured_ids if i in movies]
        offset = date.today().toordinal() % max(1,len(featured))
        recent_ids = ([row.movie_id for row in RecentView.query.filter_by(user_id=self.user.id)
                       .order_by(RecentView.opened.desc()).limit(12)] if self.user else self.guest_history)
        genres = Counter(g for m in catalogue for g in (m.genres or "").split("|") if g)
        collections = {g: [m for m in catalogue if g in (m.genres or "").split("|")][:12]
                       for g, _ in genres.most_common(4)}
        russian = [movie for movie in catalogue if movie.id in russian_catalogue_ids()]
        if russian:
            collections[RUSSIAN_SECTION] = russian[:12]
        return dict(featured=featured[offset:]+featured[:offset], best=recommender.top(),
                    collections=collections, recent=[movies[i] for i in recent_ids if i in movies])

    def recommendations(self, mood=""):
        allowed = None
        if mood in MOODS:
            allowed = {movie.id for movie in self._catalogue()
                       if MOODS[mood].intersection((movie.genres or "").split("|"))}
        ratings, picks = self.user_ratings, sorted(self._marks("pick"))
        seen, less = self.seen_ids, self.less_ids
        ranked = (recommender.recommend(
            ratings, picks, limit=36, user_id=self.user.id, allowed=allowed,
            seen=seen, less=less, review_boost=review_adjustments(self, ratings),
        ) if ratings or picks or less else [])
        excluded = set(ratings) | set(picks) | seen | less
        available = allowed
        if excluded:
            available = (available - excluded if available is not None else
                         {movie.id for movie in self._catalogue()} - excluded)
        best = recommender.top(limit=36, allowed=available)
        main_cards = series_cards(ranked or [(m, "") for m in best], allowed=available)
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
        strong = [i for i in sorted(ratings, key=ratings.get, reverse=True) if ratings[i] >= 8]
        positive = (i for i in dict.fromkeys(strong + [p for p in picks if p not in ratings]) if i not in less)
        for i in list(positive)[:2]:
            matches = recommender.similar(i, limit=60, less=less)
            cards = series_cards([(m, "") for m in matches], limit=10, allowed=available, excluded=used)
            if cards:
                anchor = db.session.get(Movie, i)
                anchors.append((anchor, [item["movie"] for item in cards]))
                anchor_series.append((anchor, cards))
                remember(cards)
        return dict(for_you=ranked[:12], moods=list(MOODS), best=best[:12], anchors=anchors,
                    series=main_cards, anchor_series=anchor_series)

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
        if self.user and (ratings or picks or less):
            return recommender.recommend(
                ratings, sorted(picks), limit=3, user_id=self.user.id,
                allowed=available, seen=seen, less=less, review_boost=review_adjustments(self, ratings),
            )
        return [(movie, "Высоко оценили зрители.") for movie in recommender.top(limit=3, allowed=available)]

    @property
    def seen_ids(self):
        return self._marks("seen")

    @property
    def less_ids(self):
        return self._marks("less")

    def feedback(self, id, kind, active=True):
        self._require()
        if kind not in ("seen", "less") or type(active) is not bool:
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
        return dict(movie=movie, similar_movies=recommender.similar(id))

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

    def rate(self, id, score):
        self._require()
        score = int(score)
        if not 1 <= score <= 10 or not db.session.get(Movie, id):
            raise ValueError("Выберите фильм и оценку от 1 до 10.")
        db.session.merge(Rating(user_id=self.user.id, movie_id=id, value=score, updated=datetime.utcnow()))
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
        rows = Rating.query.filter_by(user_id=self.user.id).order_by(Rating.updated.desc()).all()
        history = [(db.session.get(Movie, r.movie_id), r.value) for r in rows]
        genres = Counter()
        for movie, score in history:
            if score >= 7:
                genres.update((movie.genres or "").split("|"))
        def movies(ids):
            return Movie.query.filter(Movie.id.in_(ids)).order_by(Movie.title).all()
        return dict(history=history, watchlist=movies(self.watch_ids), favorites=movies(self.favorite_ids),
                    stats=dict(count=len(rows), average=round(sum(r.value for r in rows)/len(rows),1) if rows else 0,
                               genres=[g for g, _ in genres.most_common(3) if g]))
