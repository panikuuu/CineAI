"""Import a local MovieLens 32M archive as catalog-aligned sparse ratings."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import tempfile
from pathlib import Path
from time import perf_counter
from typing import Collection
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

from cineai.latent_taste import LatentTaste
from cineai.paths import DATA


FORMAT_VERSION = 1
CHUNK_SIZE = 500_000
RATING_DTYPES = {"userId": "int32", "movieId": "int32", "rating": "float32", "timestamp": "int64"}


def _catalog_ids() -> set[int]:
    from cineai.seed import BUNDLED_CATALOGS

    ids = set()
    for name in BUNDLED_CATALOGS:
        with gzip.open(DATA / name, "rt", encoding="utf-8") as source:
            ids.update(movie["id"] for movie in json.load(source))
    return ids


def _latest_votes(frame: pd.DataFrame) -> pd.DataFrame:
    # Stable sorting preserves source order for duplicate timestamps.
    return (frame.sort_values(["userId", "column", "timestamp"])
            .drop_duplicates(["userId", "column"], keep="last"))


def build_pack(archive: Path, output: Path, movie_ids: Collection[int]) -> dict:
    """Keep every viewer with matching votes and write one atomic NPZ file."""
    started = perf_counter()
    tmdb_ids = np.array(sorted(set(movie_ids)), dtype=np.int64)
    if not tmdb_ids.size or tmdb_ids[0] <= 0:
        raise ValueError("Каталог должен содержать положительные идентификаторы TMDB.")
    positions = pd.Series(np.arange(len(tmdb_ids), dtype=np.int32), index=tmdb_ids)
    index_dtype = np.uint16 if len(tmdb_ids) <= np.iinfo(np.uint16).max + 1 else np.int32
    index_blocks, value_blocks, count_blocks = [], [], []

    def store_votes(frame):
        if frame.empty:
            return
        votes = _latest_votes(frame)
        scores = votes.rating.to_numpy() * 2
        if not (np.all((scores >= 1) & (scores <= 10)) and np.all(scores == np.floor(scores))):
            raise ValueError("В архиве есть оценки вне шкалы MovieLens.")
        value_blocks.append(scores.astype(np.uint8))
        index_blocks.append(votes.column.to_numpy(dtype=index_dtype))
        users = votes.userId.to_numpy()
        boundaries = np.flatnonzero(users[1:] != users[:-1]) + 1
        count_blocks.append(np.diff(np.r_[0, boundaries, len(users)]))

    previous_user = 0
    source_users = source_ratings = matched_ratings = 0
    pending = None
    with ZipFile(archive) as source:
        with source.open("ml-32m/links.csv") as entries:
            links = pd.read_csv(entries, usecols=["movieId", "tmdbId"],
                                dtype={"movieId": "int32", "tmdbId": "Int64"})
        columns = links.tmdbId.map(positions)
        columns.index = links.movieId
        columns = columns.dropna().astype(np.int32)

        with source.open("ml-32m/ratings.csv") as entries:
            for block in pd.read_csv(entries, dtype=RATING_DTYPES, chunksize=CHUNK_SIZE):
                users = block.userId.to_numpy()
                if not users.size:
                    continue
                # MovieLens orders the CSV by user. Keep the final user's votes
                # pending so duplicates across chunk boundaries are resolved.
                if users[0] <= 0 or users[0] < previous_user or np.any(users[1:] < users[:-1]):
                    raise ValueError("Оценки MovieLens должны быть отсортированы по зрителю.")
                source_users += int(users[0] != previous_user) + np.count_nonzero(users[1:] != users[:-1])
                previous_user = users[-1]
                source_ratings += len(block)

                mapped = block.movieId.map(columns)
                matched = mapped.notna()
                selected = block.loc[matched, ["userId", "rating", "timestamp"]].copy()
                selected["column"] = mapped[matched].astype(np.int32)
                matched_ratings += len(selected)
                if pending is not None:
                    selected = pd.concat([pending, selected], ignore_index=True)
                complete = selected.userId < previous_user
                store_votes(selected.loc[complete])
                pending = selected.loc[~complete]
    if pending is not None:
        store_votes(pending)
    if not value_blocks:
        raise ValueError("В архиве MovieLens нет оценок фильмов из каталога.")

    values = np.concatenate(value_blocks)
    indices = np.concatenate(index_blocks)
    counts = np.concatenate(count_blocks)
    pointer_dtype = np.int32 if values.size <= np.iinfo(np.int32).max else np.int64
    indptr = np.empty(len(counts) + 1, dtype=pointer_dtype)
    indptr[0] = 0
    np.cumsum(counts, out=indptr[1:])
    rated = np.zeros(len(tmdb_ids), dtype=bool)
    rated[indices] = True
    approvals = csr_matrix(((values >= 8).astype(np.float32), indices.astype(np.int32), indptr.copy()),
                           shape=(len(counts), len(tmdb_ids)))
    approvals.eliminate_zeros()
    totals = np.asarray(approvals.sum(axis=0)).ravel()
    factors = LatentTaste(approvals, totals).vectors

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".npz", delete=False) as target:
            temporary = Path(target.name)
            np.savez_compressed(target, version=np.int32(FORMAT_VERSION), tmdb_ids=tmdb_ids,
                                indptr=indptr, indices=indices, values=values, factors=factors)
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {
        "source_users": int(source_users),
        "source_ratings": source_ratings,
        "profiles": int(counts.size),
        "ratings": int(values.size),
        "duplicate_ratings": int(matched_ratings - values.size),
        "rated_movies": int(np.count_nonzero(rated)),
        "catalog_movies": int(len(tmdb_ids)),
        "pack_bytes": output.stat().st_size,
        "seconds": round(perf_counter() - started, 3),
    }


def load_matrix(path: Path, positions: dict[int, int]) -> csr_matrix:
    """Load float32 ratings with columns ordered by the active catalog."""
    return load_index_data(path, positions)[0]


def load_index_data(path: Path, positions: dict[int, int]) -> tuple[csr_matrix, np.ndarray | None]:
    """Load stored ratings and the optional precomputed SVD for an unchanged catalog."""
    try:
        with np.load(path, allow_pickle=False) as pack:
            version = pack["version"]
            if version.shape != () or version.dtype != np.int32 or version.item() != FORMAT_VERSION:
                raise ValueError("Неподдерживаемая версия матрицы MovieLens.")
            tmdb_ids = pack["tmdb_ids"]
            indptr = pack["indptr"]
            indices = pack["indices"]
            values = pack["values"]
            factors = pack["factors"] if "factors" in pack.files else None
    except (BadZipFile, EOFError, KeyError, TypeError) as error:
        raise ValueError("Повреждённая матрица MovieLens.") from error

    if (tmdb_ids.ndim != 1 or tmdb_ids.dtype != np.int64 or not tmdb_ids.size
            or tmdb_ids[0] <= 0 or np.any(tmdb_ids[1:] <= tmdb_ids[:-1])
            or indptr.ndim != 1 or indptr.dtype not in (np.int32, np.int64) or indptr.size < 2
            or indptr[0] != 0 or indptr[-1] != values.size or np.any(indptr[1:] <= indptr[:-1])
            or indices.ndim != 1 or indices.dtype not in (np.uint16, np.int32)
            or indices.size != values.size or np.any(indices >= tmdb_ids.size) or np.any(indices < 0)
            or values.ndim != 1 or values.dtype != np.uint8 or np.any((values < 1) | (values > 10))):
        raise ValueError("Повреждённая матрица MovieLens.")

    matrix = csr_matrix((values.astype(np.float32), indices, indptr),
                        shape=(len(indptr) - 1, len(tmdb_ids)))
    if not matrix.has_canonical_format:
        raise ValueError("Матрица MovieLens содержит повторяющиеся или неотсортированные колонки.")
    if factors is not None and (factors.ndim != 2 or factors.shape[0] != len(tmdb_ids)
                                or not 0 <= factors.shape[1] <= 16
                                or factors.dtype != np.float32 or not np.isfinite(factors).all()):
        raise ValueError("Повреждённые векторы фильмов MovieLens.")

    if set(positions.values()) != set(range(len(positions))):
        raise ValueError("Позиции каталога должны быть последовательными и уникальными.")
    remap = np.array([positions.get(int(movie_id), -1) for movie_id in tmdb_ids], dtype=np.int32)
    if len(positions) == len(tmdb_ids) and np.array_equal(remap, np.arange(len(tmdb_ids))):
        return matrix, factors

    shared = np.flatnonzero(remap >= 0)
    # Select the shared columns in their new relative order. Inserting the
    # gaps for new catalog films then preserves the relative column order.
    ordered = shared[np.argsort(remap[shared])]
    matrix = matrix[:, ordered]
    matrix.sort_indices()
    return csr_matrix((matrix.data, remap[ordered][matrix.indices], matrix.indptr),
                      shape=(matrix.shape[0], len(positions))), None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Локальный архив ml-32m.zip")
    parser.add_argument("output", type=Path, help="Путь для матрицы рейтингов NPZ")
    args = parser.parse_args()
    print(json.dumps(build_pack(args.archive, args.output, _catalog_ids()), ensure_ascii=False))


if __name__ == "__main__":
    main()
