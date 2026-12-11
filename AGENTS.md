# birdspotter-guide

Local-first Minnesota bird-finding and backyard feeder guide with four distinct layers: taxonomy, ontology, knowledge graph, and semantic layer. See `README.md` for user overview, `docs/reframe.md` for architecture decisions, and `docs/specs.md` for issue specs.

## Commands

| Command | Purpose / notes |
| --- | --- |
| `uv sync --locked` | Install pinned dev and runtime dependencies from `uv.lock` |
| `uv run ruff check` | Lint `src/` and `tests/` |
| `uv run ruff format --check` | Check formatting |
| `uv run mypy` | Strict typecheck on `src/` and `tests/` |
| `uv run pytest` | Offline unit tests (no network, daemons, or private files required) |

## Layout

- `src/birdspotter_guide/taxonomy/`: AOS NACC canonical bird classification, hierarchy, historical-name crosswalk, and SKOS export.
- `fixtures/taxonomy/`: Checked-in zero-PII public AOS NACC subset and historical synonym rules for offline tests.
- `docs/`: Architecture reframe (`reframe.md`), PR spec suite (`specs.md`), and blog outline (`blog-series-outline.md`).
- `tests/`: Pytest unit suites (`test_*.py`).
- Gitignored local state: `.factory/`, `data/`, `cache/`, `output/`, `*.sqlite`.

## Rules and invariants

- **Private data airgap:** Never commit or publish raw MOU SQL dumps (`~/moumn_data/db/`), private reference exports (`~/moumn_data/reference/`), observer IDs (`user_id`), raw Audubon CBC CSVs, `private_outreach_candidate` spots, or the most recent two years of *The Loon* seasonal reports.
- **Layer boundaries:** Keep `taxonomy/` free of habitat, geography, scoring, and disclosure logic. Key taxa on stable AOS NACC integer `id` (`taxon_id`), never English common name.
- **Ambiguous historical splits:** Never silently collapse a split name (such as "Traill's Flycatcher") to one species; return all candidate taxa with `ResolutionKind.SPLIT`.
- **Curated homonym priority:** Curated regional synonyms override colliding current checklist names (for example, Minnesota "Common Moorhen" resolves to Common Gallinule; Old World Common Moorhen remains reachable by scientific name or `taxon_id`).
- **Writing style:** No em dashes or en dashes in docs, comments, or strings; plain active voice.

## CI

`.github/workflows/ci.yml` runs `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, and `uv run pytest` on pushes to `main` and pull requests.
