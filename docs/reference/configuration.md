# Model and runtime configuration

| Scope | Recorded setting |
|---|---|
| Solver, critic, default vision and judge | `gpt-6.1-terra` |
| Escalation | `gpt-6.2-sol`, one call in the selected run |
| Generation / evaluation workers | 8 / 10 |
| Scored policy | `stage2_scored`, $45 envelope and $100 global ceiling |
| Local OCR | Tesseract 5, English trained data for the scored run |
| Audio | faster-whisper small and MediaPipe YAMNet |
| Credential | `OPENAI_API_KEY` or ignored `code/.env` |
| Policy and pricing | [Configuration](../../code/config/) |
| Dependencies | [Runtime requirements](../../code/requirements.txt) and [scored environment](../../code/requirements-scored.txt) |

Historical spend was $24.65185685, below the participant’s $30 authorization. The $45 software envelope alone would not have enforced that authorization. [Model comparison](../evaluation/model-comparison.md) · [Reproduction](../guides/reproducibility.md)
