# Learning agent: voice, Feynman tutoring and topic packs

Design notes from 2026-11-27, updated 2026-11-28. **Built so far: the voice loop (section 1), topic configuration (section 4) and the text Feynman tutor (section 2).** Not built: the AI infrastructure pack and a mock interview mode. It records what exists, what is needed and what is not known yet.

## The idea

Use the agent as a tutor: speak to it, have it teach this project and SRE using the Feynman method (you explain a concept in your own words, it finds the gaps, you simplify and explain again), let the sessions feed back into a better agent, and later swap the topic to AI infrastructure.

## 1. Voice

**Status (2026-11-28): built as `sre_agent/voice/` and `voice_cli.py`.** Push-to-talk recording, faster-whisper `small` (language detected per recording, with a hint that keeps English technical terms), the existing `/v1/ask` with a session, and macOS `say` with a Chinese or English voice per sentence. Speech recognition was checked on generated speech only; the microphone and playback were not run. Details and numbers are in [progress.md](progress.md).

**Languages the user needs (stated 2026-11-28):** mostly Chinese, sometimes Chinese mixed with English, and English only for mock interviews for a job at a foreign company. Whisper `small` handles all three with automatic detection; the weak spot seen so far is a dropped or recased English term inside Chinese speech.

What the layer was designed as:

The chat model does not change. Voice is a thin layer around the existing agent:

```
microphone -> speech to text -> text question -> existing agent (guards, retrieval, citations) -> text answer -> text to speech -> speaker
```

| Piece | On this machine today | Notes |
|---|---|---|
| Speech to text | **Nothing installed** (no whisper, no Python audio libraries) | Candidates: whisper.cpp, faster-whisper, mlx-whisper (Apple silicon). Needs your approval to install and to download a model. Chinese with English technical terms mixed in is a known hard case and must be tested on your own speech |
| Text to speech | macOS `say` (Chinese and English voices, robotic) and a local Kokoro container image from an earlier project (`ghcr.io/remsky/kokoro-fastapi-cpu`, 3.3 GB, stopped 5 weeks ago) | Kokoro is a neural voice and sounds better; its Chinese quality was not checked here |
| Audio plumbing | `ffmpeg` installed | Microphone capture needs a library and a macOS permission prompt |
| Chat model | `qwen2.5:7b-instruct` (4.7 GB) already runs; 18 GB RAM, Apple M3 Pro | A speech model plus the chat model plus the embedder should fit, not measured |

End-to-end speech-to-speech models are not recommended here: they would bypass the retrieval, citation and "say so when there is no evidence" rules that make the answers trustworthy.

**Latency is the main risk.** A question that needs retrieval takes 5 to 20 seconds on this machine. In speech that feels broken. Mitigations to try, in order: push-to-talk instead of open microphone, a short spoken acknowledgement while the answer is computed, sending the answer to speech sentence by sentence, and a smaller model for the dialogue part while retrieval runs behind it.

## 2. Feynman teaching: a loop, not a model

**Status (2026-11-28): built as `sre_agent/tutor/`, `POST /v1/teach`, `tutor_cli` and `voice_cli --mode teach`.** The open question below was measured: the local 7B model gets 7 of 12 verdicts right on a small explanation set, never passed a wrong explanation as good, but called only 2 of 4 wrong ones wrong, and at first praised a false claim until each praised point was checked against the sources. Details in [progress.md](progress.md).

```
choose a concept -> learner explains in own words -> tutor compares with retrieved sources
-> tutor lists missing or wrong points with citations -> asks a simpler question or asks for an analogy
-> learner explains again -> result recorded -> concept returns later (spaced repetition)
```

Why the current stack fits: retrieval with citations plus the rule that an answer must rest on a real tool result is exactly what stops a tutor from teaching confident nonsense. The evaluation harness can score the tutor.

What is not known yet:

- **Whether a 7B local model can judge an explanation reliably.** This needs a measured check, not trust: a small set of explanations that are correct, partly wrong and wrong, and the tutor must flag the wrong ones. If it cannot, the tutor role needs a stronger model (a hosted one would need an API key).
- **The knowledge must be in the corpus.** For this project, the repository's own docs would be added as another domain. For SRE the corpus is the Kubernetes debug and Pod docs and the Prometheus concept and practice pages (no PromQL or configuration reference), so large parts of SRE are not covered and the tutor must say so.

## 3. "The agent gets better as I learn"

Two different loops:

- **Your learning**: realistic with the loop above.
- **The agent improving**: it does not train itself. What improves it is data from the sessions, handled by people and gated by evaluation:
  - questions answered with "can't find" become a backlog of corpus gaps;
  - your misconceptions and corrections become new golden questions;
  - every change (new documents, prompt, threshold) is kept only if the evaluation does not get worse (retrieval hit rates, the agent golden set).
  - Tutor-generated text must never be written straight into the corpus, because that creates a loop where the system learns its own mistakes.

Fine-tuning model weights is out of scope.

## 4. A second topic: AI infrastructure

**Status: topic configuration is built** (`topics/<name>.toml`, a request-level `topic`, sessions kept per topic). **The AI infrastructure pack itself is in the backlog.** The same design works with a different topic. A topic pack would be: corpus manifest (source, pinned commit, license), golden sets, domain tools, tutor prompts and a recalibrated relevance threshold.

- Today the code is mostly generic, but names, prompts and the mock tools say SRE; a small topic configuration layer would be needed.
- Candidate areas (GPU scheduling on Kubernetes, inference serving and KV cache, training infrastructure, LLM observability) were **not** surveyed, and no license check has been done.
- The field changes fast, so every source must be pinned to a commit and re-fetched on purpose.
- The relevance gate threshold (0.67) is specific to one embedding model and one corpus and has to be recalibrated per pack.

## 5. Mock interviews (backlog)

A later use of the tutor: the agent plays an interviewer for a specific role at a foreign company, asks in English, and gives feedback on the answers against sources. It needs the tutor first, a topic pack for the role, and an English-only speaking mode; the same caveat applies that a 7B local model's judgement of an answer has not been measured.

## 6. Suggested order

1. **A text-only Feynman tutor** on the existing stack, plus a small golden set of explanations to check its judgement. This tests the part that matters (the teaching quality) without voice latency.
2. A topic configuration layer, so the same code serves SRE, this project and later AI infra.
3. **Voice as input and output only**, push-to-talk, around the same endpoint.
4. An AI infrastructure pack (corpus survey, license check, golden set).

Voice multiplies latency and failure modes, so it comes after the tutoring works in text.

## 7. Decisions and approvals this needs

Approved on 2026-11-28: new dependencies (the speech libraries are installed as an optional group), the topic configuration, and voice before the tutor; the AI infrastructure pack waits.

- Install a speech-to-text library and download a model; microphone permission; whether to reuse the Kokoro image.
- Which language(s) you want to speak, and whether English technical terms are mixed in.
- Whether a hosted model may be used for the tutor role (needs an API key) if the local one is not good enough.
- Where learner progress is stored (Redis or Postgres) and how long; it is personal learning data.
- Sessions are currently not authenticated (see Known issues in [progress.md](progress.md)); a personal tutor would need that fixed first if it is ever shared.
