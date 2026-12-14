"""Local text-language evidence and comparison with the independently recorded audience locale."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _detector():
    from lingua import LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()


def lang_code(value: str | None) -> str | None:
    return value.strip().lower().replace("_", "-").split("-", 1)[0] if value else None


@lru_cache(maxsize=1024)
def text_language(text: str) -> dict:
    text = re.sub(r"https?://\S+|www\.\S+|@\w+", " ", text)
    letters = sum(c.isalpha() for c in text)
    method = "lingua-2.2/text-segments/v2"
    if letters == 0:
        return {"status": "no_linguistic_text", "languages": [], "method": method}
    if letters < 5:
        return {"status": "ambiguous", "languages": [], "method": method}
    try:
        detector = _detector()
    except ImportError:
        return {"status": "detector_unavailable", "languages": [], "method": method}

    def classify(chunk):
        top, runner_up = detector.compute_language_confidence_values(chunk)[:2]
        code = top.language.iso_code_639_1.name.lower()
        return {"language": code, "score": round(top.value, 3), "margin": round(top.value - runner_up.value, 3)}

    aggregate = classify(text)
    candidates, codes = [], set()
    if aggregate["score"] >= 0.35 and aggregate["margin"] >= 0.18:
        codes.add(aggregate["language"])
    for chunk in re.split(r"[\n.!?。！？]+", text):
        if sum(c.isalpha() for c in chunk) < 12:
            continue
        judgment = classify(chunk)
        code = judgment["language"]
        enough_text = len(re.findall(r"[^\W\d_]+", chunk)) >= 5 or sum(ord(c) > 127 and c.isalpha() for c in chunk) >= 10
        agrees = code in codes and judgment["score"] >= 0.35 and judgment["margin"] >= 0.18
        distinct = enough_text and judgment["score"] >= 0.92 and judgment["margin"] >= 0.72
        if agrees or distinct:
            candidates.append({"text": chunk.strip(), **judgment})
            codes.add(code)
    for hit in detector.detect_multiple_languages_of(text):
        if hit.word_count < 5:
            continue
        chunk = text[hit.start_index:hit.end_index].strip()
        judgment = classify(chunk)
        if judgment["language"] in codes and judgment["score"] >= 0.50 and judgment["margin"] >= 0.25:
            record = {"text": chunk, **judgment}
            if record not in candidates:
                candidates.append(record)
    return {"status": "mixed" if len(codes) > 1 else "identified" if codes else "ambiguous", "languages": sorted(codes),
            "aggregate_candidate": aggregate, "passages": candidates, "method": method,
            "uncertainty": "Short copy, names and mixed-language fragments can be misclassified. Scores are heuristic."}


def audience_compatibility(setting: str | None, languages: list[str], status: str) -> str:
    code = lang_code(setting)
    if not code or code in {"und", "mul", "zxx"}:
        return "audience_language_unknown"
    if status in {"no_linguistic_text", "no_speech_detected", "silent"}:
        return "no_language_evidence"
    if status not in {"identified", "mixed"} or not languages:
        return "undetermined"
    identified = {lang_code(lang) for lang in languages}
    if code not in identified:
        return "language_mismatch"
    return "partly_compatible" if len(identified) > 1 else "same_language"


@lru_cache(maxsize=1)
def _ocr_detector():
    from lingua import LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_all_languages().build()


def ocr_language(observed: str) -> dict:
    """Classify supported lines without letting isolated OCR glyphs establish a language."""
    method = "lingua-2.2/ocr-lines"
    lines = [line.strip() for line in observed.splitlines() if sum(c.isalpha() for c in line) >= 5]
    if not lines:
        status = "ambiguous" if any(c.isalpha() for c in observed) else "no_linguistic_text"
        return {"status": status, "languages": [], "method": method}
    try:
        detector = _ocr_detector()
    except ImportError:
        return {"status": "detector_unavailable", "languages": [], "method": method}

    def scripts(text):
        return Counter(unicodedata.name(c, "UNKNOWN").split()[0] for c in text if c.isalpha())

    counts = scripts(" ".join(lines))
    passages = []

    def identify(fragment):
        if sum(c.isalpha() for c in fragment) < 12:
            return None
        top, runner_up = detector.compute_language_confidence_values(fragment)[:2]
        margin = top.value - runner_up.value
        if top.value >= 0.34 and margin >= 0.22:
            return {"text": fragment, "language": top.language.iso_code_639_1.name.lower(),
                    "score": round(top.value, 3), "margin": round(margin, 3)}
        return None

    for script, count in counts.items():
        if count < 5:
            continue
        blocks = []
        for line in lines:
            words = [word for word in line.split() if (writing := scripts(word)) and writing.most_common(1)[0][0] == script]
            if words:
                blocks.append(" ".join(words))
        identified = [result for block in dict.fromkeys(blocks) if (result := identify(block))]
        if len(blocks) > 1 and len({result["language"] for result in identified}) < 2:
            combined = identify(" ".join(blocks))
            if combined and (not identified or combined["language"] == identified[0]["language"]):
                identified.append(combined)
        passages.extend(identified)
    codes = sorted({p["language"] for p in passages})
    return {"status": "mixed" if len(codes) > 1 else "identified" if codes else "ambiguous",
            "languages": codes, "passages": passages, "method": method}


def ocr(jpeg: bytes) -> dict:
    executable = os.environ.get("CAMPAIGN_TESSERACT") or shutil.which("tesseract")
    windows_default = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR" / "tesseract.exe"
    if not executable and os.name == "nt" and windows_default.is_file():
        executable = str(windows_default)
    if not executable:
        return {"status": "ocr_unavailable"}
    trained_languages = os.environ.get("CAMPAIGN_OCR_LANGUAGES", "eng")
    try:
        result = subprocess.run([executable, "stdin", "stdout", "-l", trained_languages, "--psm", "11"],
                                input=jpeg, capture_output=True, check=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "ocr_failed", "error": type(exc).__name__}
    observed = result.stdout.decode("utf-8", errors="replace").strip()
    return {"status": "text_detected" if observed else "no_text_detected", "text": observed,
            "language": ocr_language(observed), "method": "tesseract/psm11", "trained_languages": trained_languages,
            "uncertainty": "OCR can miss stylized, small, or unsupported-script text. Inspect frames when wording matters."}
