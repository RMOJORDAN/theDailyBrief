# Voice engines (no single vendor)

Sesame is optional. The show should speak through whatever is ready.

| Engine | Quality / fit | Gate | Notes |
|--------|----------------|------|--------|
| **Kokoro** | Good, stable two presets | None | Already shipping. Fallback forever. |
| **Dia2** (Nari) | High — true `[S1]`/`[S2]` dialogue | None (Apache) | Best Sesame-shaped replacement. ~2 min chunks → stitch. |
| **Qwen3-TTS** (Alibaba) | High — clone from ~3s ref | None (Apache) | Strong English+Chinese; clone Alex/Morgan refs. |
| **Fun-CosyVoice3** | High — clone, multilingual | None (Apache tag) | Chinese-lab, great cloning; card has academic disclaimer. |
| **IndexTTS-2** | High emotional / multi-char | Bilibili license (OK at our scale) | Strong “show” feel; not OSI Apache. |
| **Fish / Drama** | Flagship multi-speaker | Community / paid tiers | Quality ceiling high; license stricter for hosting. |
| **Sesame CSM** | High conversational | Meta Llama pending | Keep as optional path when approved. |

Priority when rendering: `dia2` → `qwen3` → `cosyvoice` → `kokoro` (always works).
Sesame can insert above Kokoro once Llama is ACCEPTED.
