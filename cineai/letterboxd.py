"""Preview and import ratings from a local Letterboxd account export."""

import base64
import binascii
from collections import defaultdict
import csv
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO, StringIO
import re
from unicodedata import normalize
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile, is_zipfile
import zlib

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import SQLAlchemyError

from cineai.models import Movie, Rating, db


MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_CSV_BYTES = 8 * 1024 * 1024
MAX_ZIP_ENTRIES = 2048
MAX_ROWS = 50_000
MAX_EXAMPLES_PER_REASON = 4


def _csv_text(data):
    if not isinstance(data, str) or not data or len(data) > 4 * ((MAX_FILE_BYTES + 2) // 3):
        raise ValueError("Выберите файл размером до 16 МБ.")
    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Не удалось прочитать файл.") from error
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("Выберите файл размером до 16 МБ.")

    stream = BytesIO(raw)
    if is_zipfile(stream) or raw.startswith(b"PK\x03\x04"):
        try:
            with ZipFile(stream) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ZIP_ENTRIES:
                    raise ValueError("В архиве слишком много файлов. Выберите сам ratings.csv.")
                matches = [item for item in entries if item.filename.casefold() == "ratings.csv"]
                if len(matches) != 1:
                    raise ValueError("В корне ZIP должен быть один файл ratings.csv.")
                item = matches[0]
                if item.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                    raise ValueError("Выберите ratings.csv или ZIP из настроек Letterboxd.")
                if item.file_size > MAX_CSV_BYTES:
                    raise ValueError("Файл ratings.csv должен быть не больше 8 МБ.")
                with archive.open(item) as ratings:
                    raw = ratings.read(MAX_CSV_BYTES + 1)
        except (BadZipFile, EOFError, NotImplementedError, RuntimeError, zlib.error) as error:
            raise ValueError("Не удалось прочитать ratings.csv из архива.") from error
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError("Файл ratings.csv должен быть не больше 8 МБ.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Сохраните ratings.csv в кодировке UTF-8.") from error


def _title(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def _columns(header):
    normalized = [value.strip().casefold() for value in header]
    names = [index for index, value in enumerate(normalized) if value in {"name", "title"}]
    if len(names) != 1 or normalized.count("year") != 1 or normalized.count("rating") != 1:
        raise ValueError("Нужен ratings.csv со столбцами Name или Title, Year и Rating.")
    day = normalized.index("date") if normalized.count("date") == 1 else None
    return names[0], normalized.index("year"), normalized.index("rating"), day


def _score(raw):
    if len(raw) > 12 or not re.fullmatch(r"[0-5](?:[.,][0-9]+)?", raw):
        return None
    score = Decimal(raw.replace(",", ".")) * 2
    if 1 <= score <= 10 and score == score.to_integral_value():
        return int(score)
    return None


def _rating_date(row, index):
    if index is None or index >= len(row):
        return None
    try:
        return datetime.combine(date.fromisoformat(row[index].strip()), time())
    except ValueError:
        return None


def _catalog_index():
    index = defaultdict(set)
    for movie_id, title, original_title, year in db.session.query(Movie.id, Movie.title, Movie.original_title, Movie.year):
        if year is None:
            continue
        for value in (title, original_title):
            if value and (name := _title(value)):
                index[name, year].add(movie_id)
    return index


def _match_ratings(content, report):
    catalog = _catalog_index()
    matches = defaultdict(list)
    rows = csv.reader(StringIO(content, newline=""), strict=True)
    try:
        name_col, year_col, score_col, date_col = _columns(next(rows, []))
        last_required = max(name_col, year_col, score_col)
        for row_number, row in enumerate(rows, start=1):
            if row_number > MAX_ROWS:
                raise ValueError("В одном файле может быть до 50 000 строк с оценками.")
            if not any(value.strip() for value in row):
                continue
            report["rows"] += 1
            if len(row) <= last_required:
                report["invalid"] += 1
                continue
            name, year, raw_score = (row[index].strip() for index in (name_col, year_col, score_col))
            score = _score(raw_score)
            if not name or len(name) > 300 or not re.fullmatch(r"[0-9]{4}", year) or score is None:
                report["invalid"] += 1
                continue
            year = int(year)
            ids = catalog.get((_title(name), year), set())
            if len(ids) != 1:
                reason = "ambiguous" if ids else "missing"
                report[reason] += 1
                _example(report, name, year, reason)
                continue
            movie_id = next(iter(ids))
            matches[movie_id].append((score, _rating_date(row, date_col), name, year))
    except csv.Error as error:
        raise ValueError("Не удалось прочитать строки ratings.csv.") from error
    return matches


def _example(report, name, year, reason):
    if sum(item["reason"] == reason for item in report["examples"]) < MAX_EXAMPLES_PER_REASON:
        title = name if len(name) <= 120 else f"{name[:119]}…"
        item = {"name": title, "year": year, "reason": reason}
        if item not in report["examples"]:
            report["examples"].append(item)


def import_letterboxd(service, data, apply=False):
    service._require()
    if type(apply) is not bool:
        raise ValueError("Некорректное подтверждение импорта.")
    content = _csv_text(data)
    report = dict.fromkeys(("rows", "ready", "imported", "existing", "missing", "ambiguous", "duplicates", "conflicts", "invalid"), 0)
    report["examples"] = []
    matches = _match_ratings(content, report)
    user_id = service.user.id
    existing_ids = {movie_id for (movie_id,) in db.session.query(Rating.movie_id).filter_by(user_id=user_id)}
    now = datetime.utcnow()
    candidates = []
    for movie_id, records in matches.items():
        score, _, name, year = records[0]
        if any(value != score for value, _, _, _ in records):
            report["conflicts"] += len(records)
            _example(report, name, year, "conflict")
            continue
        report["duplicates"] += len(records) - 1
        if movie_id in existing_ids:
            report["existing"] += 1
            continue
        updated = max((day for _, day, _, _ in records if day and day <= now), default=now)
        candidates.append({"user_id": user_id, "movie_id": movie_id, "value": score,
                           "explicit_score": True, "updated": updated})

    if apply and candidates:
        table = Rating.__table__
        statement = insert(table).on_conflict_do_nothing(index_elements=[table.c.user_id, table.c.movie_id])
        try:
            result = db.session.execute(statement, candidates)
            inserted = result.rowcount
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise
        report["imported"] = inserted
        report["existing"] += len(candidates) - inserted
    elif not apply:
        report["ready"] = len(candidates)
    return report
