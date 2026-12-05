"""Interpret movie requests against the local catalog."""
import re

from cineai.discovery import movie_topics


GENRES = {
    "детектив": "Детектив", "комеди": "Комедия", "драм": "Драма", "триллер": "Триллер",
    "фантастик": "Фантастика", "фэнтези": "Фэнтези", "ужас": "Ужасы", "мульт": "Мультфильм",
    "приключен": "Приключения", "вестерн": "Вестерн", "боевик": "Боевик", "мелодрам": "Мелодрама",
    "документаль": "Документальный", "криминал": "Криминал", "семейн": "Семейный",
}
VIOLENCE = {"жестокость", "кровопролитие", "насилие", "пытки", "жестокое насилие", "слэшер", "убийства"}
VIOLENT_TAG = re.compile(r"\b(gore|graphic violence|torture|sadism|slasher|mutilation|body horror)\b", re.I)
VIOLENT_SUMMARY = re.compile(r"\b(кровав\w*|пытк\w*|расчлен\w*|садист\w*)", re.I)


def read_duration(text):
    if re.search(r"\bполтора\s+час", text):
        return 90
    hours = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:ч\b|час\w*)", text)
    minutes = re.search(r"\b(\d{1,3})\s*мин", text)
    if hours or minutes:
        whole = float(hours[1].replace(",", ".")) * 60 if hours else 0
        extra = int(minutes[1]) if minutes else 0
        return round(whole + extra)
    word = re.search(r"\b(один|два|три)\s+час", text)
    if word:
        return {"один": 60, "два": 120, "три": 180}[word[1]]
    return 60 if re.search(r"\bна\s+час\b", text) else None


def parse_query(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 160:
        raise ValueError("Опишите фильм в двух или нескольких словах.")
    text = query.casefold().replace("ё", "е")
    folded = lambda genre: genre.casefold().replace("ё", "е")
    excluded = set()
    included = set()
    for stem, genre in GENRES.items():
        if re.search(r"\b(?:без|кроме)\s+" + stem, text):
            excluded.add(folded(genre))
        elif re.search(r"\b" + stem, text):
            included.add(folded(genre))
    limit = read_duration(text)
    if limit is not None and not 30 <= limit <= 240:
        raise ValueError("Укажите длительность от 30 до 240 минут.")
    gentle = bool(re.search(r"\bбез\s+(жест[ио]|насили|кров|трэш)", text))
    russian = bool(re.search(r"\b(русск\w*|российск\w*)\s+(кино|фильм|детектив|комеди)", text))
    return included, excluded, limit, gentle, russian


def choose(service, query, russian_ids):
    import cineai.recommender as recommender

    included, excluded, limit, gentle, russian = parse_query(query)
    allowed = set()
    explicit_matches = set()
    for movie in service._catalogue():
        if limit and not (movie.runtime and 0 < movie.runtime <= limit):
            continue
        if russian and movie.id not in russian_ids:
            continue
        labels = {label.replace("ё", "е") for label in movie_topics(movie)}
        if included - labels or excluded & labels:
            continue
        native = {genre.casefold().replace("ё", "е") for genre in recommender.parts(movie.genres)}
        if gentle:
            if "ужасы" in labels or labels.intersection(VIOLENCE) or VIOLENT_TAG.search(movie.tags or ""):
                continue
            if ("боевик" in native and "боевик" not in included) or VIOLENT_SUMMARY.search(movie.overview or ""):
                continue
        allowed.add(movie.id)
        if included and included <= native:
            explicit_matches.add(movie.id)
    allowed = service.unseen_series(allowed)
    native_matches = explicit_matches & allowed
    from cineai.franchises import distinct_films
    if len(list(distinct_films(native_matches))) >= 3:
        allowed = native_matches
    if not (included or excluded or gentle or russian):
        index = recommender.get_index()
        if index is not None:
            words = index.vectorizer.transform([query])
            scores = (index.terms @ words.T).toarray().ravel()
            shortlist = sorted(allowed, key=lambda key: -scores[index.positions[key]])[:80]
            if shortlist and scores[index.positions[shortlist[0]]] > .03:
                allowed = set(shortlist)
            elif limit is None:
                return [], "Уточните жанр, тему или сколько времени есть на фильм."
    from cineai.franchises import series_cards
    result = service._rank_for_user(12, allowed)
    if not result:
        result = [(movie, "Оценка зрителей с учётом числа голосов.") for movie in recommender.top(12, allowed)]
    result = [(card["movie"], card["reason"]) for card in series_cards(result, limit=3, allowed=allowed)]
    details = sorted(included) + ([f"до {limit} мин"] if limit else [])
    details += sorted(f"без жанра «{genre}»" for genre in excluded)
    if gentle:
        details.append("без ужасов и отметок крайнего насилия")
    if russian:
        details.append("русскоязычное кино")
    return result, " · ".join(details) or "По теме запроса"
