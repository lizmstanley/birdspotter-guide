# birdspotter-guide: Project Specification Suite

This document splits `birdspotter-guide` into eleven small, independently shippable specs sized for one cohesive PR each, following `~/vscode/liz-factory/skills/spec/SKILL.md` and `~/vscode/liz-factory/skills/create-issue/SKILL.md`.

All architectural frame decisions trace to [docs/reframe.md](reframe.md) (Option B selected: Embedded 4-Layer Local-First Stack with SQLite/FTS5 + H3, served behind a thin stateless API for a `birdspotter`/`cbc-scout`-styled PWA).

## Build Order and Dependencies

```text
PR-01 (Repo scaffold, agent-instructions, and Taxonomy)
  └── PR-02 (Ontology schema + build validator)
        ├── PR-03 (Inbound/outbound privacy + disclosure policy gates)
        ├── PR-04 (Offline MOU sanitizer + SQLite/FTS5 Knowledge Graph compiler) [depends on PR-01, PR-02, PR-03]
        └── PR-05 (Offline spatial public-site + H3 res-8 SQLite pack builder)   [depends on PR-02, PR-03]
              ├── PR-06 (Semantic Layer: Species Finder - UC1)                   [depends on PR-03, PR-04, PR-05]
              └── PR-07 (Semantic Layer: Yard & Feeder Predictor - UC2)          [depends on PR-03, PR-04, PR-05]
                    ├── PR-08 (CLI, stdio MCP server, and public teaching fixtures) [depends on PR-06, PR-07]
                    ├── PR-09 (Stateless HTTP API + Birdspotter-styled PWA + BYOK eBird) [depends on PR-06, PR-07, PR-08]
                    ├── PR-10 (adapt-region skill + review-skill-efficiency & agent-instructions audit) [depends on PR-05, PR-08]
                    └── PR-11 (Dual-audience teaching docs and blog companion artifacts) [depends on PR-08, PR-09]
```

Parallel groups: PR-06 and PR-07 can run in parallel once PR-04 and PR-05 ship. PR-09, PR-10, and PR-11 can run in parallel once PR-08 ships (PR-11 finishes screenshots/links after PR-09).

---

## Spec 01: Repo Scaffold, Agent Instructions, and Canonical Taxonomy Layer

### Problem
`~/vscode/birdspotter-guide` currently holds only `.git` and `README.md`. Existing birding projects on this machine resolve species names inconsistently: `~/vscode/birdspotter-microhabitats/src/birdspotter_microhabitats/scoring.py` uses an 8-entry hardcoded map plus an optional CSV, and `~/vscode/loon-graphrag/data/reference/aou.jsonl` uses an older MOU export rather than the updated AOS NACC species checklist at `~/aou_data/NACC_list_species (4).csv` (2,226 species rows with stable integer `id`, `order`, `family`, `subfamily`, `genus`, `species`, `annotation`, and status flags).

### Goal
Set up the `birdspotter-guide` repository with unified agent instructions and a standalone bird classification and historical-name lookup layer so every downstream layer identifies birds by one stable canonical identifier across current and historical names.

### Outcome
The repository passes linting, formatting, strict type checking, and automated tests from a fresh checkout, exposes one short root agent instruction set wired for Claude Code, Codex, Cursor, Copilot, and Gemini CLI, and resolves current English names, scientific names, historical Minnesota journal names, splits, lumps, and taxonomic ancestors (genus, subfamily, family, order) against the updated North American bird checklist. Every lookup returns a structured resolution record distinguishing exact matches from historical synonyms and multi-species splits, with zero habitat, geography, or policy logic inside the taxonomy layer.

### Scope
- Populate `~/vscode/birdspotter-guide` following `~/vscode/liz-factory/templates/python-service` (without clobbering `.git` or `README.md`): `pyproject.toml`, CI workflow (`ruff check`, `ruff format --check`, `mypy`, `pytest`), `.gitignore` (ignoring local `data/`, `cache/`, `output/`, `*.sqlite`).
- Author root `AGENTS.md` (<=150 target lines, strictly <=200 lines and <=16 KiB per `liz-factory:agent-instructions`), root `CLAUDE.md` (`@AGENTS.md` on line 1), and `.gemini/settings.json` (`{"context": {"fileName": ["AGENTS.md"]}}`).
- Build `src/birdspotter_guide/taxonomy/`:
  - Importer for `~/aou_data/NACC_list_species (4).csv` keyed on AOS NACC `id` (`taxon_id`), capturing `common_name`, `scientific_name`, `order`, `family`, `subfamily`, `genus`, `rank`, `annotation`, and status flags.
  - Historical name and synonym crosswalk importer consuming MOU `aou`/`bird` (`previous_species`, `base_species`) and curated synonym rules from `~/vscode/loon-graphrag/src/loon_graphrag/historical_names.txt`, recording `resolution_kind` (`current`, `renamed`, `lumped`, `split`, `spelling_variant`).
  - Read-only lookup API (`resolve_name`, `get_taxon`, `get_ancestors`, `get_descendants`) plus optional SKOS JSON-LD export for teaching inspection.
- Checked-in public unit-test fixture subset derived strictly from public AOS NACC rows and public historical synonym pairs.

### Non-goals
- Habitat affinities, seasonal timing, locations, privacy policies, scoring, or UI code.
- Committing raw MOU database tables or private exports.

### Constraints
- Project name is `birdspotter-guide` (Python package `birdspotter_guide`).
- Raw MOU database dumps (`~/moumn_data/db/`) and private reference exports (`~/moumn_data/reference/`) must never be committed (`~/moumn_data/tools/reference_export/README.md`).
- Root `AGENTS.md`, `CLAUDE.md`, and `.gemini/settings.json` must obey `~/vscode/liz-factory/skills/agent-instructions/SKILL.md`.

### Decisions
- **Architecture frame:** Option B (Embedded 4-Layer Local-First Stack with SQLite/FTS5 + H3 and thin read-only PWA API). Rejected Options A, C, and D per [docs/reframe.md](reframe.md).
- **Canonical taxon key:** Use AOS NACC numeric `id` from `~/aou_data/NACC_list_species (4).csv` rather than English common name. Source: `NACC_list_species (4).csv` provides a stable integer `id` across name and genus revisions.
- **Ambiguous historical splits (such as "Traill's Flycatcher" or "Mew Gull"):** Return all candidate `taxon_id` values with `resolution_kind = "split"` instead of guessing silently. Source: `~/vscode/loon-graphrag/docs/design/graph-seed-and-eval.md`.

---

## Spec 02: Declarative Ontology Schema and Build-Time Validator

### Problem
In `~/vscode/birdspotter-microhabitats/src/birdspotter_microhabitats/models.py` and `ecology.py`, domain entities, microhabitat literals, and winter rules are hardcoded in Python without a formal domain schema covering full-year seasonality, orthogonal yard and water features, in-yard cover tags, explicit weather modifiers, provenance tiers, or sensitive-species disclosure ceilings. Without an executable ontology contract, the ontology layer risks degenerating into passive YAML documentation duplicated in Python conditionals.

### Goal
Define one machine-checked domain vocabulary of entity types, typed relationships, yard-feature facets, conditional ecological rules, and governance axioms that validates the knowledge graph at build time and drives query evaluation directly.

### Outcome
The repository holds a single declarative ontology definition and a build validator that rejects any candidate knowledge graph containing unknown relationship types, missing provenance, private-land sites marked public, persisted user yard profiles, or sensitive taxa attached to exact point coordinates. Downstream semantic evaluation reads models validated directly against this ontology rather than duplicating ecological or policy vocabularies in separate hardcoded tables.

### Scope
- Build `src/birdspotter_guide/ontology/`:
  - Declarative LinkML schema (`schema/birdspotter_ontology.yaml`) defining:
    - Core entity classes: `TaxonRef`, `County`, `Region`, `Subregion`, `PublicSite`, `Microhabitat`, `SeasonWindow`, `WeatherCondition`, `EvidenceRecord`, `SensitivityPolicy`.
    - Orthogonal yard-feature classes (preventing combinatorial enum explosion):
      - `FeederSetup`: `mechanism` (`tube`, `hopper`, `platform_tray`, `suet_cage`, `window`, `nectar_port`, `ground_scatter`) paired with `food_type` (`black_oil_sunflower`, `nyjer`, `suet`, `peanuts`, `safflower`, `white_proso_millet`, `cracked_corn`, `sugar_nectar`, `fruit_jelly`, `mealworms`).
      - `WaterFeature`: `style` (`elevated_birdbath`, `ground_birdbath`, `pond_stream`, `shallow_puddle`) paired with boolean modifiers (`is_heated`, `is_moving`, `has_dripper_or_mister`).
      - `YardCoverTag`: optional in-yard cover tags (`mature_conifers`, `mature_deciduous`, `dense_shrubs_or_brush_pile`, `native_forbs_or_unmowed_edge`, `open_lawn_only`), explicitly distinct from GIS-derived surrounding landscape microhabitats.
      - `YardProfile` marked `ephemeral_request_only: true` (validator rejects any persisted `YardProfile` node in a graph bundle).
    - Typed relationship predicates (`PREFERS_MICROHABITAT`, `HAS_MICROHABITAT`, `LOCATED_IN_COUNTY`, `IN_REGION`, `OCCURS_IN_COUNTY_SEASON`, `HAS_MIGRATION_WINDOW`, `ATTRACTED_TO_FEEDER_FOOD`, `ATTRACTED_TO_WATER`, `FAVORS_YARD_COVER`, `RESPONDS_TO_WEATHER`, `DOCUMENTED_IN_REPORT`, `SUBJECT_TO_DISCLOSURE_POLICY`).
    - Explicit provenance tiers (`mou_summary`, `loon_public_gt2yr`, `microhabitat_gis`, `curated_ecology`, `ebird_live_byok`) and disclosure ceilings (`public_point`, `public_park_unit`, `county_and_habitat_only`).
    - Conditional rule model (`season_filter`, optional `temp_f_max`/`temp_f_min`/`snow_in_min`/`wind_dir`, `weight_delta`, `provenance_tier`, `citation`).
  - Bound Pydantic models and `validate_kg_bundle` build-time validator with failing-closed tests.

### Non-goals
- Ingesting MOU data, fetching GIS layers, or answering user queries.
- Running an OWL-DL reasoner or maintaining a separate RDF/SPARQL store.

### Constraints
- `private_outreach_candidate` spots must never be accepted as public sites (`~/vscode/birdspotter-microhabitats/AGENTS.md`).
- Must pass strict Python type checking (`mypy --strict`).

### Decisions
- **LinkML YAML + Pydantic + deterministic Python validator over RDFS/OWL + Oxigraph:** Avoids dual-store complexity while keeping build-time mechanical validation. Source: [docs/reframe.md](reframe.md).
- **Separate surrounding landscape (`Microhabitat`) from in-yard cover (`YardCoverTag`):** 30m NLCD pixels classify most suburban lots as developed, so satellite data measures neighborhood species pool while optional user tags capture immediate lot shelter. Source: user confirmation.
- **Clade-level policy inheritance:** Sensitivity policies may attach to a species or an ancestor taxon (for example, `Strigidae`) resolved via Spec 01 taxonomy ancestors (assumption: no source decides it; makes Taxonomy inheritance vs. Ontology policy unmistakable).

---

## Spec 03: Symmetric Privacy and Disclosure Policy Gates

### Problem
Two opposite privacy risks must be enforced systematically: (1) outbound disclosure of roost-sensitive or MOU-sensitive species (MOU `sensitive_sps.deferred_days` only delays recent sightings and does not prevent a habitat guide or historical report excerpt from revealing recurring owl roosts), and (2) inbound exposure of a user's exact home coordinates and yard inventory when fetching weather, resolving surrounding microhabitats, or writing logs.

### Goal
Enforce both outbound sensitive-species protection and inbound user-location protection through one testable policy boundary so neither exact roost locations nor exact home coordinates can leak through responses, external weather calls, text excerpts, logs, or map payloads.

### Outcome
Running any query input or recommendation through the policy layer snaps user coordinates to a coarse spatial cell before external weather requests or logging, forbids persisting yard profiles server-side, downgrades sensitive taxa to county-and-habitat guidance without point pins, suppresses seasonal-report excerpts naming specific local sites for sensitive taxa, and blocks private-land sites. Red-team tests verify zero leakage across JSON responses, GeoJSON payloads, narrative excerpts, logs, and outbound weather parameters.

### Scope
- Build `src/birdspotter_guide/policy/`:
  - **Outbound sensitive-species gate:**
    - Combines MOU `sensitive_sps` with ontology-declared roost-sensitive owls (including Northern Saw-whet Owl, Long-eared Owl, Great Gray Owl, Boreal Owl, Northern Hawk Owl, Short-eared Owl, Snowy Owl).
    - Enforces `DisclosureCeiling`: strips `lat`/`lon` and specific sub-park/hotspot pins when `county_and_habitat_only`, returns broad public habitat guidance plus ethical viewing note, and suppresses seasonal-report text excerpts for sensitive species that could identify recurring roosts.
    - Hard-blocks `access_tier == "private_outreach_candidate"`.
  - **Inbound user-location gate:**
    - Snaps arbitrary `(lat, lon)` immediately to H3 resolution 7 (~5 km^2 cell center) before calling external Open-Meteo or writing logs; allows H3 resolution 8 (~0.74 km^2) lookup strictly against local offline data with zero network calls.
    - Ensures `YardProfile` never enters disk persistence, graph storage, or shared cache keys.
- Red-team pytest suite verifying Northern Saw-whet Owl pin suppression, prose excerpt filtering, private-land blocking, and home-coordinate coarsening before weather calls.

### Non-goals
- User accounts, login flows, or server-side saved yard profiles (PWA stores yard profiles strictly in the user's own browser storage).

### Constraints
- Observer `user_id` from MOU tables must never appear in any output (`~/moumn_data/db/mounorg_sightings.sql`).
- Private-land outreach candidates must never appear in public exports (`~/vscode/birdspotter-microhabitats/AGENTS.md`).
- Most recent two years of *The Loon* seasonal reports must never be exposed (`~/vscode/loon-graphrag/README.md`).

### Decisions
- **Roost-sensitive owl ceiling:** Default roost-sensitive owls to `county_and_habitat_only`, stricter than `sensitive_sps.deferred_days` alone. Source: [docs/reframe.md](reframe.md) (assumption: protects recurring roosts while keeping Saw-whet Owl habitat guidance useful and ethical).
- **Two-tier spatial resolution for inbound coordinates:** Local-only H3 resolution 8 for offline surrounding microhabitat lookup; H3 resolution 7 cell center for outbound Open-Meteo weather requests and logs (assumption: balances neighborhood accuracy with home-address privacy).

---

## Spec 04: Offline MOU Sanitizer and Embedded SQLite/FTS5 Knowledge Graph Compiler

### Problem
The local MOU database dump (`~/moumn_data/db/mounorg_sightings.sql`, 4.57 GB) and exported seasonal reports (`~/moumn_data/reference/seasonal_reports.jsonl`, 63,811 rows) hold decades of Minnesota occurrence, migration timing, park/county status, hotspots, and seasonal narratives, but they are private local files containing observer IDs (`user_id`), recent member-only seasons, and historical species names. Nothing currently compiles a sanitized, ontology-validated, provenance-backed knowledge graph from them.

### Goal
Compile private local ornithological summary records and public historical seasonal reports offline into one clean, inspectable embedded knowledge graph whose every node and edge is validated against the ontology and stripped of private or embargoed material.

### Outcome
Running the offline compiler against local MOU inputs produces a single read-only SQLite knowledge graph file containing typed nodes, directed edges, per-edge provenance metadata, and full-text search over public (>2-year-old) seasonal report excerpts. Every species resolves through the canonical taxonomy layer, the ontology validator passes with zero errors, and a build audit report confirms zero observer IDs, zero recent member-only seasons, zero raw sightings rows, and zero exact coordinates attached to sensitive species.

### Scope
- Build `src/birdspotter_guide/kg/`:
  - Offline sanitizer reading ONLY summary/reference tables from local `~/moumn_data` (via CLI flags, never committed):
    - `bird`, `earlylate`, `migration` (`ses`/`sen`/`sls`/`sln`/`fes`/`fen`/`fls`/`fln`), `occurrence`, `occurrence_season`, `occurrence_county`, `occurrence_park`, `hotspot` (stripping `user_id`), `sensitive_sps`, `counties.jsonl`.
    - `seasonal_reports.jsonl` and `seasonal_report_headers.jsonl` filtered strictly to `year <= current_year - 2` and gated by Spec 03 for sensitive species.
  - Seed loader for versioned YAML ecology files (`curated_ecology` provenance tier: habitat affinities, yard/feeder/water attraction rules, explicit weather modifiers).
  - Embedded SQLite + FTS5 store (`nodes`, `edges`, `edge_provenance`, `report_excerpts_fts`), validated via Spec 02 `validate_kg_bundle` before finalizing.
  - Build audit summary logging node/edge counts, unresolved names, excluded embargoed seasons, and zero-PII checks.

### Non-goals
- Ingesting the 55M-row raw `sighting` table in v1.
- Bulk LLM triple extraction over 63,811 seasonal report rows.
- Distributing compiled MOU SQLite bundles to client browsers.

### Constraints
- Never commit or publish `~/moumn_data/db/`, `~/moumn_data/reference/`, or `user_id` values (`~/moumn_data/tools/reference_export/README.md`).
- Exclude the current year and prior year of *The Loon* seasonal reports (`~/vscode/loon-graphrag/README.md`).
- Every node and edge must pass Spec 02 ontology validation.

### Decisions
- **Use SQLite + FTS5 as the sole embedded database engine (dropping DuckDB):** One stdlib-backed storage engine covers both the KG (`nodes`/`edges`/`edge_provenance`/`report_excerpts_fts`) and the Spec 05 H3 microhabitat table with zero extra database runtime. Source: user agreement on Option B + H3 SQLite discussion.
- **Skip raw 55M `sighting` rows and bulk LLM report extraction in v1:** Summary tables already provide curated seasonal/regional presence cleanly, and FTS5 over >2-year reports supplies cited context without noisy extraction. Source: [docs/reframe.md](reframe.md).

---

## Spec 05: Offline Spatial Public-Site and H3 Microhabitat Pack Builder

### Problem
`~/vscode/birdspotter-microhabitats` extracts 30m NLCD land cover, USGS 3DEP terrain, MN DNR springs, and OSM public parks only inside one CBC circle polygon. `birdspotter-guide` needs spatial microhabitat coverage for both public-access candidate sites across a region (Use Case 1) and arbitrary backyard coordinates (Use Case 2) with zero runtime GIS requests carrying a user's home coordinates.

### Goal
Precompute regional public-access microhabitat sites and local neighborhood land-cover summaries offline so both species-finding and backyard-visitor queries resolve surrounding microhabitats locally in milliseconds without external spatial API calls at query time.

### Outcome
Running the offline spatial builder for a configured bounding box (starting with the 7-county Twin Cities metro and expandable by tiling to all of Minnesota or any US state) fetches public land-cover, terrain, public-land, and spring feeds using validated HTTPS bbox-keyed caches, outputs ontology-validated public-access site and microhabitat edges (excluding private-land candidates), and builds a compact SQLite table keyed by H3 resolution 8 cell ID. At query time, resolving any coordinate inside the pack reads the center hex and its 6 immediate neighbors (~1.5 km radius) locally with zero network requests and degrades gracefully to county-level habitat priors outside the pack.

### Scope
- Build `src/birdspotter_guide/spatial/`:
  - Tiled offline regional fetcher (~40-50 km bbox chunks) reusing the HTTPS-validated, bbox-keyed caching rules and EPSG:5070 Albers math from `~/vscode/birdspotter-microhabitats` (`public_sources.py`, `geo.py`, `fetchers.py`) for MRLC Annual NLCD 30m, USGS 3DEP terrain, OSM public parks/WMAs/SNAs/cemeteries, and regional optional feeds (such as MN DNR springs inside MN).
  - Public-site generator emitting `PublicSite` nodes (`public_park_or_trail`, `public_cemetery`, `public_wma_sna`, `roadside_check`) and `HAS_MICROHABITAT` edges; explicitly excluding `private_outreach_candidate`.
  - H3 resolution 8 (~0.74 km^2) pixel aggregator writing `h3_microhabitats(h3_index TEXT PRIMARY KEY, region_code TEXT, county TEXT, conifer_mixed_pct REAL, deciduous_pct REAL, woody_wetland_pct REAL, emergent_wetland_pct REAL, open_grass_ag_pct REAL, open_water_pct REAL, developed_pct REAL, has_spring INTEGER, has_south_bluff INTEGER, public_park_overlap INTEGER)` into SQLite (~10,500 rows / <1 MB for Twin Cities metro; ~305,000 rows / ~20-25 MB for all of Minnesota).
  - Read-only local resolver `resolve_surrounding_microhabitats(lat, lon)` querying `center = h3.latlng_to_cell(lat, lon, 8)` plus `h3.grid_disk(center, 1)` (weighted center + 6 neighbors) with zero network calls and county fallback.
- Offline synthetic fixtures for unit tests.

### Non-goals
- Live 30m raster fetching or processing at query time.
- Committing raw GeoTIFFs or full statewide spatial packs to git.

### Constraints
- Zero `private_outreach_candidate` spots in public outputs (`~/vscode/birdspotter-microhabitats/AGENTS.md`).
- All public GIS fetchers must validate `https://` URLs and key caches by bounding box (`~/vscode/birdspotter-microhabitats/AGENTS.md`).
- Query-time `resolve_surrounding_microhabitats` must perform zero outbound network calls (Spec 03).

### Decisions
- **H3 resolution 8 in SQLite with center + 1-ring weighted lookup:** Captures both immediate neighborhood (~500 m) and surrounding commuting landscape (~1.5 km) in a single <1 ms primary-key lookup while keeping Twin Cities under 1 MB and statewide Minnesota around 20-25 MB. Source: user agreement.
- **Region-agnostic pack interface (`region_code` + optional state GIS hook):** Allows the Spec 10 `adapt-region` skill to build H3 spatial packs for any CONUS state using the same schema without Minnesota-specific code changes.

---

## Spec 06: Semantic Layer - Extrapolated Species Finder (Use Case 1)

### Problem
Existing tools either search journal text (`loon-graphrag`) or score winter-only CBC targets inside one count circle (`birdspotter-microhabitats`). Neither answers year-round extrapolated field questions such as "Where should I look for Northern Saw-whet Owls near me right now?" with transparent four-layer explanations, live weather context, and sensitive-species disclosure rules.

### Goal
Provide a stateless, deterministic semantic query engine that takes a bird name (current or historical), a location, and a date, and returns ranked, public-access habitat recommendations with plain-language explanations, map geometry, and an auditable four-layer trace.

### Outcome
Calling the species-finder service resolves the bird through the canonical taxonomy layer, evaluates Minnesota North/South seasonal timing and county status, fetches coarse-location weather (with offline fallback), matches ontology habitat and weather rules against local public sites and surrounding H3 microhabitats, applies sensitive-species coarsening and private-land exclusion, and returns a JSON-serializable response containing ranked candidates, GeoJSON features, and a structured `LayerTrace` showing every taxonomy lookup, ontology rule, graph edge, and semantic metric used.

### Scope
- Build `src/birdspotter_guide/semantic/species_finder.py`, `weather.py`, and `trace.py`:
  - Strictly stateless, JSON-serializable request/response models (ready for CLI, MCP, and Spec 09 HTTP API with zero transport coupling).
  - Injectable Open-Meteo weather client receiving only Spec 03 H3 resolution 7 coarsened coordinates, plus deterministic offline seasonal fallback.
  - Governed semantic metrics: `seasonal_expectation`, `habitat_fit`, `weather_modifier` (applied ONLY when an explicit cited ontology weather rule matches; otherwise weather is returned as context only), and `historical_precedent` (MOU summary + Spec 03-filtered >2-year seasonal report citations).
  - GeoJSON emitter respecting Spec 03 `DisclosureCeiling` (`public_point` / `public_park_unit` vs. `county_and_habitat_only`).
  - `LayerTrace` detailing `taxonomy`, `ontology`, `knowledge_graph`, and `semantic_layer` steps in both technical and plain-language summaries.
- Golden tests covering Northern Saw-whet Owl across October, January, and July (verifying sensitive-species coarsening), Canada Jay queried as "Gray Jay", and an out-of-season species.

### Non-goals
- Calling an LLM inside the semantic layer.
- Handling eBird API keys on the server (eBird nearby sightings stay client-side BYOK in Spec 09, or optional local CLI flag).

### Constraints
- Must enforce Spec 03 outbound disclosure ceiling and private-land exclusion across both structured JSON and GeoJSON outputs.
- Must cite only public (>2-year-old) seasonal report records and zero observer IDs.

### Decisions
- **Apply weather score modifiers only where an explicit cited ontology rule exists:** Avoids fabricated precision. Source: [docs/reframe.md](reframe.md).
- **Tiered ecological coverage:** Full taxonomic + MOU seasonal/regional coverage for all Minnesota species, plus curated microhabitat/weather rules for an initial pilot guild (Minnesota owls and representative seasonal targets), with explicit provenance status reported in `LayerTrace`. Source: [docs/reframe.md](reframe.md).

---

## Spec 07: Semantic Layer - Yard and Feeder Visitor Predictor (Use Case 2)

### Problem
No existing tool predicts which birds are likely to visit a backyard on a specific date by combining surrounding landscape microhabitats, in-yard cover, specific feeder mechanisms and food types, heated or moving water features, seasonal timing, and weather while protecting the user's home address.

### Goal
Provide a stateless, deterministic semantic query engine that predicts likely, possible, and bonus backyard visitors for any date based on location, surrounding microhabitats, optional in-yard cover, feeders, water features, and weather, with clear explanations and counterfactual suggestions for what adding a feature could attract.

### Outcome
Calling the yard-visitor predictor with a date, location, feeder list, water-feature list, and optional in-yard cover tags resolves surrounding landscape microhabitats locally from the H3 pack without external GIS calls, gates candidates by regional seasonal presence for that date, evaluates orthogonal feeder, food, water, cover, and weather-interaction rules (such as a heated birdbath during freezing temperatures or nectar/jelly in May), and returns tiered species predictions, per-species four-layer explanation traces, and actionable "what adding X could attract" suggestions without persisting the user's coordinates or yard setup.

### Scope
- Build `src/birdspotter_guide/semantic/yard_predictor.py` and curated YAML attraction rules (`data/ecology/mn_yard_attractions.yaml`, validated by Spec 02):
  - Strictly stateless, JSON-serializable request/response models accepting ephemeral `YardProfile` (`feeders: list[FeederSetup]`, `water_features: list[WaterFeature]`, `yard_cover: list[YardCoverTag]`) plus `(lat, lon, date)`.
  - Inbound coordinate snapped via Spec 03 before Open-Meteo fetch or logging; local-only H3 resolution 8 center + 1-ring lookup via Spec 05.
  - Five transparent scoring dimensions:
    1. `seasonal_gate`: hard gate from MOU seasonal timing for that county, MN half, and date (prevents impossible out-of-season predictions).
    2. `yard_feature_match`: matches orthogonal `FeederSetup` (mechanism + food) and `WaterFeature` (style + heated/moving/dripper) against ontology rules with seasonal/temperature guards.
    3. `surrounding_landscape_fit`: weights neighborhood species pool from local H3 microhabitats (conifer/deciduous/wetland/water/open edge).
    4. `in_yard_cover_fit`: adjusts stopping probability using optional `YardCoverTag` checkboxes (escape cover, mature trees, brush pile).
    5. `weather_modifier`: explicit, cited temperature/snow modifiers (for example, freezing temp + heated water; heavy snow concentrating ground feeders).
  - Counterfactual engine (`missing_feature_opportunities`) listing seasonal species present in the surrounding habitat that an added feature (such as suet, nyjer, nectar, or a heated birdbath) could unlock.
  - Coverage audit script summarizing provenance tiers and ecology gaps across target Minnesota yard species.
- Golden tests: December freezing + snow with sunflower/suet/heated bath vs. unheated bath, and May migration with nectar/fruit/dripper bath.

### Non-goals
- Persisting user yard profiles server-side.
- Bulk Project FeederWatch CSV ingestion in v1 (compatible as a future offline provenance upgrade).

### Constraints
- Exact home coordinates must never leave the machine for GIS lookups, never be logged, and never be persisted (Spec 03).
- Every attraction rule must declare its provenance tier and seasonal validity (Spec 02).

### Decisions
- **Seed with 50 to 70 common and notable Minnesota yard/feeder/water species first:** Delivers accurate year-round predictions in one cohesive PR with explicit `curated_ecology` provenance. Source: [docs/reframe.md](reframe.md).
- **Separate surrounding landscape (H3) from in-yard cover (`YardCoverTag`):** Keeps neighborhood species pool distinct from immediate yard shelter. Source: user confirmation.

---

## Spec 08: CLI, Read-Only MCP Server, and Public Teaching Fixture Bundle

### Problem
Readers of `lizstanley.com` and local developers need a way to clone `birdspotter-guide`, run both flagship queries offline without private MOU database dumps or server daemons, inspect the four-layer trace directly, and optionally connect an LLM client strictly above the deterministic semantic layer.

### Goal
Expose the semantic layer through a command-line interface and a read-only Model Context Protocol server, paired with a zero-PII public Minnesota pilot fixture bundle so anyone can run, test, and inspect all four layers out of the box.

### Outcome
From a fresh clone, running the test suite and both flagship CLI or MCP queries works offline against the checked-in public Minnesota pilot bundle with zero private files and zero daemons. Passing `--explain-layers` prints a clear four-layer breakdown separating Taxonomy, Ontology, Knowledge Graph, and Semantic Layer outputs, and automated CI checks confirm the public bundle contains zero observer IDs, zero private-land spots, and zero embargoed seasonal report text.

### Scope
- Build `src/birdspotter_guide/cli.py`:
  - `birdspotter-guide find --species <name> --lat <lat> --lon <lon> --date <YYYY-MM-DD> [--radius-km N] [--geojson <path>] [--explain-layers]`
  - `birdspotter-guide yard --lat <lat> --lon <lon> --date <YYYY-MM-DD> --yard-config <yaml/json> [--explain-layers]`
  - `birdspotter-guide inspect-taxon <name>`
  - `birdspotter-guide build-kg ...` and `birdspotter-guide build-spatial ...`
- Build `src/birdspotter_guide/mcp_server.py` (read-only stdio MCP server matching `~/vscode/birdspotter-microhabitats/src/birdspotter_microhabitats/mcp_server.py` conventions):
  - Tools: `resolve_bird_taxon`, `find_species_near_me`, `predict_yard_visitors`, `explain_layer_architecture`.
  - No raw SQL/graph tools exposed; LLMs strictly consume the governed Semantic Layer.
- Checked-in public Minnesota pilot fixture bundle (`fixtures/mn_pilot/`) using strictly public/curated data (AOS NACC subset, public county metadata, curated ecology/yard rules, public Twin Cities H3 sample, and public >2-year cited snippets) with CI leak checks.

### Non-goals
- Web frontend or HTTP hosting (covered in Spec 09).
- Committing private MOU exports.

### Constraints
- Zero raw MOU files, zero private reference exports, zero raw Audubon CBC CSVs, zero `private_outreach_candidate` spots, and zero <2-year *The Loon* text in the repo or public fixture bundle.

### Decisions
- **Expose MCP strictly over the Semantic Layer:** Demonstrates that an LLM is a natural-language client *above* the deterministic Semantic Layer, not a replacement for it. Source: [docs/reframe.md](reframe.md).

---

## Spec 09: Thin Stateless HTTP API, Birdspotter-Styled PWA, and Optional BYOK eBird Sightings

### Problem
The CLI and MCP server serve developers and AI tools, but birders and non-technical blog readers need a mobile-friendly web app they can open on a phone or desktop, install as a PWA, explore on a map matching `birdspotter` and `cbc-scout`, save their own yard setup locally on their device, and optionally layer recent nearby eBird sightings using their own eBird API key without downloading bulk backend databases.

### Goal
Serve the deterministic semantic layer behind a thin read-only web API and provide a mobile-first Progressive Web App with the same visual design language and map-and-list ergonomics as `birdspotter` and `cbc-scout`, including optional bring-your-own-key nearby eBird sightings.

### Outcome
A user opens the PWA on a phone or desktop, searches where to look for a species near their location or enters their yard's feeders, water features, and cover (saved only in their browser's local storage), and sees ranked recommendations, an interactive OpenFreeMap street map, plain-language and technical layer explanations, and directions links. Without an eBird API key, every core feature works; when the user enters their own eBird API key (stored only in browser `localStorage` and sent directly from the browser to eBird with 6-hour observation caching and `eBird.org` attribution), recent nearby sightings appear as an optional map and list layer alongside the habitat guide.

### Scope
- **Thin read-only HTTP API (`src/birdspotter_guide/api.py`, FastAPI):**
  - Stateless endpoints mounting the read-only SQLite artifacts server-side (Option 1: no bulk SQLite download shipped to browsers):
    - `GET /api/v1/health`
    - `GET /api/v1/taxon/resolve?q=<name>`
    - `POST /api/v1/find` (Species Finder request -> JSON + GeoJSON + `LayerTrace`)
    - `POST /api/v1/yard` (ephemeral `YardProfile` + lat/lon/date -> JSON + `LayerTrace`; never logs exact coordinates or persists profiles)
  - Strict CORS allowlist (matching `~/vscode/birdspotter/DESIGN.md` conventions for `https://lizstanley.com` and local dev origins) and request-rate/input validation.
- **PWA Frontend (`web/`, React 19 + TypeScript + Vite + MapLibre GL + OpenFreeMap):**
  - Visual look and feel aligned directly with `~/vscode/birdspotter` (`apps/birdspotter/src/birdspotter.css` and `apps/cbc-scout/src/scout.css`):
    - Shared `--birding-*` design tokens (`color-scheme: light dark`, `system-ui, -apple-system, sans-serif`, `100dvh` safe-area layout, MapLibre + OpenFreeMap street map, no Esri imagery), with a distinct nature accent bar color verified by automated WCAG contrast tests (mirroring `birdspotterColors.test.ts`).
    - Split map + expandable list with up/down toggle arrows, "Search here" pill + crosshair + place chip, and Apple Maps (iOS) / Google Maps (elsewhere) directions links.
    - Two main tabs: **Find a Bird** (UC1: species search with historical-name resolution, date, map + habitat/county guidance + sensitive-species notice) and **My Yard** (UC2: device-local `YardProfile` form for feeders, water features, and optional cover tags + today's/any-date visitor predictions + "what adding X could attract").
    - Collapsible **How this answer was built** drawer showing the 4-layer `LayerTrace` with a toggle between **Plain English** (for non-technical readers) and **Engineering Trace** (taxon IDs, ontology rules, KG provenance, metrics).
  - **Optional BYOK eBird nearby sightings (client-side only):**
    - Uses `localStorage` key storage matching `birdspotter` / `cbc-scout` (sent only from browser to `api.ebird.org`, never to the `birdspotter-guide` API; validates key characters with `new Headers` before saving).
    - Validates payloads against `@lizmstanley/birding-schema` (`EbirdObservation` / `EbirdHotspot`).
    - Caches observations in browser `localStorage` for at most 6 hours and hotspots for 1 day, matching `~/vscode/birdspotter/DESIGN.md`.
    - Credits `eBird.org` with a clickable link everywhere eBird data is displayed; uses the same green hotspot / blue sighting / amber notable map dot convention as `birdspotter`.
  - Lightweight custom service worker (following `birdspotter`'s no-Workbox pattern: caches app shell and hashed assets under a `birdspotter-guide-` cache prefix, passes API/eBird/map traffic cleanly, never touches sibling app caches).

### Non-goals
- Shipping MOU SQLite databases to browsers or building offline browser SQLite-WASM.
- User accounts, server-side profiles, or commercial features.
- Recording checklists or CBC effort (those belong to eBird and `cbc-scout`).

### Constraints
- eBird API Terms of Use: non-commercial only, BYOK (never share a personal API key with third parties), 1 to 6 hour max cache for observations, mandatory `eBird.org` attribution and link (`~/vscode/eBird API Terms of Use 122026.txt`, `~/vscode/birdspotter/DESIGN.md`).
- OpenFreeMap street tiles only; no Esri World Imagery (`~/vscode/birdspotter/README.md`).
- No bulk MOU data download to browsers (user decision: Option 1).
- Zero logging or persistence of exact user home coordinates or `YardProfile` on the server (Spec 03).

### Decisions
- **Keep eBird requests strictly browser-to-eBird (BYOK) rather than proxying through the Python API:** Complies cleanly with eBird's non-sharing key rule, avoids server quota limits, and reuses the exact mental model and `localStorage` behavior users already know from `birdspotter` and `cbc-scout`. Source: `~/vscode/birdspotter/DESIGN.md` and `~/vscode/eBird API Terms of Use 122026.txt`.
- **Distinct nature accent color on shared `--birding-*` tokens:** Keeps visual family unity with `birdspotter` (`#4d7c0f` olive) and `cbc-scout` (`#15803d` forest green) while letting users tell installed home-screen apps apart immediately (assumption: exact hex picked during PR-09 and pinned by a contrast test like `birdspotterColors.test.ts`).

---

## Spec 10: Cross-Tool `adapt-region` Skill and `liz-factory` Audits

### Problem
`birdspotter-guide` starts with Minnesota as its first configured region, but birders and engineers in other states or provinces will want to build local spatial packs, regional seasonality/status inputs, local habitat feeds, and regional ecology rules for their own area without reverse-engineering the codebase or burning excessive agent tokens on raw GIS/CSV inspection.

### Goal
Provide a concise, cross-tool AI agent skill and local validation script so contributors can adapt `birdspotter-guide` to any new state or region safely and cheaply, and audit both the skill and repository agent instructions against `liz-factory` efficiency and layout standards.

### Outcome
A contributor opens `birdspotter-guide` in Claude Code, Codex, Cursor, Copilot, or Gemini CLI and runs the `adapt-region` skill to configure a new state or region (for example, Wisconsin or Oregon): a local standard-library validation script checks bounding boxes, H3 spatial packs, local seasonal/status tables, ecology rule coverage, and privacy/leakage invariants in one structured JSON summary, while the skill guides bounded discovery of open-licensed state GIS feeds and regional ecology gaps. Both the new skill and the root instruction files pass `liz-factory:review-skill-efficiency` and `liz-factory:agent-instructions` audit checks with zero blocking findings.

### Scope
- Author `.agents/skills/adapt-region/SKILL.md` (following the pattern in `~/vscode/birdspotter-microhabitats/.agents/skills/adapt-region/SKILL.md` and engineered from day one against `~/vscode/liz-factory/skills/review-skill-efficiency/SKILL.md`):
  - Short frontmatter `description` (loaded in every session).
  - Stable instructions first, user-specific region parameters last (prompt-cache friendly).
  - Zero rationale/history essays or duplicated `AGENTS.md` rules.
  - Bounded steps: confirm scope (state/region, bbox, optional local status/seasonality files, local sensitive-species additions) -> discover up to 3 open-licensed state/county HTTPS GIS feeds beyond CONUS NLCD/3DEP/OSM/Open-Meteo -> run offline spatial/KG build -> verify outputs via script.
- Build `.agents/skills/adapt-region/scripts/validate_region.py` (Python stdlib only; "code decides, model judges"):
  - Validates region TOML/YAML config, verifies local private data folders are gitignored, checks H3 pack row counts and coverage, audits ontology validation and ecology rule coverage for the region's common yard/target species, and asserts zero PII, zero `private_outreach_candidate` leaks, and zero sensitive-species point pins.
  - Emits one compact JSON report so the agent never reads large raw CSVs, GeoJSONs, or SQLite dumps into context.
- Run and record two `liz-factory` audits before merging PR-10:
  - `liz-factory:review-skill-efficiency` against `.agents/skills/adapt-region/SKILL.md` and `scripts/validate_region.py` (cutting any redundant context, repeated reads, or unbounded loops).
  - `liz-factory:agent-instructions` audit mode against root `AGENTS.md`, `CLAUDE.md`, and `.gemini/settings.json` (confirming <=200 lines / <=16 KiB, section order, verified commands, and zero drift).

### Non-goals
- Scraping paywalled or member-only state ornithological databases.
- Automatically downloading commercial or restricted GIS layers.

### Constraints
- Must pass `~/vscode/liz-factory/skills/agent-instructions/SKILL.md` audit rules (<=200 lines / 16 KiB root `AGENTS.md`, bare `@AGENTS.md` on line 1 of `CLAUDE.md`, valid `.gemini/settings.json`).
- Must pass `~/vscode/liz-factory/skills/review-skill-efficiency/SKILL.md` review criteria (short description, script-driven mechanical checks, bounded loops, no duplicated rules).
- Must enforce Spec 03 privacy and sensitive-species invariants for every adapted region.

### Decisions
- **Bundle a stdlib-only `validate_region.py` script inside `.agents/skills/adapt-region/scripts/`:** Mirrors `birdspotter-microhabitats`'s `check_inputs.py` and directly satisfies `review-skill-efficiency` Rule 3 ("Model work a script can do: fetching, filtering, counting, parsing, formatting, and gates"). Source: `~/vscode/liz-factory/skills/review-skill-efficiency/SKILL.md` and `~/vscode/birdspotter-microhabitats/.agents/skills/adapt-region/SKILL.md`.

---

## Spec 11: Dual-Audience Teaching Docs and `lizstanley.com` Blog Companion Artifacts

### Problem
Technical posts about taxonomy, ontology, knowledge graphs, and semantic layers either stay too abstract for non-technical readers (birders, product leaders, managers) or stay too superficial for Staff Engineers evaluating real architecture tradeoffs.

### Goal
Produce clear, runnable companion explanations, architecture diagrams, and walkthrough examples inside `birdspotter-guide` that power a `lizstanley.com` blog series understandable to non-technical readers while remaining rigorous enough to demonstrate Staff Engineering judgment.

### Outcome
The repository includes a concise conceptual walkthrough and verified runnable examples for both flagship queries (Northern Saw-whet Owl near Bloomington in mid-October, and a Twin Cities backyard feeder + heated birdbath setup in December vs. May) that map directly to the two-part `lizstanley.com` blog series outline in [docs/blog-series-outline.md](blog-series-outline.md). Non-technical readers can follow the four layers using everyday birding examples and plain-language `LayerTrace` outputs, while engineers can inspect exact schemas, SQLite tables, privacy tests, and architectural tradeoff notes.

### Scope
- Add `docs/concepts-guide.md` (plain-language + engineering side-by-side reference for Taxonomy, Ontology, Knowledge Graph, and Semantic Layer using verified outputs from `fixtures/mn_pilot/`).
- Add Mermaid architecture and data-flow diagrams showing the build-time privacy airgap, the four layers, and where an LLM (MCP) and optional BYOK eBird sit relative to the deterministic Semantic Layer.
- Add reproducible command/output snippets verified by a CI doc-smoke check so blog code examples never drift from the working repo.
- Maintain [docs/blog-series-outline.md](blog-series-outline.md) covering the dual-audience narrative structure for `lizstanley.com`.

### Non-goals
- Writing final published prose for `lizstanley.com` inside the code repository (the repo holds verified technical companion docs, diagrams, and runnable examples).

### Constraints
- Follow workspace writing rules: no em dashes or en dashes, plain active voice, name a concept in everyday words before introducing technical jargon.
- All example outputs must come strictly from the zero-PII public fixture bundle or verified public outputs (never raw MOU dumps or member-only *The Loon* seasons).

### Decisions
- **Split the `lizstanley.com` blog coverage into a 2-part (optionally 3-part) series rather than one monolithic post:** Part 1 teaches the four concepts for both technical and non-technical readers using birds and clean diagrams; Part 2 walks through the Staff Engineering architecture, tradeoffs, symmetric privacy boundaries, H3 microhabitats, and PWA/MCP design. Source: [docs/blog-series-outline.md](blog-series-outline.md).
