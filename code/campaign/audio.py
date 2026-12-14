"""Offline audio evidence. All timestamps refer to the original media timeline."""
from __future__ import annotations

import json
import hashlib
import math
import os
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

from .media import _ffmpeg, sha256

SAMPLE_RATE = 16000
SILENCE_DBFS = -55
METHOD = "ffmpeg-mono16k/peak-rms-250ms/v1"
ASR_METHOD = "faster-whisper/multilingual-silero/v1"
_asr_lock = threading.Lock()
_cache_lock = threading.Lock()


@lru_cache(maxsize=4)
def _event_model_digest(model):
    return sha256(Path(model))


def audio_events(samples, start_ms, model):
    import numpy as np
    from mediapipe.tasks.python import audio as tasks
    from mediapipe.tasks.python.components.containers import AudioData

    with tasks.AudioClassifier.create_from_model_path(str(model)) as classifier:
        results = classifier.classify(AudioData.create_from_array(np.array(samples, dtype=np.float32), SAMPLE_RATE))
    timeline = []
    for result in results:
        offset = result.timestamp_ms or 0
        end = min(start_ms + offset + 975, start_ms + round(len(samples) * 1000 / SAMPLE_RATE))
        if end <= start_ms + offset:
            continue
        labels = sorted((c for group in result.classifications for c in group.categories), key=lambda c: c.score, reverse=True)
        timeline.append({'start_ms': start_ms + offset, 'end_ms': end,
                         'candidates': [{'label': c.category_name, 'score': round(c.score, 4)} for c in labels[:5]]})
    return {'status': 'classified', 'method': 'Google YAMNet/AudioSet, 975 ms model windows',
            'model_sha256': _event_model_digest(str(model)), 'timeline': timeline,
            'uncertainty': 'These are overlapping sound-event labels and model scores, not validated source attribution or proof that speech is absent.'}


def _with_events(result, path, cache_dir):
    default_model = Path(__file__).resolve().parents[1] / 'runs' / 'capability-models' / 'yamnet.tflite'
    model = Path(os.environ.get('CAMPAIGN_AUDIO_EVENT_MODEL', default_model))
    provenance = result['provenance']
    start, end = provenance['window_ms']
    for stream in result['streams']:
        if stream.get('signal_status') != 'audible_signal':
            continue
        if not model.is_file():
            stream['audible_characteristics'] = {'status': 'event_model_unavailable'}
            continue
        index = stream['stream_index']
        key = hashlib.sha256(f'{provenance["sha256"]}:{index}:{start}:{end}:{_event_model_digest(str(model))}:yamnet-v1'.encode()).hexdigest()
        cached = cache_dir / f'events-{key}.json' if cache_dir else None
        try:
            if cached and cached.is_file():
                stream['audible_characteristics'] = json.loads(cached.read_text(encoding='utf-8'))
                continue
            samples = extract_audio(path, index, end, start)
            tags = audio_events(samples, start, model)
            if cached:
                _store_observation(cached, tags)
            stream['audible_characteristics'] = tags
        except Exception as exc:
            stream['audible_characteristics'] = {'status': 'event_classification_failed', 'error': type(exc).__name__}
    return result


def _store_observation(path, result):
    with _cache_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', delete=False, dir=path.parent) as fp:
            json.dump(result, fp, ensure_ascii=False)
        Path(fp.name).replace(path)


def audio_streams(path: Path) -> list[dict]:
    import av

    with av.open(str(path)) as container:
        return [{"stream_index": s.index, "codec": s.codec_context.name,
                 "channels": s.codec_context.channels, "sample_rate": s.codec_context.sample_rate,
                 "declared_language": s.metadata.get("language")}
                for s in container.streams.audio]


def extract_audio(path: Path, stream_index: int, end_ms: int, start_ms: int = 0):
    """Decode actual samples, filling presentation timestamp gaps, then slice the requested bounds."""
    import numpy as np

    cmd = [_ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-i", str(path), "-map", f"0:{stream_index}",
           "-af", "aresample=async=1:first_pts=0", "-t", f"{end_ms / 1000:.3f}", "-ac", "1", "-ar",
           str(SAMPLE_RATE), "-f", "f32le", "pipe:1"]
    result = subprocess.run(cmd, check=True, capture_output=True, timeout=90)
    samples = np.frombuffer(result.stdout, dtype="<f4")[start_ms * SAMPLE_RATE // 1000:]
    if not samples.size:
        raise ValueError("decoder returned no audio samples within the requested bounds")
    return samples


def waveform(samples, start_ms: int) -> dict:
    import numpy as np

    def dbfs(amplitude):
        return round(20 * math.log10(max(float(amplitude), 1e-6)), 1)

    quiet = []
    measured_end_ms = start_ms + round(len(samples) * 1000 / SAMPLE_RATE)
    step = SAMPLE_RATE // 4
    for offset in range(0, len(samples), step):
        chunk = samples[offset:offset + step]
        if dbfs(np.max(np.abs(chunk))) > SILENCE_DBFS:
            continue
        start, end = start_ms + offset * 1000 // SAMPLE_RATE, min(start_ms + offset * 1000 // SAMPLE_RATE + 250, measured_end_ms)
        if quiet and quiet[-1]["end_ms"] == start:
            quiet[-1]["end_ms"] = end
        else:
            quiet.append({"start_ms": start, "end_ms": end})
    peak = dbfs(np.max(np.abs(samples)))
    return {"signal_status": "silent" if peak <= SILENCE_DBFS else "audible_signal", "peak_dbfs": peak,
            "rms_dbfs": dbfs(np.sqrt(np.mean(np.square(samples)))), "silence_peak_threshold_dbfs": SILENCE_DBFS,
            "measured_end_ms": measured_end_ms, "quiet_intervals": quiet,
            "audible_coverage_note": "Peak envelope measures signal only. Music, sound effects, and dialogue need separate evidence."}


@lru_cache(maxsize=2)
def _model(name: str):
    from faster_whisper import WhisperModel

    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)


def transcribe_audio(samples, start_ms: int, model_name: str) -> dict:
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    vad = VadOptions(min_speech_duration_ms=200, min_silence_duration_ms=350)
    speech = get_speech_timestamps(samples, vad)
    if not speech:
        return {"speech_status": "no_speech_detected", "speech_intervals": [], "transcript": [], "languages": []}
    intervals = [{"start_ms": start_ms + round(s["start"] * 1000 / SAMPLE_RATE),
                  "end_ms": start_ms + round(s["end"] * 1000 / SAMPLE_RATE)} for s in speech]
    segments = []
    invocations = decoded_tokens = 0
    with _asr_lock:
        model = _model(model_name)
        for span, bounds in zip(speech, intervals):
            clip = samples[span["start"]:span["end"]]
            reply, info = model.transcribe(clip, beam_size=3, condition_on_previous_text=False, language=None,
                                           temperature=0, vad_filter=False)
            invocations += 1
            for segment in reply:
                decoded_tokens += len(segment.tokens)
                if not segment.text.strip() or segment.no_speech_prob > 0.6 or segment.avg_logprob < -1:
                    continue
                t0 = min(bounds["end_ms"], bounds["start_ms"] + round(segment.start * 1000))
                t1 = min(bounds["end_ms"], bounds["start_ms"] + round(segment.end * 1000))
                if t0 < t1:
                    segments.append({"start_ms": t0, "end_ms": t1, "text": segment.text.strip(),
                                     "language": info.language if info.language_probability >= 0.65 else None,
                                     "language_probability": round(info.language_probability, 3),
                                     "avg_log_probability": round(segment.avg_logprob, 3),
                                     "no_speech_probability": round(segment.no_speech_prob, 3)})
    languages = sorted({s["language"] for s in segments if s["language"]})
    status = "unintelligible_or_unverified" if not segments else "speech_detected"
    return {"speech_status": status, "speech_intervals": intervals, "transcript": segments, "languages": languages,
            "asr_invocations": invocations, "asr_decoder_tokens": decoded_tokens,
            "spoken_language_status": "mixed" if len(languages) > 1 else
            "identified" if languages and all(s["language"] for s in segments) else "ambiguous",
            "uncertainty": "ASR hypotheses. Quiet or masked speech and switches within a speech interval can be missed."}


def inspect_audio(path: Path, rel: str, duration_ms: int, start_ms: int = 0, end_ms: int | None = None,
                  transcribe: bool = True, cache_dir: Path | None = None) -> dict:
    end_ms = duration_ms if end_ms is None else end_ms
    if not 0 <= start_ms < end_ms <= duration_ms:
        raise ValueError(f"audio bounds must satisfy 0 <= start < end <= {duration_ms} ms")
    digest = sha256(path)
    model = os.environ.get("CAMPAIGN_WHISPER_MODEL", "small") if transcribe else None
    provenance = {"path": rel, "sha256": digest, "window_ms": [start_ms, end_ms], "method": METHOD,
                  "asr_method": ASR_METHOD if transcribe else None, "asr_model": Path(model).name if model else None}
    model_revision = os.environ.get("CAMPAIGN_WHISPER_REVISION", "small-cached/v1") if model else "none"
    provenance["asr_model_revision"] = model_revision if model else None
    key = hashlib.sha256(f"{digest}:{start_ms}:{end_ms}:{METHOD}:{ASR_METHOD}:{model}:{model_revision}".encode()).hexdigest()
    cached = cache_dir / f"{key}.json" if cache_dir else None
    if cached and cached.is_file():
        try:
            record = json.loads(cached.read_text(encoding="utf-8"))
            if record.get("status") in {"audio_present", "no_audio_stream"} and isinstance(record.get("streams"), list):
                return _with_events({**record, "provenance": provenance, "cache_hit": True}, path, cache_dir)
        except (ValueError, OSError):
            pass
    result = {"provenance": provenance, "cache_hit": False, "streams": []}
    try:
        streams = audio_streams(path)
    except Exception as exc:
        return {**result, "status": "probe_failed", "error": type(exc).__name__}
    result["status"] = "audio_present" if streams else "no_audio_stream"
    for stream in streams:
        row = {**stream, "speech_status": "not_requested"}
        result["streams"].append(row)
        try:
            samples = extract_audio(path, stream["stream_index"], end_ms, start_ms)
            row.update(waveform(samples, start_ms))
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            row.update(signal_status="extraction_failed", speech_status="not_evaluated", error=type(exc).__name__)
            continue
        if row["signal_status"] == "silent":
            row["speech_status"] = "silent"
        elif transcribe:
            try:
                row.update(transcribe_audio(samples, start_ms, model))
            except Exception as exc:
                row.update(speech_status="transcription_failed", error=type(exc).__name__)
    if cached and all("error" not in stream for stream in result["streams"]):
        _store_observation(cached, result)
    return _with_events(result, path, cache_dir)
