# Book Genesis Casebook

This showcase documents 12 book projects used to stress-test Book Genesis across genres, languages, and pipeline versions. Some cases have public artifacts in this repository. Others are local production cases summarized without private manuscript text.

Cases 11 (Vicente) and 12 (O Código de Éden: 2030) ran the pipeline to the end and produced complete publication packages. Their scores remain honest system self-assessments, and no external human reader has evaluated them — see the limits section in each case file.

Read the finished books yourself:
- Case 12 (**PT-BR 91,135 words + EN 86,003 words, v5.2.0-beta.1**): viral EPUB 3, 14×21 cm PDFs, and full open print wraps in both languages in the [case-eden-2030-v1 release](https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-eden-2030-v1).
- Case 11 (**51,945 words, PT-BR, V5**): EPUB and PDF in the [case-vicente-v1 release](https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-vicente-v1).

Every case so far is the maintainer's own; community cases are welcome through [issue #13](https://github.com/felipelobomotta-blip/book-genesis-studio/issues/13).

## Summary

| # | Book | Genre | Language | Pipeline | Current lesson |
|---|------|-------|----------|----------|----------------|
| 1 | Protocolo Nao Encontrado | memoir / generational essay | PT-BR | early simple pipeline | fewer constraints produced stronger human response |
| 2 | Age of Aquarius | hermetic fantasy | EN | V3/V4 evaluation loop | internal score can rise fast, but external taste still matters |
| 3 | Protocolo Vermelho | vigilante thriller | PT-BR | V4 -> V5 recalibration | pacing and voice were harder than action concept |
| 4 | The Source Code / v2 | literary sci-fi thriller | EN | portable-agent revision | audit-first revision prevents infinite polishing |
| 5 | The Trumpet Protocol | apocalyptic literary thriller | EN | V5/universal-core production | custom dimension scoring works when genre has special obligations |
| 6 | The Seventh Manuscript | dark academia literary thriller | EN | portable-agent foundation and drafting | meta-genre projects need reader-risk control from Phase 1 |
| 7 | Iron Core | LitRPG / dungeon core | EN | V5 production | custom SRE-methodology constraint creates a real market wedge |
| 8 | The Saltwater Loaf | cozy mystery | EN | V5 production | fair-play cluing can be designed as a testable system |
| 9 | Agenda 2030 | apocalyptic sci-fi/fantasy | EN | portable-agent foundation | large-scale concept needs RAG/foundation calibration before drafting |
| 10 | The Source Code | literary sci-fi thriller | EN | V4/V5 production | long revision loops revealed diminishing returns |
| 11 | Vicente — O Lago das Mensagens | spiritist fiction | PT-BR | V5 production, Phase 6 complete | a floor that moves on counted defects (8.2 -> 8.6) is a different claim than one that moves on re-reading |
| 12 | O Código de Éden: 2030 / The Eden Code: 2030 | speculative thriller / mythological fantasy | PT-BR + EN | `v5.2.0-beta.1`, Phases 0–7 + print wraps | 4/4 blind-reader panels flipped to `PASS` (`3/4 yes`), honest Genesis Score V2 (`8.01` raw / `7.21` calibrated, `Gates not met` kept transparent), full bilingual release |

## Public Artifact Sets

### Protocolo Nao Encontrado

Existing public artifacts:

- [Genesis score](examples/protocolo-nao-encontrado/genesis-score.md)
- [Beta notes](examples/protocolo-nao-encontrado/beta-notes.md)
- [Outline](examples/protocolo-nao-encontrado/outline.md)
- [Sinopses PT-BR](examples/protocolo-nao-encontrado/sinopses.md)
- [Synopsis EN](examples/protocolo-nao-encontrado/synopses-en.md)
- [Synopsis ES](examples/protocolo-nao-encontrado/synopses-es.md)

### Age of Aquarius

Existing public artifacts:

- [Genesis score](examples/age-of-aquarius/genesis-score.md)
- [Outline](examples/age-of-aquarius/outline.md)
- [Synopses](examples/age-of-aquarius/synopses.md)

## Portable-Agent Case Notes

The newer production cases are summarized in [examples/cases/](examples/cases/):

- [Protocolo Vermelho](examples/cases/protocolo-vermelho.md)
- [The Source Code / v2](examples/cases/the-source-code.md)
- [The Trumpet Protocol](examples/cases/the-trumpet-protocol.md)
- [The Seventh Manuscript](examples/cases/the-seventh-manuscript.md)
- [Iron Core](examples/cases/iron-core.md)
- [The Saltwater Loaf](examples/cases/saltwater-loaf.md)
- [Agenda 2030](examples/cases/agenda-2030.md)
- [Vicente — O Lago das Mensagens](examples/cases/vicente-mensagens.md) — delivered through Phase 6
- [O Código de Éden: 2030](examples/cases/o-codigo-de-eden-2030.md) — full `91,135`-word novel delivered through Phase 7 + Economist×Cinema print wrap (`case-eden-2030-v1`)

## What The Cases Changed

1. The system stopped treating more skills as automatically better.
2. Genesis Score remained useful, but only after adversarial audit.
3. The evaluator needed calibration against external reader response.
4. Drafting with too many live constraints produced defensive prose.
5. File-backed state made long book runs resumable across agents.
6. Custom scoring dimensions were useful for genre-specific promises.

## Manuscript Policy

Manuscripts are not stored in the repository, which documents process, scoring and representative artifacts. The exception is case 11, published as a release so the result can be read and judged, not only described.
