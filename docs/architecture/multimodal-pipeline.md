# Multimodal evidence

![Multimodal evidence. The text below describes the same evidence.](../assets/multimodal.svg)

The ad catalog preserves caption, button label, media sequence, locale and placement as independent evidence. `inspect_creative` keeps ordering for galleries and returns factual asset observations and optional image payloads. `inspect_image_region` inspects an original-pixel rectangle with normalized coordinates. The permission path evaluates the proposed transform separately from the diagnostic crop. `inspect_video_segments` uses delivered intervals and chooses timestamps inside the applicable source range. A terminal interval can reach the container end even when the final image timestamp is earlier.

`audio.py` extracts bounded PCM, reports audibility, obtains language/transcription evidence with faster-whisper and can classify events with MediaPipe. `language.py` combines text and script-aware OCR analysis. Audience locale comes from scope. Short labels, names, uncertain audio and unsupported languages may stay unresolved.

Scored OCR used English data. Multilingual packs and mixed-script inputs were tested separately in development. The two Red Bull files share decoded audio, with evidence of English singing over music. Separate dialogue remained uncertain. [Evidence population](../evaluation/benchmark-results.md)
