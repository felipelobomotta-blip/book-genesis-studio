# Case 12: O Código de Éden: 2030

## Snapshot

- **Genre:** Speculative thriller / mythological urban high fantasy
- **Languages:** **PT-BR** (`91,135` words, `327` pages) + **EN-US** (`86,003` words, `325` pages — *The Eden Code: 2030*)
- **Chapters:** **25 / 25** complete chapters
- **Pipeline:** **Book Genesis `v5.2.0-beta.1`**, full Phases 0–7 + editorial layout & print wrap
- **Public bilingual release (PT-BR + EN EPUB 3, 14×21 cm PDFs & print wraps):** [case-eden-2030-v1](https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-eden-2030-v1)
- **Blind-reader panels (`verify_book.py --check reviews: current, 0 errors`):** **4 / 4 PASS** (`opening 3/4`, `quarter-r4 3/4`, `midpoint-r1 3/4`, `prefinal-r1 3/4` — **zero `no` votes**)
- **Genesis Score V2 (3 independent evaluators, Grade B, `-0.8` calibration):** **8.01 raw / 7.21 calibrated** (internal `8.50` gate honestly recorded as `warning` / `Gates not met`)
- **Independence:** `Isolated subagent`, **Grade B** (read-only isolated contexts, isolation canary `passed`)

---

## Premise

At 03:14 AM underneath Avenida Paulista in São Paulo, critical-infrastructure engineer and former seminarian **Rafael Vasconcelos** intercepts an anomalous 49-byte packet on port `7830`. It fuses ancient Hebrew, Mayan vigesimal notation, and the exact neural signature of his sister **Sofia** — buried five years earlier after a seven-minute hospital blackout — stamped `STATUS=ATIVO`.

Within an hour, his biometric wristband is revoked, a strike team carrying photonic weapons breaches his building, and Rafael is erased from the civil grid. Alongside Mexican archaeoastronomer **Dr. Clara Mendoza**, he flees across **Teotihuacán, Sacsayhuamán, Giza, Iceland, and a submerged bunker beneath Lake Geneva** — discovering that ancient pantheons and the digital architecture of 2030 are layers of one reality-containment engine racing toward the solstice of **21 December 2030, 23:59 UTC**.

---

## How It Was Made (End-to-End Pipeline)

This novel was produced locally using **Book Genesis `v5.2.0-beta.1`** (`phases 0 → 7`) — every draft, panel vote, audit, revision promotion, and export recorded with SHA-256 provenance rather than hand-waved:

1. **Phase 0 — Intake & Market Map:** One-paragraph premise expanded into three commercial directions; author selected **Direction 3** (full standalone novel, `90k–110k` words, 25 chapters, blind readers enabled). Researched Brazilian & translated comps (*A Batalha do Apocalipse*, *Deuses Americanos*, *O Problema dos Três Corpos*, *Matéria Escura*, *Alfa-Hélice*) and passed the subagent isolation canary (**Grade B**).
2. **Phase 1 — Foundation:** Built 10 characters (wounds, contradictions, physical tics), 4-level central theme (*safe glass cage vs. fallible freedom*), 4 motifs (copper cord, delayed reflection, sneakers with worn blue Velcro, empty center), original `pt-BR` voice contract, and 25-chapter emotional curve.
3. **Phase 2 — Architecture:** 25-chapter outline locked to a strict 21-day December 2030 calendar (`Tue 03/12` → `Tue 24/12`), causal world-rule contract (`W-01`–`W-06`), opening 10% strategy, and continuity ledger. Neutral verifier returned `PASS`.
4. **Phase 3 — Drafting (25 Chapters in 5 Blocks):** Written chapter by chapter, staged via `stage_chapter.py` with SHA-256 checks, five periodic continuity audits (`continuity-check-01..05`), and four blind-reader checkpoints (`opening`, `quarter`, `midpoint`, `prefinal`).
5. **Phase 4 — Independent Adversarial Audit:** Read-only auditor over neutral packet returned `audit_status: revise` (`5 High`, `8 Medium`, `2 Low` — catching the Ch. 16→17 clock gap, 7 vs. 4-minute blackout discrepancy, Ch. 18 knowledge leak, Ch. 22 setup gap, and midpoint word ratio `44.2%`).
6. **Phase 5 — Revision Loop & Formal A/B Promotions:**
   - **6 blind counterbalanced A/B comparisons** (`build_comparison.py` → `validate_blind_reader.py` → `decide_comparison.py` → `promote_chapter.py`), all promoted **4/4 unanimously**:
     - `chapter-12` (midpoint): fixed grate order, dead-watch contradiction, synopsis closing → **`3/4 yes` (`PASS`)**
     - `chapter-20` (prefinal): fixed cardinal geometry, hatch height, jargon → flipped **`2/4 FAIL → 3/4 yes (PASS)`**
     - `chapter-06` (quarter, 4 passes): stripped sewer lore dumps, planted Kaelen early on Texcoco side, replaced robotic serpent countdown with physical copper short → flipped **`1/4 FAIL → 2/4 → 3/4 yes (PASS)`**
   - Structural midpoint balanced to **`45.19%`** at Chapter 12 (`41,180 / 91,135` words); Verification Auditor confirmed **`audit_status: pass` (`0/5 High` open)**.
   - Surgical **Prose & Coherence V2 pass** across 21 non-panel chapters: eliminated all `"não houve"` (`0`), dropped `não X; Y` from `15` to `3/25` chapters, raised neutral dialogue tags above `80%`, planted `VALQUÍRIA-7` in Ch. 10, unified Lukas's backstory in Ch. 18, and planted Clara's backup radio in Ch. 3.
7. **Phase 6 — Honest Genesis Score (V1 & V2):** Three fresh isolated evaluators read all 25 chapters verbatim (`catalog-v2.json`) and were validated via `validate_rubric.py` (`EXIT=0`, max spread `0.70`, confidence `high`).
   - **V1 → V2 delta:** `Pacing` `7.8 → 8.1`, `Characters` `8.0 → 8.2`, `Theme` `8.3 → 8.4`, `Originality` `7.8 → 7.9`, `Opening` `8.8`, `Emotion` `8.3`, `Market` `8.2`, `Voice` `7.9`, `Prose` `7.3`, `Coherence` `7.1` (**weighted `8.01` raw / `7.21` calibrated** after `-0.8`).
   - **8 literal micro-typos caught by all 3 V2 evaluators** (including two regex substitution artifacts in Ch. 16/22, one pre-reform `ü` in Ch. 10, and `"consola"` in Ch. 24) were fixed before final export.
8. **Phase 7 — Editorial Package, Cover & Production Builds:**
   - **4-reader Hook Test** selected *Techno-Thriller of Grief & Urgency* (`10/12 yes`, `4/4 keep reading`) paired with the *Glass Cage vs. Freedom* dilemma (`6/12`, hostile reader's top pick).
   - **Cover:** *The Economist* editorial collage × IMAX sci-fi poster aesthetic — crimson `2030` badge, Avenida Paulista inverted reflection, fractured basalt/crystal pyramid, feathered serpent, Norse rune disc & wing, scales of Maat, biometric wristband vs. brass pocket watch, Aquarius rift.
   - **Deliverables built & verified:**
     - **Viral EPUB 3** (cover-embedded, drop caps, epigraph, 7 shareable quote cards, book-club questions, author note, rich OPF 3 metadata)
     - **Print interior PDF (`14 × 21 cm`, 327 pages)** — embedded Palatino Linotype, mirror margins, odd-page chapter openers, running headers, two-pass real TOC
     - **Full open print wrap PDF (`304 × 216 mm`, 300 DPI)** — `140 mm` back + `18 mm` spine (Pólen Soft `80 g/m²`) + `140 mm` front + `3 mm` bleed + ISBN reserve box
     - **Canonical Book Genesis export** (`export_book.py --require-complete-pipeline`, `verify_book.py --check all: EXIT=0`)

---

## Limits Of This Case (Honesty Policy)

- **Grade B simulated independence:** Blind readers, auditors, and rubric evaluators ran in fresh isolated subagent contexts, but in the same model family as the orchestrator/writer. No external human beta readers, editors, or agents have read this book.
- **Unmet internal rubric target:** The calibrated score (`7.21` weighted, `6.30` floor in `Coherence` pre-micro-fixes) is honestly recorded as **`Gates not met`** against Book Genesis's default `8.50` floor — proving the pipeline reports real friction instead of inflating scores to pass.
- **No re-score after the final 8 literal micro-fixes:** Those 8 fixes were verified via automated scan and human inspection before export, without running a V3 rubric pass.
- **Pre-publication status:** This release demonstrates an end-to-end Book Genesis build, not commercial validation or final professional human copyediting.
