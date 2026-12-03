"""Personal scores and their projection onto the recommendation scale."""

from datetime import datetime

from sqlalchemy.dialects.sqlite import insert

from cineai.models import Rating, db


CRITERIA = ("story", "acting", "direction", "visual_sound", "atmosphere")
UNSET = object()


def initialize_database():
    with db.engine.begin() as connection:
        # Serialize schema initialization, including the check and ALTER on an old database.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        db.metadata.create_all(connection)
        columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(rating)")}
        if "criteria" not in columns:
            connection.exec_driver_sql("ALTER TABLE rating ADD COLUMN criteria JSON")
        if "explicit_score" not in columns:
            connection.exec_driver_sql("ALTER TABLE rating ADD COLUMN explicit_score BOOLEAN NOT NULL DEFAULT 0")
        if "mean_score" not in columns:
            connection.exec_driver_sql("ALTER TABLE rating ADD COLUMN mean_score FLOAT")
            table = Rating.__table__
            rows = connection.execute(db.select(table.c.user_id, table.c.movie_id, table.c.criteria)
                                      .where(table.c.criteria.is_not(None))).all()
            for user_id, movie_id, criteria in rows:
                if criteria is not None:
                    connection.execute(table.update().where(table.c.user_id == user_id,
                                                            table.c.movie_id == movie_id)
                                       .values(**rating_values(UNSET, criteria)))


def calculate_total(criteria):
    if (
        not isinstance(criteria, dict)
        or criteria.keys() != set(CRITERIA)
        or any(type(value) is not int or not 1 <= value <= 10 for value in criteria.values())
    ):
        raise ValueError("Выберите целое число от 1 до 10 для каждого из пяти критериев.")
    return sum(criteria.values()) / len(CRITERIA)


def rating_values(score, criteria):
    if criteria is not UNSET:
        if score is not UNSET:
            raise ValueError("Передайте либо пять критериев, либо балл по прежней шкале.")
        total = calculate_total(criteria)
        # Five integers yield increments of 0.2, so there are no half-point ties.
        return {"value": round(total), "criteria": criteria, "mean_score": total}
    if type(score) is not int or not 1 <= score <= 10:
        raise ValueError("Выберите оценку от 1 до 10.")
    return {"value": score, "criteria": None, "mean_score": None}


def upsert_rating(user_id, movie_id, values, *, preserve_matching_score=False, mode=None):
    has_criteria = values["criteria"] is not None
    if mode is not None and mode != ("breakdown" if has_criteria else "impression"):
        raise ValueError("Способ оценки не соответствует переданным баллам.")
    values = {**values, "explicit_score": not has_criteria, "updated": datetime.utcnow()}
    changes = values.copy()
    if mode == "impression":
        del changes["criteria"], changes["mean_score"]
    elif mode == "breakdown":
        # A plain score from an older database is also an explicit impression.
        has_impression = db.or_(Rating.explicit_score, Rating.criteria.is_(None))
        changes["explicit_score"] = has_impression
        changes["value"] = db.case((has_impression, Rating.value), else_=values["value"])
    statement = insert(Rating).values(user_id=user_id, movie_id=movie_id, **values)
    db.session.execute(statement.on_conflict_do_update(
        index_elements=[Rating.user_id, Rating.movie_id],
        set_=changes,
        where=Rating.value != values["value"] if preserve_matching_score else None,
    ))
    cached = db.session.identity_map.get(db.session.identity_key(Rating, (user_id, movie_id)))
    if cached is not None:
        db.session.expire(cached)
