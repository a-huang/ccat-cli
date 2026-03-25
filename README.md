# CCAT Prep CLI

A local command-line study tool for practicing CCAT-style questions under time pressure.

This project is not the official CCAT. It is a practice CLI that simulates the format and pacing of a 50-question, 15-minute mixed exam across:

- `numerical`
- `verbal`
- `spatial`
- `logic`

It also includes focused drills, timed sprints, missed-question review, and session stats.

## Features

- Full 50-question timed exam mode
- Category and difficulty filtered drills with immediate feedback
- Timed category sprints with pacing reports
- Review flow for missed questions from past sessions
- Cross-session stats and coaching-style recommendations
- Local JSON-based persistence with no external services
- Python standard library runtime

## Requirements

- Python `3.11+`

Runtime has no third-party dependencies.

Development and testing use:

- `pytest`

Install dev dependencies with:

```bash
pip install -r requirements-dev.txt
```

## Quick Start

Clone the repo, move into it, and run the CLI with Python:

```bash
python -m ccat --help
python -m ccat exam
```

## Commands

### Full Exam

Run a full exam simulation:

```bash
python -m ccat exam
```

What it does:

- samples `50` questions
- uses the repo question bank in `ccat/data/questions.json`
- applies the built-in CCAT-style category mix
- gives you `15` minutes total

### Drill

Practice a short set with immediate feedback after each question:

```bash
python -m ccat drill
python -m ccat drill --cat numerical
python -m ccat drill --diff hard -n 15
python -m ccat drill --cat verbal --diff medium -n 12 --timer
```

Options:

- `--cat` `numerical|verbal|spatial|logic`
- `--diff` `easy|medium|hard`
- `-n` question count, default `10`
- `--timer` shows elapsed time per question in the header

### Sprint

Run a timed drill in one category:

```bash
python -m ccat sprint --cat numerical
python -m ccat sprint --cat logic -n 12 --time 180
```

Options:

- `--cat` required
- `-n` question count, default `10`
- `--time` time limit in seconds, default `180`

### Review

Review missed questions from prior sessions:

```bash
python -m ccat review
python -m ccat review --session
python -m ccat review --session --all
```

Behavior:

- default: reviews the most recent session
- `--session`: opens a session picker
- `--all`: shows all saved sessions in the picker instead of the recent subset

### Stats

Show cross-session performance:

```bash
python -m ccat stats
```

## Data and Persistence

The repo question bank lives at:

- `ccat/data/questions.json`

Your local session data is stored outside the repo in:

- `~/.ccat/sessions.jsonl`
- `~/.ccat/best_scores.json`

Notes:

- session history is stored as JSON Lines
- writes use an atomic write-then-replace approach
- malformed session lines are skipped instead of crashing the app

## Project Structure

```text
ccat/
  data/
    question_bank.py
    questions.json
    session_store.py
  display/
    cli.py
  engine/
    scorer.py
    timer.py
  models/
    question.py
    result.py
    session.py
  runners/
    drill.py
    exam.py
    review.py
    sprint.py
    stats.py
  main.py
tests/
```

## Running Tests

Run the full test suite:

```bash
pytest
```

Useful targeted runs:

```bash
pytest tests/test_exam_runner.py
pytest tests/test_drill_runner.py
pytest tests/test_review_runner.py
pytest tests/test_stats_runner.py
```

## Notes for Contributors

- Runtime is intended to stay standard-library only unless a new dependency is clearly justified.
- Question content is maintained in the repo question bank JSON.
- Session history and best scores are user-local and should not be committed.
