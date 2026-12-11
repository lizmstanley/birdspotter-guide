"""Immutable data types and typed exceptions for the taxonomy layer."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

VALID_ANCESTOR_RANKS: frozenset[str] = frozenset({"order", "family", "subfamily", "genus"})


class ResolutionKind(StrEnum):
    """How an input bird name matched one or more canonical taxa."""

    CURRENT = "current"
    SPELLING_VARIANT = "spelling_variant"
    RENAMED = "renamed"
    LUMPED = "lumped"
    SPLIT = "split"


class TaxonomyError(ValueError):
    """Base error for taxonomy loading and lookup failures."""


class TaxonCsvError(TaxonomyError):
    """Raised when an AOS NACC checklist CSV fails schema or row validation."""

    def __init__(self, path: Path, detail: str, line_number: int | None = None) -> None:
        location = f"{path.name}:{line_number}" if line_number is not None else path.name
        super().__init__(f"taxonomy: {location}: {detail}")
        self.path = path
        self.detail = detail
        self.line_number = line_number


class SynonymRuleError(TaxonomyError):
    """Raised when a curated synonym rule file contains an invalid entry."""

    def __init__(self, path: Path, line_number: int, detail: str) -> None:
        super().__init__(f"taxonomy: {path.name}:{line_number}: {detail}")
        self.path = path
        self.line_number = line_number
        self.detail = detail


class InvalidRankError(TaxonomyError):
    """Raised when a caller requests descendants for an unsupported taxonomic rank."""

    def __init__(self, rank: str) -> None:
        allowed = ", ".join(sorted(VALID_ANCESTOR_RANKS))
        super().__init__(f"taxonomy: unsupported rank {rank!r}; expected one of {allowed}")
        self.rank = rank


@dataclass(frozen=True)
class Taxon:
    """Canonical species record keyed by stable AOS NACC integer identifier."""

    taxon_id: int
    common_name: str
    scientific_name: str
    order: str
    family: str
    subfamily: str | None
    genus: str
    rank: str
    annotation: str = ""
    status_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SynonymRule:
    """Directional mapping from a historical or regional name to one or more current names."""

    historical_name: str
    target_names: tuple[str, ...]
    kind: ResolutionKind
    note: str | None = None


@dataclass(frozen=True)
class SynonymGroup:
    """Unoriented comma-separated synonym group (Solr format)."""

    names: tuple[str, ...]


SynonymEntry = SynonymRule | SynonymGroup


@dataclass(frozen=True)
class MouCrosswalkRow:
    """Optional regional crosswalk row from MOU bird status metadata."""

    species: str
    previous_species: str = ""
    base_species: str = ""


@dataclass(frozen=True)
class TaxonResolution:
    """Result of resolving a current, variant, or historical bird name."""

    query: str
    normalized_query: str
    kind: ResolutionKind
    taxa: tuple[Taxon, ...]
    matched_name: str
    note: str | None = None
