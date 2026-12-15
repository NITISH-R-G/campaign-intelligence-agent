# Public release verification

| Gate | Evidence |
|---|---|
| Original source | 140 existing executable or config paths independently hashed before and after staging, with zero changes. |
| Selected freeze | 91 manifest entries verified. All 57 published freeze files match the original submission package byte for byte. |
| Dependency environment | The installed pinned environment manifest matches the archived release lockfile bytes. |
| Isolated public tree | 102 portable regressions passed with one private-checkout test excluded. Offline generation and deterministic evaluation processed all 37 official samples in a disposable directory. |
| Privacy and rights | Clean Git history, zero raw dataset or media file hashes, and targeted text scans for credentials, signed URLs, session IDs and private machine paths. One source literal match to the dataset was a functional media filename reference, with no accompanying bytes. |
| Visuals | 23 static SVGs parse and have no clipped text, with a 1280×640 social image under 1 MB. Desktop and mobile README previews loaded their eight images with no viewport overflow in light and dark mode. |
| Claim verification | Final results verify **World Rank #7**, Gold and **84.9/100** with the four published scores. The achievement record preserves the certificate and leaderboard counts separately. [Achievement](achievement.md) |

[Public source hashes](source-sha256.txt) · [Licensing details](submission-provenance.md) · [Original benchmark and audit populations](../evaluation/benchmark-results.md)
