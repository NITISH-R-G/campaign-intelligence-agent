"""Local media: real image bytes, real video frames, and a cache of FACTUAL asset observations.

Frames are extracted from the actual mp4 with the ffmpeg binary bundled by imageio-ffmpeg. Images are
downscaled to <= 512 px on the long side before they are sent to a model.

Observation cache: one JSON per (file sha256, model, prompt version) holding only what is visible
(on-screen text, people, objects, shot changes with timestamps) plus provenance (path, sha256, model,
frames used, created_at, ledger call id). It never stores campaign decisions, so it can be reused
across cases without leaking one case's judgment into another.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import json
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

MAX_SIDE = 512
OBS_PROMPT_VERSION = "obs-v1"
OBS_INSTRUCTIONS = """Describe this advertising asset factually for a later analyst. Report ONLY what is visible: verbatim
on-screen text, people (count, apparent action), products, background, brand marks, and for videos what each frame shows at
its timestamp and when the product, offer or call to action first appears. No opinions, no marketing advice, no guesses
about audio. Return JSON."""
OBS_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["kind", "summary", "on_screen_text", "elements", "timeline"],
    "properties": {
        "kind": {"type": "string", "enum": ["image", "video"]},
        "summary": {"type": "string"},
        "on_screen_text": {"type": "array", "items": {"type": "string"}},
        "elements": {"type": "array", "items": {"type": "string"}},
        "timeline": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["at_ms", "shows"],
                                                 "properties": {"at_ms": {"type": "integer"}, "shows": {"type": "string"}}}},
    }}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@lru_cache(maxsize=512)
def video_duration_ms(path: str) -> int:
    import imageio_ffmpeg
    _, secs = imageio_ffmpeg.count_frames_and_secs(path)
    return int(round(secs * 1000))


@lru_cache(maxsize=512)
def container_duration_ms(path: str) -> int:
    import av

    with av.open(path) as container:
        if container.duration is not None:
            return round(container.duration / 1000)
    return video_duration_ms(path)


def _jpeg(img) -> bytes:
    from PIL import Image
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def image_jpeg(path: Path) -> bytes:
    from PIL import Image
    with Image.open(path) as im:
        return _jpeg(im)


def frame_seek_ms(at_ms: int, duration_ms: int) -> int:
    return max(0, min(int(at_ms), max(0, duration_ms - 50)))


def video_frame_jpeg(path: Path, at_ms: int) -> bytes:
    """One real frame at `at_ms` (clamped inside the video), as a downscaled JPEG."""
    from PIL import Image
    dur = video_duration_ms(str(path))
    t = frame_seek_ms(at_ms, dur) / 1000
    cmd = [_ffmpeg(), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout
    if not raw:
        raise RuntimeError(f"no frame at {at_ms} ms in {path.name}")
    with Image.open(io.BytesIO(raw)) as im:
        return _jpeg(im)


def frame_inside_window(path: Path, seek_ms: int, end_ms: int) -> tuple[int, bytes] | None:
    """Return a decoded frame with a presentation timestamp inside [seek_ms, end_ms)."""
    import av

    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        origin_ms = round((container.start_time or 0) / 1000)
        target_pts = int((seek_ms + origin_ms) / (1000 * stream.time_base))
        container.seek(target_pts, stream=stream, backward=True)
        for frame in container.decode(stream):
            if frame.pts is None:
                continue
            timestamp = round(frame.pts * stream.time_base * 1000) - origin_ms
            if timestamp >= end_ms:
                return None
            if timestamp >= seek_ms:
                return timestamp, _jpeg(frame.to_image())
    return None


def data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()


def default_frame_times(duration_ms: int, n: int = 8) -> list[int]:
    if duration_ms <= 0:
        return [0]
    step = duration_ms / n
    return [int(i * step) for i in range(n)]


class ObservationCache:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, digest: str, model: str) -> Path:
        return self.folder / f"{digest[:24]}_{model}_{OBS_PROMPT_VERSION}.json"

    def get(self, digest: str, model: str) -> dict | None:
        p = self._path(digest, model)
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def put(self, digest: str, model: str, record: dict) -> None:
        with self._lock:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", delete=False, dir=self.folder) as fp:
                json.dump(record, fp, ensure_ascii=False, indent=1)
            Path(fp.name).replace(self._path(digest, model))


OBS_CAPS = (1600, 2400)  # output tokens for the first observation and for the one retry of a cut or unparseable reply
_digest_locks: dict = {}
_digest_locks_guard = threading.Lock()


def _digest_lock(digest: str):
    with _digest_locks_guard:
        return _digest_locks.setdefault(digest, threading.Lock())


def observe_asset(client, cache: ObservationCache, dataset_root: Path, rel: str, model: str, journal=None) -> dict:
    """Return the cached observation for a media file, creating it with one model call if needed.
    One lock per file: concurrent cases wait for the first observation instead of paying for a duplicate (v2 audit: two
    workers observed the same video at once and the second record overwrote the first). A reply cut off by the token cap
    or not parseable is retried with a larger budget, then with smaller frame groups."""
    path = (Path(dataset_root) / rel).resolve()
    digest = sha256(path)
    hit = cache.get(digest, model)
    if hit:
        return hit
    with _digest_lock(digest):
        hit = cache.get(digest, model)
        if hit:
            return hit
        return _observe_new(client, cache, path, rel, model, digest, journal)


def _observe_new(client, cache, path, rel, model, digest, journal):
    if rel.endswith(".mp4"):
        dur = video_duration_ms(str(path))
        times = default_frame_times(dur, 8)
        header = f"Video {rel}, duration {dur} ms. Frames follow, each labelled with its seek time."
        frames = {t: data_url(video_frame_jpeg(path, t)) for t in times}
        kind = "video"
    else:
        dur, times = None, []
        header = f"Image {rel}."
        still = data_url(image_jpeg(path))
        kind = "image"
    attempts = []

    def observe(group, cap, suffix):
        parts = [{"type": "input_text", "text": header}]
        if kind == "video":
            for t in group:
                parts += [{"type": "input_text", "text": f"frame seek at {t} ms"},
                          {"type": "input_image", "image_url": frames[t]}]
        else:
            parts.append({"type": "input_image", "image_url": still})
        step = f"observe:{digest[:16]}{suffix}"
        fmt = {"format": {"type": "json_schema", "name": "asset_observation", "schema": OBS_SCHEMA, "strict": True}}
        attempt = {"step": step, "model": model, "max_output_tokens": cap, "frames_ms": group}
        attempts.append(attempt)
        try:
            resp = client.create(case_id=None, role="asset", step=step, model=model, max_output_tokens=cap,
                                 input=[{"role": "developer", "content": OBS_INSTRUCTIONS}, {"role": "user", "content": parts}],
                                 text=fmt)
            status = getattr(resp, "status", None)
            attempt.update(status=status, response_id=getattr(resp, "id", None))
            if status not in (None, "completed"):
                attempt["error"] = f"response {status}"
                return None
            obs = json.loads(resp.output_text)
            if not isinstance(obs, dict) or not all(k in obs for k in OBS_SCHEMA["required"]) or obs["kind"] != kind:
                attempt["error"] = "observation fields missing or wrong asset kind"
                return None
            return obs
        except (ValueError, TypeError) as exc:
            attempt["error"] = type(exc).__name__
            return None
        except Exception as exc:
            from .agent import is_account_error

            attempt["error"] = type(exc).__name__
            if is_account_error(exc):
                raise
            return None
        finally:
            if journal:
                from .agent import _strip_images

                journal({**attempt, "instructions": OBS_INSTRUCTIONS, "input_parts": _strip_images(parts), "text_format": fmt,
                         "response_text": getattr(locals().get("resp"), "output_text", None)})

    obs = observe(times, OBS_CAPS[0], "") or observe(times, OBS_CAPS[1], "+retry")
    inspected = times if obs else []
    if not obs and len(times) > 1:
        midpoint = len(times) // 2
        observations = []
        for index, group in enumerate((times[:midpoint], times[midpoint:]), start=1):
            if chunk := observe(group, OBS_CAPS[1], f"+part{index}"):
                inspected += group
                observations.append(chunk)
        if observations:
            obs = {"kind": kind, "summary": " ".join(c["summary"] for c in observations),
                   "on_screen_text": list(dict.fromkeys(t for c in observations for t in c["on_screen_text"])),
                   "elements": list(dict.fromkeys(t for c in observations for t in c["elements"])),
                   "timeline": [t for c in observations for t in c["timeline"]]}
    completeness = "unavailable" if not obs else "complete" if inspected == times else "partial"
    record = {"observation": obs, "provenance": {"path": rel, "sha256": digest, "kind": kind, "duration_ms": dur,
                                                 "frames_ms": inspected, "completeness": completeness, "attempts": attempts,
                                                 "model": model, "prompt_version": OBS_PROMPT_VERSION,
                                                 "response_id": attempts[-1].get("response_id"),
                                                 "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}}
    if completeness == "complete":
        cache.put(digest, model, record)
    return record
