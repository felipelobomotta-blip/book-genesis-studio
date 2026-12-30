<div align="center">

# Book Genesis Studio

**Turn a one-line shower idea into an audited, EPUB-ready book — locally, on your own AI CLI.**

[![License: MIT](https://img.shields.io/badge/License-MIT-C38A48.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20External-2E7D32.svg)](#quick-start-local-web-studio)
[![Portable Skills CI](https://github.com/felipelobomotta-blip/book-genesis-studio/actions/workflows/portable-skills.yml/badge.svg)](https://github.com/felipelobomotta-blip/book-genesis-studio/actions/workflows/portable-skills.yml)
[![GitHub Stars](https://img.shields.io/github/stars/felipelobomotta-blip/book-genesis-studio?style=social)](https://github.com/felipelobomotta-blip/book-genesis-studio/stargazers)

*Zero external dependencies · Pure Python stdlib · Runs on your existing Codex / Claude Code / agent CLI · MIT licensed*

[Quick Start](#quick-start-local-web-studio) · [Why It's Different](#why-not-a-one-shot-ai-book-prompt) · [8-Phase Pipeline](#how-the-8-phase-pipeline-works) · [Install as Agent Plugin](#install-as-an-agent-plugin) · [Honest Evidence](#honest-validation--real-books)

</div>

---

<p align="center">
  <img src="assets/studio/studio-home.png" alt="Book Genesis Studio — Local Editorial Web UI with Shower-Idea Catalyst, Book Formats, and Bookshelf" width="100%" />
</p>

## Quick Start (Local Web Studio)

Use Python 3.10+ to write and save chapters locally. AI features use your own signed-in Codex or Claude Code CLI and may consume your account quota.

```bash
git clone https://github.com/felipelobomotta-blip/book-genesis-studio.git
cd book-genesis-studio
python book_genesis_studio.py
```

The browser opens the local Studio at `http://127.0.0.1:4173`. Choose **EN** or **PT-BR** for the interface. Set the book language separately, enter a premise and choose a creative direction.

| Mode | What happens next |
| --- | --- |
| Authorial Workbench | Write the first chapter directly in the editor. Use **Save & Snapshot** or Ctrl/Cmd+S to save to disk. Press Esc to leave Focus. |
| Collaborative | Choose when to review the premise, outline or first chapter. Approve each selected checkpoint to continue. |
| Autonomous | Follow the eight editorial phases through audits, revision, scoring and export. |

**Protecting your work.** The browser keeps unsaved drafts locally. Save a version to write the manuscript to the project folder. If another tab changed the chapter, inspect the disk version before overwriting. When a chapter moved or was deleted, you can save the draft as a new chapter. The revision list follows each chapter across moves. Older snapshots without a verifiable chapter identity stay in `.book-genesis/studio-history/` for manual recovery.

**Before publishing.** Open **Publish & EPUB** to check editorial approval and the verified export separately. A complete export can still have editorial issues. After editing an exported book, rerun evaluation and export before sharing the new edition.

---

## Inside Book Genesis Studio

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="assets/studio/studio-reader.png" alt="Book Genesis Studio — Live Workspace, 8-Phase Pipeline, and Serif Book Reader" width="100%" />
      <p align="center"><strong>Live Editorial Workspace & Serif Reader</strong><br/>Track all 8 phases, inspect real word counts, and read finished chapters in <em>Paper</em>, <em>Sepia</em>, or <em>Night</em> mode while later chapters draft.</p>
    </td>
    <td width="50%" valign="top">
      <img src="assets/studio/studio-critics.png" alt="Book Genesis Studio — 4-Reader Blind Panels and Critics X-Ray" width="100%" />
      <p align="center"><strong>Strict Blind Critic Isolation</strong><br/>Four distinct readers (genre fan, skeptic, adjacent reader, airport reader) evaluate cold in isolated contexts — never seeing the outline, target score, or rubric.</p>
    </td>
  </tr>
</table>

---

## Why Not a One-Shot AI Book Prompt?

Most "AI book generators" dump 50,000 words of repetitive slop in a single session because the same prompt writes the prose and praises itself. Book Genesis separates **creation**, **criticism**, and **measurement**:

| Problem with One-Shot AI Drafts | How Book Genesis Studio Solves It |
| :--- | :--- |
| **Self-praising bias ("10/10 masterpiece!")** | **Strict critic isolation:** Writers never see the rubric, quality target, or gate thresholds. Blind readers never see the outline or earlier scores. |
| **Weak one-line premise stretched thin** | **Shower-Idea Catalyst:** Expands a messy 1-line spark into 3 distinct commercial angles before locking the brief. |
| **Plot holes & character amnesia by chapter 8** | **Continuity ledger + causal contracts:** 7-layer characters, verified chapter plans, and continuity checks every 5 chapters. |
| **Robotic rhythm & invisible AI tells** | **Deterministic Prose X-Ray:** Pure-code telemetry (EN & PT-BR) measuring dialogue ratio, sentence rhythm (`mean ± SD`), and machine tells — preserving Portuguese dialogue *travessões*. |
| **Endless rewriting that makes drafts worse** | **Bounded A/B revision:** Creative rewrites only ship if they win a decisive blind 4-reader comparison (at least 3/4 preference, no ties). Strictly bounded at 3 passes per gate. |
| **Fake "guaranteed bestseller" hype** | **Radical honesty:** Every report preserves failed checks, unmet gates, and simulated-vs-human limits in plain sight. |

---

## How the 8-Phase Pipeline Works

<p align="center">
  <img src="assets/brand/book-genesis-workflow.png" alt="An idea moving through files and writing skills into an open book" width="90%" />
</p>

1. **Phase 0 · Intake & Catalyst.** Your raw spark becomes a neutral brief: genre, target reader, comparable titles in your language, and four simulated readers tailored to this book.
2. **Phase 1 · Foundation.** Seven-layer characters with wounds and contradictions, a thematic question, a voice contract anchored to real craft patterns, and an emotional curve.
3. **Phase 2 · Architecture.** Causality-verified chapter outline, opening strategy, and continuity ledger that keeps facts, timelines, and object custody straight.
4. **Phase 3 · Drafting.** Every chapter saved as a clean Markdown file. Blind reader checkpoints run at Chapter 1, around 25% and 50%, and before the climax, with continuity checks every five chapters.
5. **Phase 4 · Adversarial Audit.** A read-only auditor inspects the full manuscript and deterministic Prose X-Ray, quoting exact passages rather than vague impressions.
6. **Phase 5 · Bounded A/B Revision.** Up to 3 passes per gate. Creative rewrites require a decisive blind 4-reader preference win; narrow factual fixes require independent canon verification. Originals are always preserved.
7. **Phase 6 · Calibrated Score.** Three isolated readings across a 10-dimension rubric, recording independence grade and any unmet gates honestly.
8. **Phase 7 · Editorial Package & EPUB.** Generates logline, back-cover blurb, store description, ending-inclusive synopsis, query letter, cover brief, BookTok/word-of-mouth kit, a simulated storefront Hook Test across 3 angles, and a validated `EPUB` + `manuscript.md` (with optional `DOCX`/`PDF` when local dependencies exist).

Everything lives as plain files in a folder you own. Pause or close the app anytime — come back tomorrow and resume from the exact last verified checkpoint.

---

## Honest Validation & Real Books

> **No workflow can guarantee a bestseller, and this one says so in every report.** Complete unattended full-book runs are in active beta (`v5.2.0-beta.1`), and every report preserves failed checks instead of hiding them.

<table>
  <tr>
    <td width="22%" align="center" valign="middle">
      <a href="https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-eden-2030-v1">
        <img src="web/covers/the-eden-code-2030.jpg" alt="The Eden Code: 2030 — English Edition Cover" width="150" />
      </a>
    </td>
    <td width="22%" align="center" valign="middle">
      <a href="https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-eden-2030-v1">
        <img src="web/covers/o-codigo-de-eden-2030.jpg" alt="O Código de Éden: 2030 — Portuguese Edition Cover" width="150" />
      </a>
    </td>
    <td width="56%" valign="top">
      <strong>Case 12 · The Eden Code: 2030 / O Código de Éden: 2030</strong><br/>
      <em>Full bilingual speculative thriller &amp; mythological urban fantasy — built end-to-end with <code>v5.2.0-beta.1</code>.</em><br/><br/>
      • <strong>PT-BR:</strong> 91,135 words · 327 pages · <strong>EN-US:</strong> 86,003 words · 325 pages<br/>
      • <strong>Blind readers:</strong> 4/4 checkpoints passed (<code>3/4 yes</code>, zero <code>no</code> votes)<br/>
      • <strong>Honest Genesis Score V2:</strong> 8.01 raw / <strong>7.21 calibrated</strong> (−0.8, <code>Gates not met</code> vs. 8.50)<br/>
      • <strong>8 downloadable files:</strong> viral EPUB 3s, 14×21 cm print PDFs &amp; 300 DPI print wraps.<br/><br/>
      <a href="https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-eden-2030-v1"><strong>Download both editions →</strong></a> &nbsp;·&nbsp; <a href="examples/cases/o-codigo-de-eden-2030.md"><strong>How it was made →</strong></a>
    </td>
  </tr>
</table>

- **Also read Case 11:** [Vicente, O Lago das Mensagens](https://github.com/felipelobomotta-blip/book-genesis-studio/releases/tag/case-vicente-v1) — 32 chapters · 51,945 words · EPUB & PDF · Brazilian Portuguese *(earlier version; self-assessed score; judge it yourself).*
- **Try a 2-minute continuity test first:** [Catch a character using a secret before learning it](examples/continuity-review/README.md) — three short excerpts, a consistent control, recorded AI feedback, and a zero-model verification script.
- **Recorded full-length beta evidence:** Beta 6 completed a revised/exported 24-chapter, 83,517-word draft with a final automated literary result of **72.52/100** and unmet quality gates. See the [integration evidence](docs/editorial-integration-20261025.md), [adoption map](docs/research/editorial-adoption-20261025.md), and [native test report](docs/plugin-validation-20261023.md).
- **The Casebook:** [Twelve projects](SHOWCASE.md) across genres and languages documenting what worked and what failed. **Wrote a book with it?** Share it in [issue #13](https://github.com/felipelobomotta-blip/book-genesis-studio/issues/13) — an honest report is worth more than a star.

---

## Install as an Agent Plugin

Prefer running Book Genesis directly inside your coding agent without the web UI? No separate Book Genesis account or API key needed — it uses your existing host CLI and quotas.

### Codex
```bash
codex plugin marketplace add felipelobomotta-blip/book-genesis-studio --ref v5.2.0-beta.1
codex plugin add book-genesis@book-genesis
```

### Claude Code
```text
/plugin marketplace add felipelobomotta-blip/book-genesis-studio
/plugin install book-genesis@book-genesis
```

### Standalone Installer (16 Supported Agent Targets)
```bash
git clone https://github.com/felipelobomotta-blip/book-genesis-studio.git
cd book-genesis-studio
python runner/installer.py install claude   # or: codex, opencode, hermes, openclaw, antigravity, cursor, ...
```

Run `python runner/installer.py targets` to list all 16 targets (`--dry-run` previews changes; `verify-install` checks hashes). See [docs/portability.md](docs/portability.md) and [docs/compatibility.md](docs/compatibility.md).

Then open a conversation in an empty folder for your book and say:

> *Use Book Genesis. My idea is a mystery about a piano tuner who discovers a coded message hidden in an old recording. Write the complete book in English, revise it, and export Markdown and EPUB. Make strong creative decisions and continue without chapter-by-chapter approval.*

<details>
<summary><strong>What gets installed (4 portable skills) & headless CLI commands</strong></summary>

### Included Skills
- **`book-genesis`** — full 8-phase workflow, specialist guides, critic roles, rubric, patterns library, and export/verification scripts.
- **`beta-reader`** — standalone panel of contrasting test readers for any existing draft.
- **`editorial-package`** — standalone logline, blurb, synopsis, query letter, and cover brief generator.
- **`literary-agent-panel`** — simulated agents, acquiring editor, bookseller, and target readers evaluating market fit.

### Headless CLI Controller
```bash
python book_genesis.py doctor
python book_genesis.py new ./books/my-novel --host codex --model gpt-5.6-luna --effort high --author "Your Name" --autonomous --idea "Your one-line idea"
python book_genesis.py resume ./books/my-novel
```

See [docs/plugins.md](docs/plugins.md), [docs/controlled-native-acceptance.md](docs/controlled-native-acceptance.md), and [docs/architecture.md](docs/architecture.md).

</details>

---

## Development & Tests

```bash
python runner/installer.py verify-suite
python -m unittest discover -s tests -v
```

The suite check verifies skill self-containment, pipeline ordering, bundle reproducibility, and critic-isolation contracts across 700+ automated tests (no model calls required). See [CONTRIBUTING.md](CONTRIBUTING.md), [ROADMAP.md](ROADMAP.md), [SECURITY.md](SECURITY.md), [FAQ](docs/faq.md), and [CHANGELOG.md](CHANGELOG.md).

---

<div align="center">
Created by <a href="https://github.com/felipelobomotta-blip">Felipe Lobo</a> · MIT Licensed · If this helped you build a book or inspired your agent architecture, consider dropping a ⭐
</div>
