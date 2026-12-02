from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy(session_options={"expire_on_commit": False})


class Movie(db.Model):
    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    title = db.Column(db.Text, nullable=False)
    original_title = db.Column(db.Text, default="")
    year = db.Column(db.Integer)
    genres = db.Column(db.Text, default="")
    director = db.Column(db.Text, default="")
    cast = db.Column(db.Text, default="")
    overview = db.Column(db.Text, default="")
    tags = db.Column(db.Text, default="")
    rating = db.Column(db.Float, default=0)
    votes = db.Column(db.Integer, default=0)
    runtime = db.Column(db.Integer)
    poster_url = db.Column(db.Text, default="")
    backdrop_url = db.Column(db.Text, default="")


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(60), nullable=False)
    login_key = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    onboarded = db.Column(db.Boolean, default=False)


class Rating(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    movie_id = db.Column(db.ForeignKey("movie.id"), primary_key=True)
    value = db.Column(db.Integer, nullable=False)
    criteria = db.Column(db.JSON(none_as_null=True))
    mean_score = db.Column(db.Float)
    updated = db.Column(db.DateTime, nullable=False)
    __table_args__ = (db.CheckConstraint("value between 1 and 10"),)

    @property
    def personal_score(self):
        return self.mean_score if self.mean_score is not None else self.value


class Mark(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    movie_id = db.Column(db.ForeignKey("movie.id"), primary_key=True)
    kind = db.Column(db.String(12), primary_key=True)


class LoginSession(db.Model):
    token_hash = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)


class EveningVote(db.Model):
    lineup = db.Column(db.Text, primary_key=True)
    movie_id = db.Column(db.ForeignKey("movie.id"), primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    value = db.Column(db.Integer, nullable=False, default=0)
    __table_args__ = (db.CheckConstraint("value between -1 and 1"),)


class RecentView(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    movie_id = db.Column(db.ForeignKey("movie.id"), primary_key=True)
    opened = db.Column(db.DateTime, nullable=False)


class DiscoverySignal(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    kind = db.Column(db.String(12), primary_key=True)
    key = db.Column(db.String(120), primary_key=True)
    updated = db.Column(db.DateTime, nullable=False)


class Review(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    movie_id = db.Column(db.ForeignKey("movie.id"), primary_key=True)
    body = db.Column(db.Text, nullable=False)
    spoiler = db.Column(db.Boolean, nullable=False, default=False)
    updated = db.Column(db.DateTime, nullable=False)
