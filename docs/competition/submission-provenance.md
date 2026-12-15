# Public release provenance and rights

Selected implementation **freeze-20261213T093307Z**, selected run **scored-final-20261213**. The [public source SHA-256 inventory](source-sha256.txt) covers the exact frozen implementation snapshot used by the submission archive and the archived pinned environment manifest. The private audit checked the full selected freeze and the working source before and after release staging.

| Material | Public treatment | Basis |
|---|---|---|
| 57 submitted frozen source, config, prompt and test files | Byte-identical copies under `code/` | The only two upstream starter Python paths were empty at the tracked challenge commit. Other executable files are separate participant work. |
| Pinned scored environment | Copy of archived requirements manifest | Dependencies are installed separately. |
| New documentation, diagrams, templates | Included under Apache-2.0 | Contributor-created public release layer. |
| Official requests, sample outputs, eight databases, briefs, media, copied problem and starter docs | Excluded | No upstream redistribution license was located. Obtain material from official upstream under applicable terms. |
| Official achievement evidence | Included as supplied | The certificate GIF and leaderboard screenshot retain original attribution. [Evidence assets](../assets/README.md#official-achievement-evidence) |
| Generated answers, per-case judge payloads, archived evaluation files and runtime traces | Kept private | May reproduce organizer content, campaign text, evidence records and answer details. The release publishes measured aggregates and limited case references. |
| Cost ledger, native coding sessions, private screenshots, interviews and logs | Kept private | Account and development privacy. |
| Offline alternative implementation and historic artifacts | Kept private | Public code stays tied to the selected scored snapshot. |

[Official source at the inspected commit](https://github.com/interviewstreet/hackerrank-orchestrate-december26/tree/44cc3a7d4938176de59dc28420d9ce95839f380a) · [Community terms](https://www.hackerrank.com/about-us/terms-of-service) · [Apache-2.0 license](../../LICENSE) · [NOTICE](../../NOTICE)

The public repository starts from an isolated allowlist. No private Git history, installed packages, model weights or dataset bytes are carried into the release. Public diagrams are original and contain aggregate measurements or architecture. The dataset catalog in the data model describes interfaces without distributing the database rows.

Dependencies keep their own licenses. Consult [OpenAI SDK](https://github.com/openai/openai-python), [Pillow](https://github.com/python-pillow/Pillow), [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [PyAV](https://github.com/PyAV-Org/PyAV), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Lingua](https://github.com/pemistahl/lingua-py), [SciPy](https://github.com/scipy/scipy), [MediaPipe](https://github.com/google-ai-edge/mediapipe), [FFmpeg](https://ffmpeg.org/legal.html), and [Tesseract](https://github.com/tesseract-ocr/tesseract). Optional [Whisper](https://huggingface.co/Systran/faster-whisper-small) and [YAMNet](https://www.tensorflow.org/hub/tutorials/yamnet) artifacts are obtained separately. Check the license for the exact package or model build you use.
