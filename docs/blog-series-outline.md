# lizstanley.com Blog Series Outline: Taxonomy, Ontology, Knowledge Graph, and Semantic Layer (Explained with Birds)

## Audience Strategy: Both Non-Technical and Technical Readers

Most posts on these four terms fail one of two audiences: they either bury non-technical readers in RDF/OWL/SQL jargon, or they hand-wave past real engineering tradeoffs and lose Staff Engineers.

To serve both cleanly in the same series:
- **Lead every concept with an everyday birding question and a plain-English analogy** before naming the technical term (following Simplified Technical English: short sentences, active voice, one word for one thing).
- **Use two recurring, concrete Minnesota stories** anyone can picture immediately:
  1. "Where should I look for Northern Saw-whet Owls near me in October?" (habitat extrapolation + wildlife ethics/privacy).
  2. "What birds might visit my backyard feeders and heated birdbath on December 19 vs. May 15?" (seasonal gating + surrounding landscape vs. yard attractants).
- **Use "Under the hood (for engineers)" callouts or collapsible sections** for schema snippets, SQLite/H3 design choices, and Staff-level tradeoff discussions, so non-technical readers keep full narrative flow while engineers get concrete proof in `birdspotter-guide`.

---

## Part 1: Four Words Everyone Mixes Up, Explained with Birds

**Target readers:** Birders, product managers, engineering leaders, data practitioners, and software engineers.
**Core promise:** By the end of this post, you will never confuse a taxonomy, an ontology, a knowledge graph, and a semantic layer again.

### Sections
1. **Why these four terms get tangled up**
   - In tech meetings and AI pitches, people swap them freely ("we need an ontology", "let's build a knowledge graph", "put a semantic layer on it").
   - Plain-English cheat sheet up front:
     - **Taxonomy** = the filing cabinet of names and family trees (what *is* this thing, and what did it used to be called?).
     - **Ontology** = the rulebook of how the world fits together (what kinds of things exist, how they can connect, and what rules are allowed?).
     - **Knowledge Graph** = the actual connected map of real-world facts built using that rulebook (specific birds, counties, parks, habitats, and historical records wired together with sources).
     - **Semantic Layer** = the translator and guardrail at the front desk (turns human questions like "near me", "in season", or "at my heated birdbath" into consistent answers, enforces privacy/ethics rules, and explains *why*).
2. **Walkthrough 1: "Where should I look for Northern Saw-whet Owls near me?"**
   - Show the exact 4-step trace using `birdspotter-guide`:
     - **Taxonomy:** Resolves "Saw-whet Owl" -> `Northern Saw-whet Owl` (AOS NACC stable ID, family `Strigidae`, order `Strigiformes`). Also show a real taxonomic headache: "Gray Jay" -> `Canada Jay`, or "Traill's Flycatcher" splitting into `Alder` and `Willow Flycatcher`.
     - **Ontology:** Defines `Species` -> `PREFERS_MICROHABITAT` -> `Microhabitat` (dense conifers), `Species` -> `SUBJECT_TO_DISCLOSURE_POLICY` -> `county_and_habitat_only` (owl roost protection), and `Species` -> `RESPONDS_TO_WEATHER` (October northwest migration winds).
     - **Knowledge Graph:** Connects Northern Saw-whet Owl to Minnesota seasonal migration windows, county occurrence history, conifer microhabitats, and public >2-year-old historical report citations (each edge stamped with where the fact came from).
     - **Semantic Layer:** Combines today's date, coarse weather, and your area, enforces the owl-protection rule (never pinpointing a sensitive roost tree, returning broad public habitat guidance instead), and explains *why* those habitats fit.
3. **Walkthrough 2: "What birds might visit my feeders and birdbath today?"**
   - Show why the same four layers handle a totally different question cleanly:
     - **Surrounding landscape vs. your yard:** A satellite map sees woods and wetlands half a mile away (who lives in your neighborhood); only you know you have a heated birdbath, a suet cage, and three spruce trees in your yard (who stops in for lunch).
     - Compare December 19 (18 F, snow, heated birdbath vs. unheated birdbath) with May 15 (nectar port + orange halves + dripper).
4. **The "So What?" summary table (when you actually need each layer)**
   - Plain-language row + engineering row comparing Taxonomy, Ontology, Knowledge Graph, Semantic Layer, and where an LLM actually sits (above the Semantic Layer as a conversational interface, never inventing facts underneath it).

---

## Part 2: Building `birdspotter-guide` (Staff Engineering Architecture and Tradeoffs)

**Target readers:** Senior/Staff/Principal Engineers, data/AI architects, and curious technical builders (with plain intros to each section so non-technical readers can still follow the "why").
**Core promise:** How to build all four layers for real without drowning in Neo4j daemons, RDF tooling, or "YAML + SQLite theater."

### Sections
1. **The architecture trap: mistaking a database product for a knowledge graph**
   - Why we evaluated four real frames (Unified Neo4j, Embedded 4-Layer Local Stack, W3C SKOS/SHACL/Oxigraph + DuckDB, and Federated Gateway over `loon-graphrag` + `birdspotter-microhabitats`) and why Option B won.
   - How to avoid "YAML + SQLite theater": making LinkML mechanically validate the KG at build time, driving scoring/policy directly from ontology rules, and emitting an auditable `LayerTrace` on every query.
2. **Real messy data vs. toy blog datasets**
   - Taxonomic drift across 95+ years of Minnesota ornithology (AOS NACC stable IDs + historical crosswalks + splits/lumps).
   - Observer bias and sparse data (why raw sighting counts fail for cryptic nocturnal owls, and why pre-aggregated MOU summary tables beat ingesting 55M raw rows in v1).
   - Explicit provenance tiers (`mou_summary`, `loon_public_gt2yr`, `microhabitat_gis`, `curated_ecology`) so readers and users always know what is empirical vs. curated.
3. **Symmetric privacy and ethics as a first-class architectural boundary**
   - **Build-time airgap:** Stripping observer PII (`user_id`), private-land outreach parcels, and member-only recent journal seasons before the runtime SQLite file is even created.
   - **Outbound privacy (for birds):** Why `deferred_days` alone is not enough for roost-sensitive owls, and how the ontology + semantic layer enforce `county_and_habitat_only` across coordinates, GeoJSON, and historical prose excerpts.
   - **Inbound privacy (for humans):** H3 resolution 8 local-only surrounding microhabitat lookup (<1 ms, zero external GIS calls, ~1 MB for Twin Cities, ~20-25 MB statewide) + snapping to H3 resolution 7 before Open-Meteo weather calls + zero server-side persistence of `YardProfile`.
4. **Shipping it to real users: PWA + thin stateless API + BYOK eBird + MCP**
   - Why Option 1 (static PWA matching `birdspotter`/`cbc-scout` + thin read-only server API) respects MOU data boundaries while keeping costs near zero.
   - How Bring-Your-Own-Key eBird nearby sightings work browser-to-eBird with 6-hour caching and `birding-schema` validation.
   - Keeping LLMs strictly *above* the Semantic Layer via read-only stdio MCP.
   - Letting anyone adapt `birdspotter-guide` to their own state using a token-efficient `adapt-region` skill (`validate_region.py` + `liz-factory` discipline).

---

## Optional Part 3 (Follow-On): Evaluating and Adapting a Semantic Birding System

- Measuring quality against held-out golden scenarios (seasonal gating, historical name resolution, owl redaction red-team tests, yard counterfactuals).
- Adapting to a second state end-to-end with `adapt-region` and reporting real token/cost benchmarks from `review-skill-efficiency`.
