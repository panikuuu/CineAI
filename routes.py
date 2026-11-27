from __future__ import annotations

from collections import Counter
from datetime import date, datetime
import hashlib

import secrets
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models import db, LoginSession, Mark, Movie, Rating, RecentView, User
import recommender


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
        return [(movie, (movie.title.casefold(), (movie.original_title or "").casefold()),
                 ((movie.cast or "") + "|" + (movie.director or "")).casefold(),
                 frozenset((movie.genres or "").split("|"))) for movie in self._catalogue()]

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
            if query and not any(query in title for title in titles) and query not in credits:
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
            db.session.merge(RecentView(user_id=self.user.id, movie_id=movie_id, opened=datetime.utcnow()))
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
        return dict(featured=featured[offset:]+featured[:offset], best=recommender.top(),
                    collections=collections, recent=[movies[i] for i in recent_ids if i in movies])

    def recommendations(self, mood=""):
        moods = {"Лёгкое": {"Комедия","Семейный","Музыка"}, "Напряжённое": {"Триллер","Ужасы","Криминал"},
                 "На подумать": {"Детектив","Фантастика","Документальный"}}
        allowed = None
        if mood in moods:
            allowed = {movie.id for movie, _, _, genres in self._search_rows() if moods[mood] & genres}
        ratings, picks = self.user_ratings, sorted(self._marks("pick"))
        ranked = (recommender.recommend(ratings, picks, user_id=self.user.id, allowed=allowed)
                  if ratings or picks else [])
        anchors = []
        strong = [i for i in sorted(ratings, key=ratings.get, reverse=True) if ratings[i] >= 8]
        excluded = set(ratings) | set(picks)
        for i in list(dict.fromkeys(strong + [p for p in picks if p not in ratings]))[:2]:
            matches = [m for m in recommender.similar(i,limit=50)
                       if m.id not in excluded and (allowed is None or m.id in allowed)][:10]
            if matches:
                anchors.append((db.session.get(Movie,i), matches))
        return dict(for_you=ranked, moods=list(moods), best=recommender.top(allowed=allowed), anchors=anchors)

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
