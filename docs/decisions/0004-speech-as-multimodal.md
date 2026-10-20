# 0004 · Speech counts as our multimodal feature

**Date:** Week 4 · **Decided by:** team

**Context.** The Week 3 lab asks for one multimodal, image-to-data feature with a low-confidence path. MockMate's natural interface is an interview you talk through, and the instructor confirmed that speech is an acceptable modality for this feature. An image feature (for example, reading a résumé or a whiteboard photo) would be a bolt-on that the product does not need. The team also has no OpenRouter key yet, so the vision path could not be run this week.

**Decision.** Our multimodal feature is voice: push-to-talk audio is transcribed to text, and a low-confidence transcript is confirmed with the candidate before it is scored. A voice turn is answered with speech as well as text; a typed turn is answered in text. The image path is dropped.

**Alternatives.**
- **Résumé / code-screenshot extraction.** Rejected: it duplicates data the candidate can type faster, and it needs the same key we do not have.
- **Both speech and image.** Rejected as scope creep for one feature.

**Consequences.**
- The confidence policy (`docs/confidence-policy.md`) governs transcripts, not extracted image fields.
- Architecture keeps one STT model call and, on voice turns, one audio-capable interviewer call (`VOICE_MODEL`); no vision call, no image storage, which is also a privacy win.
- Until the key is issued, only the policy and the architecture are designed; the STT call itself is the first thing to build when a key arrives.
