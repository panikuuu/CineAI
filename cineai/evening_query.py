"""Interpret a viewing request and match it against the local catalogue."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import re

from cineai.film_traits import normalize, terms
from cineai.franchises import distinct_films


GENRES = {
    "детектив": "Детектив", "комеди": "Комедия", "драм": "Драма", "триллер": "Триллер",
    "фантастик": "Фантастика", "фантастич": "Фантастика", "фэнтези": "Фэнтези", "ужас": "Ужасы", "мульт": "Мультфильм",
    "приключен": "Приключения", "вестерн": "Вестерн", "боевик": "Боевик", "мелодрам": "Мелодрама",
    "документаль": "Документальный", "криминал": "Криминал", "семейн": "Семейный",
    "военн": "Военный", "историческ": "История", "мюзикл": "Мюзикл", "анимаци": "Мультфильм",
    "хоррор": "Ужасы", "страшил": "Ужасы", "слэшер": "Ужасы", "трагикомеди": "Комедия",
}
MOOD_GENRES = {
    "смешн": "Комедия", "посме": "Комедия", "рассме": "Комедия", "повесел": "Комедия",
    "юмор": "Комедия", "забавн": "Комедия", "весел": "Комедия", "легк": "Комедия",
    "напряженн": "Триллер", "остросюжет": "Триллер", "щекоч": "Триллер",
    "романтич": "Мелодрама", "страшн": "Ужасы",
}
SUBGENRES = {
    "психологический триллер": r"психологическ\w*\s+триллер\w*",
    "романтическая комедия": r"романтическ\w*\s+комеди\w*",
    "черная комедия": r"черн\w*\s+комеди\w*",
    "научная фантастика": r"научн\w*[- ]+фантасти\w*",
}
THEME = re.compile(r"\b(?:про|об?)\s+([^,.;!?]+)")
TOPIC_WORDS = re.compile(r"[^\W\d_]+")
TOPIC_FILLER = {"и", "или", "на", "в", "во", "с", "зачем", "то", "как", "которые", "который",
                "вечер", "вечера", "сегодня", "мы", "они", "что", "не"}
THEME_ALIASES = {
    "ограбления": r"\b(?:ограб\w*|грабеж\w*|heist\w*|bank robber\w*)",
    "путешествия во времени": r"\b(?:путешеств\w*\s+во времени|машин\w*\s+времени|time travel\w*)",
    "космос": r"\b(?:космос\w*|космическ\w*|космонавт\w*|астронавт\w*|space travel\w*|astronaut\w*)",
    "выживание": r"\b(?:выжива\w*|выжить|survival)\b",
}
NEGATION = re.compile(r"\b(?:не\s+было|не\s+надо|не\s+хочу|никак\w*|без|кроме|не)\b")
ADDITION = re.compile(r"^\s*(?:,\s*)?(?:и\b|или\b|ни\b|а также\b)\s*")
CONTRAST = re.compile(r"\b(?:но|зато|а вот|а|лучше)\b|[.;!?]")
GENTLE = re.compile(r"\b(?:без|не надо)\s+(?:лишн\w*\s+)?(?:жест[ои]\w*|насили\w*|кров\w*|трэш\w*)")
RUSSIAN = re.compile(r"\b(?:русск\w*|российск\w*|отечественн\w*)\b")
ANY_GENRE = re.compile(r"\b(?:любой жанр|жанр не важен|без разницы|на ваш выбор|что угодно)\b")
VIOLENCE = {"жестокость", "кровопролитие", "насилие", "пытки", "жестокое насилие", "слэшер", "убийства"}
VIOLENT_TAG = re.compile(r"\b(gore|graphic violence|torture|sadism|slasher|mutilation|body horror)\b", re.I)
VIOLENT_SUMMARY = re.compile(r"\b(кровав\w*|пытк\w*|расчлен\w*|садист\w*)", re.I)

HOUR_VALUES = {"полтора": 90, "полутора": 90, "один": 60, "одного": 60,
               "два": 120, "двух": 120, "три": 180, "трех": 180}
HOURS = (
    r"(?:(?P<hours>\d+(?:[.,]\d+)?|" + "|".join(HOUR_VALUES) + r")\s*)?"
    r"(?:час(?:а|ов)?|ч)(?:\s*(?P<extra>\d{1,3})\s*(?:мин\w*|м)?)?"
)
DURATION = re.compile(
    r"\b(?:(?P<bound>не длиннее|не короче|не менее|не более|не больше|не меньше|"
    r"максимум|минимум|больше|меньше|дольше|короче|до|от|на|за)\s+)?"
    r"(?:" + HOURS + r"|(?P<minutes>\d{1,3})\s*(?:мин\w*|м))\b"
)
DURATION_RANGE = re.compile(r"\b(?:от\s+)?(?P<low>\d{1,3})\s*(?:[–—-]|до)\s*(?P<high>\d{1,3})\s*мин\w*\b")
YEAR = re.compile(r"\b(?P<bound>не раньше|не позже|после|позже|до|раньше|с)\s+(?P<year>(?:19|20)\d{2})\b")
CLARIFICATION_OPTIONS = tuple((name, value) for name, value in (
    ("Комедия", "комедия"), ("Триллер", "триллер"), ("Детектив", "детектив"),
    ("Драма", "драма"), ("Любой жанр", "any"),
))


def word_pattern(stems):
    return re.compile(r"\b(?:" + "|".join(stems) + r")\w*")


GENRE_WORD = word_pattern(GENRES)
MOOD_WORD = word_pattern(MOOD_GENRES)
SUBGENRE_WORD = re.compile(r"\b(?:" + "|".join(SUBGENRES.values()) + r")\b")


def genre_name(word, vocabulary):
    return next(normalize(genre) for stem, genre in vocabulary.items() if word.startswith(stem))


def genre_clauses(text, pattern, vocabulary):
    included, excluded = [], set()
    previous_end, previous_excluded = 0, False
    for match in pattern.finditer(text):
        gap = text[previous_end:match.start()]
        clause = CONTRAST.split(gap)[-1]
        continuation = ADDITION.match(clause) or (clause.strip() == "," and match[0].endswith(("ов", "ев", "ей", "ий")))
        negative = bool(NEGATION.search(clause)) or bool(previous_excluded and continuation)
        genre = genre_name(match[0], vocabulary)
        if negative:
            excluded.add(genre)
        elif included and re.fullmatch(r"\s+(?:или|либо)\s+", gap):
            included[-1].add(genre)
        else:
            included.append({genre})
        previous_end, previous_excluded = match.end(), negative
    return included, excluded


def duration_limits(text):
    low, high = None, None
    span = DURATION_RANGE.search(text)
    if span:
        low, high = int(span["low"]), int(span["high"])
        text = DURATION_RANGE.sub(" ", text)
    for match in DURATION.finditer(text):
        hours = match["hours"]
        if match["minutes"]:
            value = int(match["minutes"])
        elif hours in HOUR_VALUES:
            value = HOUR_VALUES[hours]
        else:
            value = round(60 * float((hours or "1").replace(",", ".")))
        value += int(match["extra"] or 0)
        bound = match["bound"]
        if bound in {"от", "минимум", "не менее", "не меньше", "не короче", "больше", "дольше"}:
            value += bound in {"больше", "дольше"}
            low = max(low or 0, value)
        else:
            value -= bound in {"меньше", "короче"}
            high = value if high is None else min(high, value)
    if any(value is not None and not 1 <= value <= 600 for value in (low, high)):
        raise ValueError("Укажите длительность от 1 до 600 минут.")
    return low, high


def read_duration(text):
    return duration_limits(normalize(text))[1]


def year_limits(text):
    low, high = None, None
    for match in YEAR.finditer(text):
        value = int(match["year"])
        bound = match["bound"]
        if bound in {"с", "после", "позже", "не раньше"}:
            low = max(low or 0, value + (bound in {"после", "позже"}))
        else:
            value -= bound in {"до", "раньше"}
            high = value if high is None else min(high, value)
    return low, high


@dataclass
class Intent:
    included: list[set[str]]
    excluded: set[str]
    minimum: int | None
    maximum: int | None
    earliest: int | None
    latest: int | None
    gentle: bool
    russian: bool
    any_genre: bool
    themes: list[tuple[str, tuple[re.Pattern, ...]]] = field(default_factory=list)
    subgenres: set[str] = field(default_factory=set)

    def summary(self):
        details = [" или ".join(sorted(group)) for group in self.included]
        details += sorted(self.subgenres)
        details += [theme for theme, _ in self.themes]
        details += [f"от {self.minimum} мин"] if self.minimum is not None else []
        details += [f"до {self.maximum} мин"] if self.maximum is not None else []
        details += [f"с {self.earliest} года"] if self.earliest is not None else []
        details += [f"по {self.latest} год"] if self.latest is not None else []
        details += sorted(f"без жанра «{genre}»" for genre in self.excluded)
        if self.gentle:
            details.append("без ужасов и отметок крайнего насилия")
        if self.russian:
            details.append("русскоязычное кино")
        return " · ".join(details) or "Любой жанр"


def theme_patterns(text):
    themes = []
    for match in THEME.finditer(text):
        phrase = re.split(r"\b(?:без|кроме|до|от|после|не более|не меньше|максимум|минимум|"
                          r"на вечер|на \d|на полтора|на час)\b", match[1])[0].strip()
        words = [word for word in TOPIC_WORDS.findall(phrase) if word not in TOPIC_FILLER and len(word) >= 3]
        if words:
            known = next((alias for alias in THEME_ALIASES.values() if re.search(alias, phrase)), None)
            # A short word prefix tolerates Russian noun cases in summaries without a network model.
            stems = [word[:-2] if len(word) >= 7 else word[:-1] if len(word) >= 5 else word for word in words]
            patterns = [re.compile(r"\b" + stem + r"\w*") for stem in stems]
            if known:
                patterns[0] = re.compile(known)
            themes.append((phrase, tuple(patterns)))
    return themes


def interpret(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 160:
        raise ValueError("Опишите фильм в двух или нескольких словах.")
    text = normalize(query)
    minimum, maximum = duration_limits(text)
    earliest, latest = year_limits(text)
    # Keep numbers and plot words out of genre parsing: «фильм про ужасы войны»
    # asks for a subject, while «без ужасов» is a genre exclusion.
    genre_text = YEAR.sub(" ", DURATION.sub(" ", DURATION_RANGE.sub(" ", text)))
    genre_text = THEME.sub(lambda match: re.sub(r"^.*?(?=\b(?:без|кроме|но)\b|$)", " ", match[0], count=1),
                         genre_text)
    gentle = bool(GENTLE.search(genre_text))
    genre_text = GENTLE.sub(" ", genre_text)
    included, excluded = genre_clauses(genre_text, GENRE_WORD, GENRES)
    if not included:
        included, mood_exclusions = genre_clauses(genre_text, MOOD_WORD, MOOD_GENRES)
        excluded |= mood_exclusions
    subgenres = {label for label, pattern in SUBGENRES.items()
                 if any(re.fullmatch(pattern, word[0]) for word in SUBGENRE_WORD.finditer(genre_text))
                 and not any(genre in excluded for genre in catalogue_genres({label}))}
    return Intent(included, excluded, minimum, maximum, earliest, latest, gentle,
                  bool(RUSSIAN.search(genre_text)), bool(ANY_GENRE.search(genre_text)),
                  theme_patterns(text), subgenres)


def parse_query(query):
    """Keep the original parser result available to existing callers."""
    intent = interpret(query)
    return set().union(*intent.included), intent.excluded, intent.maximum, intent.gentle, intent.russian


@lru_cache(maxsize=512)
def expanded_genres(label):
    normalized = normalize(label)
    return frozenset({normalized, *(genre_name(word[0], GENRES) for word in GENRE_WORD.finditer(normalized))})


def catalogue_genres(labels):
    return frozenset().union(*(expanded_genres(label) for label in labels))


def hits_year(movie, intent):
    if intent.earliest is not None and (not movie.year or movie.year < intent.earliest):
        return False
    return intent.latest is None or bool(movie.year and movie.year <= intent.latest)


def hits_theme(movie, labels, intent):
    if not intent.themes:
        return True
    text = normalize(" ".join((movie.title or "", movie.overview or "", movie.tags or "", " ".join(labels))))
    return all(pattern.search(text) for _, patterns in intent.themes for pattern in patterns)


def content_matches(service, russian_ids, intent):
    candidates = []
    for movie, _, _, labels in service._search_rows():
        if (intent.russian and movie.id not in russian_ids) or not hits_year(movie, intent):
            continue
        genres = catalogue_genres(labels)
        if any(not (group & genres) for group in intent.included) or intent.excluded & genres:
            continue
        if not intent.subgenres <= genres or not hits_theme(movie, genres, intent):
            continue
        native = set(map(normalize, terms(movie.genres)))
        if intent.gentle and (
            "ужасы" in genres or VIOLENCE & genres or VIOLENT_TAG.search(movie.tags or "")
            or ("боевик" in native and not any("боевик" in group for group in intent.included))
            or VIOLENT_SUMMARY.search(movie.overview or "")
        ):
            continue
        candidates.append((movie, bool(intent.included) and all(group & native for group in intent.included)))
    unseen = service.unseen_series(movie.id for movie, _ in candidates)
    return [(movie, native) for movie, native in candidates if movie.id in unseen]


def hits_duration(runtime, intent, *, ignore_minimum=False, ignore_maximum=False):
    minimum = None if ignore_minimum else intent.minimum
    maximum = None if ignore_maximum else intent.maximum
    if minimum is None and maximum is None:
        return True
    return bool(runtime and runtime > 0 and (minimum is None or minimum <= runtime)
                and (maximum is None or runtime <= maximum))


def suggest_relaxation(candidates, intent):
    if intent.maximum is not None:
        longer = [movie.runtime for movie, _ in candidates if movie.runtime and movie.runtime > intent.maximum
                  and hits_duration(movie.runtime, intent, ignore_maximum=True)]
        if longer:
            return f"Попробуйте увеличить лимит до {min(longer)} минут."
    if intent.minimum is not None:
        shorter = [movie.runtime for movie, _ in candidates if movie.runtime and 0 < movie.runtime < intent.minimum
                   and hits_duration(movie.runtime, intent, ignore_minimum=True)]
        if shorter:
            return f"Попробуйте снизить нижнюю границу до {max(shorter)} минут."
    if intent.earliest is not None or intent.latest is not None:
        return "Попробуйте расширить диапазон годов выпуска."
    if intent.subgenres or intent.themes:
        return "Попробуйте убрать уточнение о поджанре." if intent.subgenres else "Попробуйте описать тему шире."
    if intent.included:
        return "Попробуйте выбрать другой жанр, сохранив остальные ограничения."
    return "Попробуйте убрать одно из ограничений."


def search(service, query, russian_ids, answer=None):
    intent = interpret(query)
    requires_clarification = not (intent.included or intent.themes or intent.any_genre)
    if answer is not None:
        options = {value for _, value in CLARIFICATION_OPTIONS}
        if not requires_clarification or not isinstance(answer, str) or answer not in options:
            raise ValueError("Выберите ответ на уточняющий вопрос.")
        if answer != "any":
            intent.included.append({answer})
    elif requires_clarification:
        options = [{"label": label, "value": value} for label, value in CLARIFICATION_OPTIONS
                   if value not in intent.excluded]
        return {"status": "clarification", "films": [], "interpreted": "",
                "clarification": {"question": "Какой жанр вам хочется посмотреть?", "options": options}}

    candidates = content_matches(service, russian_ids, intent)
    available = [(movie.id, native) for movie, native in candidates if hits_duration(movie.runtime, intent)]
    allowed = {key for key, _ in available}
    native = {key for key, native in available if native}
    if len(list(distinct_films(native))) >= 3:
        allowed = native
    films = service.evening_results(allowed, broad=not (intent.included or intent.themes)) if allowed else []
    response = {"films": films, "interpreted": intent.summary()}
    if films:
        return {"status": "results", **response}
    return {"status": "no_matches", **response, "suggestion": suggest_relaxation(candidates, intent)}


def choose(service, query, russian_ids):
    result = search(service, query, russian_ids)
    return result["films"], result.get("clarification", {}).get("question") or result["interpreted"]
