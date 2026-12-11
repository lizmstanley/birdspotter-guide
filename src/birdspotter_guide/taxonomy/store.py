"""Loaders and read-only lookup index for the canonical taxonomy layer."""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from birdspotter_guide.taxonomy.models import (
    VALID_ANCESTOR_RANKS,
    InvalidRankError,
    MouCrosswalkRow,
    ResolutionKind,
    SynonymEntry,
    SynonymGroup,
    SynonymRule,
    SynonymRuleError,
    Taxon,
    TaxonCsvError,
    TaxonResolution,
)
from birdspotter_guide.taxonomy.normalize import normalize_name

REQUIRED_NACC_COLUMNS: frozenset[str] = frozenset(
    {"id", "rank", "common_name", "order", "family", "subfamily", "genus", "species"}
)

STATUS_COLUMNS: tuple[tuple[str, str], ...] = (
    ("status_accidental", "accidental"),
    ("status_hawaiian", "hawaiian"),
    ("status_introduced", "introduced"),
    ("status_nonbreeding", "nonbreeding"),
    ("status_extinct", "extinct"),
    ("status_misplaced", "misplaced"),
)

_EXPLICIT_KINDS: Mapping[str, ResolutionKind] = {
    "renamed": ResolutionKind.RENAMED,
    "lumped": ResolutionKind.LUMPED,
    "split": ResolutionKind.SPLIT,
    "spelling_variant": ResolutionKind.SPELLING_VARIANT,
}


def load_nacc_csv(path: Path) -> tuple[Taxon, ...]:
    """Load canonical taxa from an AOS NACC species checklist CSV.

    @param path: path to the AOS NACC CSV file.
    @returns tuple of immutable Taxon records in checklist order.
    @raises TaxonCsvError: when required columns, integer IDs, or names are missing or duplicated.
    """
    if not path.exists():
        raise TaxonCsvError(path, "file does not exist")

    taxa: list[Taxon] = []
    seen_ids: set[int] = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = set(reader.fieldnames or ())
        missing = sorted(REQUIRED_NACC_COLUMNS - headers)
        if missing:
            raise TaxonCsvError(path, f"missing required columns: {', '.join(missing)}")

        for row_idx, row in enumerate(reader, start=2):
            taxon = _parse_nacc_row(path, row_idx, row)
            if taxon.taxon_id in seen_ids:
                raise TaxonCsvError(path, f"duplicate taxon_id {taxon.taxon_id}", row_idx)
            seen_ids.add(taxon.taxon_id)
            taxa.append(taxon)

    if not taxa:
        raise TaxonCsvError(path, "checklist contains no species rows")
    return tuple(taxa)


def _parse_nacc_row(path: Path, line_number: int, row: Mapping[str, str | None]) -> Taxon:
    raw_id = (row.get("id") or "").strip()
    try:
        taxon_id = int(raw_id)
    except ValueError as err:
        raise TaxonCsvError(path, f"invalid integer id {raw_id!r}", line_number) from err
    if taxon_id <= 0:
        raise TaxonCsvError(path, f"taxon_id must be positive, got {taxon_id}", line_number)

    common_name = (row.get("common_name") or "").strip()
    scientific_name = (row.get("species") or "").strip()
    order = (row.get("order") or "").strip()
    family = (row.get("family") or "").strip()
    genus = (row.get("genus") or "").strip()
    rank = (row.get("rank") or "").strip()
    if not all((common_name, scientific_name, order, family, genus, rank)):
        raise TaxonCsvError(path, "missing required taxonomic field value", line_number)

    subfamily_raw = (row.get("subfamily") or "").strip()
    annotation = (row.get("annotation") or "").strip()
    flags = tuple(label for col, label in STATUS_COLUMNS if (row.get(col) or "").strip())

    return Taxon(
        taxon_id=taxon_id,
        common_name=common_name,
        scientific_name=scientific_name,
        order=order,
        family=family,
        subfamily=subfamily_raw or None,
        genus=genus,
        rank=rank,
        annotation=annotation,
        status_flags=flags,
    )


def load_historical_synonyms(path: Path) -> tuple[SynonymEntry, ...]:
    """Load curated historical synonym rules from a text file.

    Supports both typed directional rules (`renamed: Old Name -> New Name`,
    `lumped: Old Name -> New Name`, `split: Old Name -> New A | New B`) and
    unoriented comma-separated Solr-style synonym groups (`Name A, Name B`).

    @param path: path to the synonym rules text file.
    @returns tuple of SynonymRule and SynonymGroup records.
    @raises SynonymRuleError: when a non-comment line is malformed.
    """
    if not path.exists():
        raise SynonymRuleError(path, 0, "file does not exist")

    rules: list[SynonymEntry] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            rules.extend(_parse_synonym_line(path, line_number, line))
    return tuple(rules)


def _parse_synonym_line(path: Path, line_number: int, line: str) -> list[SynonymEntry]:
    if "->" in line:
        return list(_parse_typed_synonym_line(path, line_number, line))
    parts = tuple(part.strip() for part in line.split(",") if part.strip())
    if len(parts) < 2:
        raise SynonymRuleError(path, line_number, "expected at least two comma-separated names")
    return [SynonymGroup(names=parts)]


def _parse_typed_synonym_line(path: Path, line_number: int, line: str) -> list[SynonymRule]:
    if ":" not in line:
        raise SynonymRuleError(path, line_number, "typed rule must begin with '<kind>:'")
    prefix, body = line.split(":", 1)
    kind = _EXPLICIT_KINDS.get(prefix.strip().casefold())
    if kind is None:
        raise SynonymRuleError(path, line_number, f"unknown rule kind {prefix.strip()!r}")

    lhs, rhs = body.split("->", 1)
    note: str | None = None
    if "#" in rhs:
        rhs, raw_note = rhs.split("#", 1)
        note = raw_note.strip() or None

    historical_names = [item.strip() for item in lhs.split(",") if item.strip()]
    target_names = tuple(item.strip() for item in rhs.split("|") if item.strip())
    if not historical_names or not target_names:
        raise SynonymRuleError(path, line_number, "typed rule requires historical and target names")
    if kind is ResolutionKind.SPLIT and len(target_names) < 2:
        raise SynonymRuleError(path, line_number, "split rule requires at least two target names")

    return [
        SynonymRule(
            historical_name=old,
            target_names=target_names,
            kind=kind,
            note=note,
        )
        for old in historical_names
    ]


class TaxonomyIndex:
    """Immutable lookup index over canonical AOS NACC taxa and historical synonyms."""

    def __init__(
        self,
        taxa: Sequence[Taxon],
        synonym_rules: Sequence[SynonymEntry] = (),
        mou_crosswalk: Iterable[MouCrosswalkRow] = (),
    ) -> None:
        self._taxa: tuple[Taxon, ...] = tuple(taxa)
        self._by_id: dict[int, Taxon] = {taxon.taxon_id: taxon for taxon in self._taxa}
        self._exact_common: dict[str, Taxon] = {
            taxon.common_name.casefold(): taxon for taxon in self._taxa
        }
        self._exact_scientific: dict[str, Taxon] = {
            taxon.scientific_name.casefold(): taxon for taxon in self._taxa
        }
        self._norm_common: dict[str, Taxon] = {
            normalize_name(taxon.common_name): taxon for taxon in self._taxa
        }
        self._norm_scientific: dict[str, Taxon] = {
            normalize_name(taxon.scientific_name): taxon for taxon in self._taxa
        }
        self._synonyms: dict[str, tuple[ResolutionKind, tuple[Taxon, ...], str, str | None]] = (
            self._build_synonym_map(synonym_rules, mou_crosswalk)
        )
        self._synonyms_by_taxon_id: dict[int, tuple[str, ...]] = self._build_synonyms_by_taxon_id()
        self._by_rank: dict[str, dict[str, tuple[Taxon, ...]]] = self._build_rank_index()

    @classmethod
    def from_files(
        cls,
        nacc_csv_path: Path,
        synonyms_path: Path | None = None,
        mou_crosswalk: Iterable[MouCrosswalkRow] = (),
    ) -> TaxonomyIndex:
        """Build a TaxonomyIndex from an AOS NACC CSV and optional synonym file.

        @param nacc_csv_path: path to the AOS NACC species CSV.
        @param synonyms_path: optional path to curated historical synonym rules.
        @param mou_crosswalk: optional iterable of MOU crosswalk rows.
        @returns populated immutable TaxonomyIndex.
        """
        taxa = load_nacc_csv(nacc_csv_path)
        rules = load_historical_synonyms(synonyms_path) if synonyms_path is not None else ()
        return cls(taxa=taxa, synonym_rules=rules, mou_crosswalk=mou_crosswalk)

    @property
    def taxa(self) -> tuple[Taxon, ...]:
        """Return all canonical taxa in checklist order."""
        return self._taxa

    def get_taxon(self, taxon_id: int) -> Taxon | None:
        """Return the canonical Taxon for a numeric AOS NACC ID, or None."""
        return self._by_id.get(taxon_id)

    def resolve_name(self, query: str) -> TaxonResolution | None:
        """Resolve a current, scientific, variant, or historical bird name.

        Curated synonyms take priority over English common names so regional
        historical homonyms (such as Minnesota "Common Moorhen" -> Common Gallinule)
        do not collide with Old World species on the checklist. Scientific names
        always resolve directly to their exact taxon.

        @param query: input bird name string.
        @returns TaxonResolution if matched, otherwise None.
        """
        cleaned = query.strip()
        if not cleaned:
            return None

        folded = cleaned.casefold()
        normalized = normalize_name(cleaned)
        if not normalized:
            return None

        if sci := self._exact_scientific.get(folded):
            return TaxonResolution(
                query=query,
                normalized_query=normalized,
                kind=ResolutionKind.CURRENT,
                taxa=(sci,),
                matched_name=sci.scientific_name,
            )

        if syn := self._synonyms.get(normalized):
            kind, taxa, matched_name, note = syn
            return TaxonResolution(
                query=query,
                normalized_query=normalized,
                kind=kind,
                taxa=taxa,
                matched_name=matched_name,
                note=note,
            )

        if current := self._exact_common.get(folded):
            return TaxonResolution(
                query=query,
                normalized_query=normalized,
                kind=ResolutionKind.CURRENT,
                taxa=(current,),
                matched_name=current.common_name,
            )

        if variant := self._norm_common.get(normalized):
            return TaxonResolution(
                query=query,
                normalized_query=normalized,
                kind=ResolutionKind.SPELLING_VARIANT,
                taxa=(variant,),
                matched_name=variant.common_name,
            )

        if sci_variant := self._norm_scientific.get(normalized):
            return TaxonResolution(
                query=query,
                normalized_query=normalized,
                kind=ResolutionKind.SPELLING_VARIANT,
                taxa=(sci_variant,),
                matched_name=sci_variant.scientific_name,
            )

        return None

    def get_ancestors(self, taxon_id: int) -> tuple[tuple[str, str], ...]:
        """Return ordered taxonomic ancestors from genus up to order.

        @param taxon_id: canonical AOS NACC integer ID.
        @returns tuple of (rank, name) pairs, empty when taxon_id is unknown.
        """
        taxon = self._by_id.get(taxon_id)
        if taxon is None:
            return ()
        chain: list[tuple[str, str]] = [("genus", taxon.genus)]
        if taxon.subfamily is not None:
            chain.append(("subfamily", taxon.subfamily))
        chain.append(("family", taxon.family))
        chain.append(("order", taxon.order))
        return tuple(chain)

    def get_descendants(self, rank: str, name: str) -> tuple[Taxon, ...]:
        """Return all canonical taxa belonging to a taxonomic rank and group name.

        @param rank: one of 'order', 'family', 'subfamily', or 'genus'.
        @param name: group name (case-insensitive).
        @returns tuple of matching Taxon records in checklist order.
        @raises InvalidRankError: when rank is not in VALID_ANCESTOR_RANKS.
        """
        rank_key = rank.strip().casefold()
        if rank_key not in VALID_ANCESTOR_RANKS:
            raise InvalidRankError(rank)
        return self._by_rank[rank_key].get(name.strip().casefold(), ())

    def synonyms_for(self, taxon_id: int) -> tuple[str, ...]:
        """Return all historical or regional synonym strings pointing to taxon_id."""
        return self._synonyms_by_taxon_id.get(taxon_id, ())

    def _resolve_target(self, name: str) -> Taxon | None:
        folded = name.strip().casefold()
        return self._exact_common.get(folded) or self._norm_common.get(normalize_name(name))

    def _orient_entry(self, entry: SynonymEntry) -> list[SynonymRule]:
        if isinstance(entry, SynonymRule):
            return [entry]
        # Pick the rightmost current checklist taxon so regional homonyms map to the later name.
        current_matches = [
            taxon for name in entry.names if (taxon := self._resolve_target(name)) is not None
        ]
        if not current_matches:
            return []
        target_name = current_matches[-1].common_name
        target_key = normalize_name(target_name)
        return [
            SynonymRule(
                historical_name=name,
                target_names=(target_name,),
                kind=ResolutionKind.RENAMED,
            )
            for name in entry.names
            if normalize_name(name) != target_key
        ]

    def _build_synonym_map(
        self,
        synonym_entries: Sequence[SynonymEntry],
        mou_crosswalk: Iterable[MouCrosswalkRow],
    ) -> dict[str, tuple[ResolutionKind, tuple[Taxon, ...], str, str | None]]:
        grouped_taxa: dict[str, list[Taxon]] = defaultdict(list)
        grouped_kind: dict[str, ResolutionKind] = {}
        grouped_label: dict[str, str] = {}
        grouped_note: dict[str, str | None] = {}

        oriented_rules: list[SynonymRule] = []
        for entry in synonym_entries:
            oriented_rules.extend(self._orient_entry(entry))
        oriented_rules.extend(self._rules_from_mou(mou_crosswalk))

        for rule in oriented_rules:
            key = normalize_name(rule.historical_name)
            if not key:
                continue
            resolved = [self._resolve_target(name) for name in rule.target_names]
            unique_targets = list(dict.fromkeys(t for t in resolved if t is not None))
            if not unique_targets:
                continue
            if rule.kind is ResolutionKind.SPLIT and (
                any(t is None for t in resolved) or len(unique_targets) < 2
            ):
                continue
            # A curated respelling whose normalized key matches its sole target stays a variant.
            if len(unique_targets) == 1 and normalize_name(unique_targets[0].common_name) == key:
                continue
            existing = grouped_taxa[key]
            for taxon in unique_targets:
                if taxon not in existing:
                    existing.append(taxon)
            grouped_label.setdefault(key, rule.historical_name)
            if rule.note and not grouped_note.get(key):
                grouped_note[key] = rule.note
            grouped_kind[key] = (
                ResolutionKind.SPLIT if len(existing) > 1 else grouped_kind.get(key, rule.kind)
            )

        return {
            key: (grouped_kind[key], tuple(taxa), grouped_label[key], grouped_note.get(key))
            for key, taxa in grouped_taxa.items()
        }

    def _build_synonyms_by_taxon_id(self) -> dict[int, tuple[str, ...]]:
        buckets: dict[int, set[str]] = defaultdict(set)
        for _, taxa, matched_name, _ in self._synonyms.values():
            for taxon in taxa:
                buckets[taxon.taxon_id].add(matched_name)
        return {taxon_id: tuple(sorted(labels)) for taxon_id, labels in buckets.items()}

    def _rules_from_mou(self, rows: Iterable[MouCrosswalkRow]) -> list[SynonymRule]:
        derived: list[SynonymRule] = []
        for row in rows:
            species = row.species.strip()
            previous = row.previous_species.strip()
            base = row.base_species.strip()
            target = base or species
            if not target:
                continue
            if previous and normalize_name(previous) != normalize_name(target):
                derived.append(
                    SynonymRule(
                        historical_name=previous,
                        target_names=(target,),
                        kind=ResolutionKind.RENAMED,
                        note="MOU bird crosswalk",
                    )
                )
            if base and species and normalize_name(species) != normalize_name(base):
                derived.append(
                    SynonymRule(
                        historical_name=species,
                        target_names=(base,),
                        kind=ResolutionKind.LUMPED,
                        note="MOU form crosswalk",
                    )
                )
        return derived

    def _build_rank_index(self) -> dict[str, dict[str, tuple[Taxon, ...]]]:
        buckets: dict[str, dict[str, list[Taxon]]] = {
            rank: defaultdict(list) for rank in VALID_ANCESTOR_RANKS
        }
        for taxon in self._taxa:
            buckets["order"][taxon.order.casefold()].append(taxon)
            buckets["family"][taxon.family.casefold()].append(taxon)
            buckets["genus"][taxon.genus.casefold()].append(taxon)
            if taxon.subfamily is not None:
                buckets["subfamily"][taxon.subfamily.casefold()].append(taxon)
        return {
            rank: {name: tuple(items) for name, items in groups.items()}
            for rank, groups in buckets.items()
        }
