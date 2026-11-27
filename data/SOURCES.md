# Данные CineAI

В комплект входят метаданные 5 000 фильмов и оценки зрителей, связанные по TMDB ID. Каталог установлен локально. Запросы к TMDB нужны только для обновления.

* Год, оригинальное название, жанры, актёры, режиссёры, ключевые слова, длительность, зрительский рейтинг TMDB, число голосов и пути к изображениям получены из [TMDB–IMDb Movies Dataset](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset).
* Русские названия, описания и локализованные изображения получены из [opex792/kinopoisk](https://huggingface.co/datasets/opex792/kinopoisk). Строки соединяются по IMDb ID. Если в русском наборе также указан TMDB ID, проверяется и его совпадение. При отсутствии перевода используется доступный текст исходного каталога.
* Для фильмов без доступных локализованных изображений используются оригинальные постеры и кадры [Cinemeta](https://v3-cinemeta.strem.io/) с CDN MetaHub. В комплекте есть уменьшенные копии 177 постеров для первого экрана, жанровых подборок и онбординга.
* Источник персональных оценок — [MovieLens latest-small, GroupLens, University of Minnesota](https://grouplens.org/datasets/movielens/latest/). Исходная шкала 0,5–5 и метки времени сохранены. В трансформированном наборе используются те же условия лицензии, что в файле MovieLens-README.txt. Для коммерческого использования требуется разрешение GroupLens.
* F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM Transactions on Interactive Intelligent Systems 5, 4, 19, 1–19. [DOI](https://doi.org/10.1145/2827872)

## Пересборка

Скачайте CSV из TMDB–IMDb, файл consolidated/kinopoisk.jsonl.gz и архив ml-latest-small.zip. Скрипт отбирает первые 5 000 фильмов с данными во всех основных полях и реальными оценками MovieLens, затем добавляет переводы.

```powershell
python data/prepare.py "TMDB  IMDB Movies Dataset.csv" kinopoisk.jsonl.gz ml-latest-small.zip
```

Файл catalog.json.gz содержит записи фильмов с полями модели Movie. В ratings.csv.gz находятся колонки userId, tmdbId, rating и timestamp. Названия папок и идентификаторы постеров соответствуют TMDB. Права на изображения принадлежат их правообладателям.
