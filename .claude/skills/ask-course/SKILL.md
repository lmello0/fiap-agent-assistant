---
name: ask-course
description: Answer a question about the student's course content from the local extracted lessons, citing lesson and video timestamp. Use when the student asks what the course says about a topic, where something is taught, or for the Tech Challenge requirements.
---

Answer from `<data>/content/`, the course as extracted. Answer in pt-BR.

1. **Locate**: grep `<data>/content/` for the question's terms and their synonyms (pt-BR and English, for example "rastreamento" and "tracing"). When the hits are many, read `index.md` and the `O QUE VOCÊ VIU NESTA AULA?` recaps to narrow them down.
2. **Read** the relevant passages in the matching lessons, the e-book text and the transcripts both.
3. **Answer** with **citations**: every claim taken from the course points to the lesson file and, for videos, the `[hh:mm:ss]` marker, for example `fase-3/02-api-gateway/aula-04-conhecendo-o-kong.md`, vídeo 2 [00:12:40].

Keep what the course says apart from what you add. Put your own explanation, corrections or market context under a separate **Além do curso** heading, so the student knows which part will be graded. When the course does not cover the topic, say so plainly and point to the closest lesson.
