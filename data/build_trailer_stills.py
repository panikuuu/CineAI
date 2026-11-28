"""Verify large, automatically sampled trailer frames without downloading video."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from data.build_movie_media import DATA, Probes, join_candidates, write_manifest


def frame_quality(image):
    width, height = image.size
    if width < 960 or height < 480 or not 1.3 <= width / height <= 2.6:
        return False
    rgb = np.asarray(image.convert("RGB").resize((128, 72)), dtype=np.float32)[11:-11, 4:-4]
    grey = rgb @ np.array([.299, .587, .114], dtype=np.float32)
    # Discard black cuts, monochrome classification cards and very flat art.
    quarter_low, quarter_high = np.percentile(grey, (15, 85))
    green = ((rgb[:, :, 1] - np.maximum(rgb[:, :, 0], rgb[:, :, 2])) > 47).mean()
    gradient = np.abs(np.diff(grey, axis=1)).mean() + np.abs(np.diff(grey, axis=0)).mean()
    return (quarter_high > 47 and quarter_high - quarter_low >= 26
            and green < .78 and gradient >= 7.5)


def inspect_still(probes, video):
    for slot in (2, 1, 3):
        response = probes.fetch("GET", f"https://i.ytimg.com/vi/{video}/maxres{slot}.jpg")
        if response is None:
            return None
        with response:
            # The three slots use the same high-resolution family.
            if not response.ok:
                return None
            try:
                with Image.open(io.BytesIO(response.content)) as image:
                    if image.width < 960 or image.height < 480:
                        return None
                    if frame_quality(image):
                        return {"slot": slot, "width": image.width, "height": image.height}
            except (UnidentifiedImageError, OSError):
                continue
    return None


def build(args):
    media = json.loads(args.output.read_text(encoding="utf-8"))
    galleries = json.loads((DATA / "film-gallery.json").read_text(encoding="utf-8"))
    media_ids = {record["trailer"] for record in media.values()}
    probes = Probes(args.rate)

    def verified_count():
        return sum(key in galleries or "still" in row for key, row in media.items())

    def existing(item):
        key, row = item
        return key, row, inspect_still(probes, row["trailer"])

    def candidate(item):
        if not item[3]:
            return str(item[0]), {}, None
        frame = inspect_still(probes, item[3][0][1])
        if not frame:
            return str(item[0]), {}, None
        key, row = probes.verify(item)
        return str(key), row, frame if row and row["trailer"] == item[3][0][1] else None

    owned = [(key, row) for key, row in media.items() if key not in galleries and "still" not in row]
    more = [item for item in join_candidates(args.trailers, args.links)
            if str(item[0]) not in media and item[3][0][1] not in media_ids]
    with ThreadPoolExecutor(max_workers=12) as pool:
        for jobs, handler in ((owned, existing), (more, candidate)):
            for start in range(0, len(jobs), 48):
                for key, row, still in pool.map(handler, jobs[start:start + 48]):
                    if still and (key in media or row["trailer"] not in media_ids):
                        media[key] = {**row, "still": still}
                        media_ids.add(row["trailer"])
                write_manifest(args.output, media)
                print(f"{verified_count()} films with trailers and checked frames; {len(media)} trailer entries", flush=True)
                if verified_count() >= args.target or probes.rate_limited.is_set():
                    return verified_count()
    return verified_count()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trailers", type=Path)
    parser.add_argument("links", type=Path)
    parser.add_argument("--output", type=Path, default=DATA / "movie-media.json")
    parser.add_argument("--target", type=int, default=1000)
    parser.add_argument("--rate", type=float, default=5.0)
    args = parser.parse_args()
    if args.rate <= 0 or args.target <= 0:
        parser.error("rate and target must be positive")
    raise SystemExit(0 if build(args) >= args.target else 1)
