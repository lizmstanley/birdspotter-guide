"""Unit tests for the canonical taxonomy and historical-name resolution layer."""

from __future__ import annotations

from pathlib import Path

import pytest

from birdspotter_guide.taxonomy import (
    InvalidRankError,
    MouCrosswalkRow,
    ResolutionKind,
    SynonymRuleError,
    TaxonCsvError,
    TaxonomyIndex,
    export_skos_jsonld,
    load_historical_synonyms,
    load_nacc_csv,
    normalize_name,
)

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "taxonomy"
PILOT_CSV = FIXTURE_DIR / "nacc_pilot_subset.csv"
PILOT_SYNONYMS = FIXTURE_DIR / "historical_synonyms.txt"


@pytest.fixture
def pilot_index() -> TaxonomyIndex:
    return TaxonomyIndex.from_files(PILOT_CSV, PILOT_SYNONYMS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param("Northern Saw-whet Owl", "northernsawwhetowl", id="hyphens-and-case"),
        pytest.param("Wilson's Snipe", "wilsonssnipe", id="ascii-apostrophe-possessive"),
        pytest.param("Wilson\u2019s Snipe", "wilsonssnipe", id="curly-apostrophe-possessive"),
        pytest.param("Ross's Goose", "rossgoose", id="trailing-s-possessive-with-s"),
        pytest.param("Ross' Goose", "rossgoose", id="trailing-s-possessive-without-s"),
    ],
)
def test_normalize_name_folds_punctuation_and_possessives(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_load_nacc_csv_reads_stable_ids_and_status_flags() -> None:
    taxa = load_nacc_csv(PILOT_CSV)
    assert len(taxa) == 26

    by_id = {taxon.taxon_id: taxon for taxon in taxa}
    nswo = by_id[705]
    assert nswo.common_name == "Northern Saw-whet Owl"
    assert nswo.scientific_name == "Aegolius acadicus"
    assert nswo.order == "Strigiformes"
    assert nswo.family == "Strigidae"
    assert nswo.subfamily is None
    assert nswo.genus == "Aegolius"
    assert nswo.status_flags == ()

    moorhen = by_id[10631]
    assert moorhen.common_name == "Common Moorhen"
    assert moorhen.status_flags == ("accidental",)


@pytest.mark.parametrize(
    ("query", "expected_kind", "expected_ids"),
    [
        pytest.param("Northern Saw-whet Owl", ResolutionKind.CURRENT, (705,), id="exact-common"),
        pytest.param("northern saw-whet owl", ResolutionKind.CURRENT, (705,), id="case-folded"),
        pytest.param("Aegolius acadicus", ResolutionKind.CURRENT, (705,), id="exact-scientific"),
        pytest.param(
            "Northern Saw whet Owl",
            ResolutionKind.SPELLING_VARIANT,
            (705,),
            id="missing-hyphen-variant",
        ),
        pytest.param("Saw-whet Owl", ResolutionKind.RENAMED, (705,), id="short-historical-name"),
        pytest.param("Gray Jay", ResolutionKind.RENAMED, (1978,), id="renamed-canada-jay"),
        pytest.param("Common Redpoll", ResolutionKind.LUMPED, (1857,), id="lumped-redpoll"),
        pytest.param("Hoary Redpoll", ResolutionKind.LUMPED, (1857,), id="lumped-hoary-redpoll"),
        pytest.param(
            "Traill's Flycatcher",
            ResolutionKind.SPLIT,
            (1140, 1141),
            id="split-ambiguous-empidonax",
        ),
        pytest.param(
            "Rufous-sided Towhee",
            ResolutionKind.SPLIT,
            (1689, 1688),
            id="split-towhee-preserves-both",
        ),
    ],
)
def test_resolve_name_handles_current_variants_and_historical_changes(
    pilot_index: TaxonomyIndex,
    query: str,
    expected_kind: ResolutionKind,
    expected_ids: tuple[int, ...],
) -> None:
    resolution = pilot_index.resolve_name(query)
    assert resolution is not None
    assert resolution.kind is expected_kind
    assert tuple(taxon.taxon_id for taxon in resolution.taxa) == expected_ids


def test_curated_homonym_overrides_old_world_common_name_while_scientific_stays_direct(
    pilot_index: TaxonomyIndex,
) -> None:
    mn_resolution = pilot_index.resolve_name("Common Moorhen")
    assert mn_resolution is not None
    assert mn_resolution.kind is ResolutionKind.RENAMED
    assert [taxon.taxon_id for taxon in mn_resolution.taxa] == [357]
    assert mn_resolution.note == "Minnesota usage refers to New World species"

    old_world_sci = pilot_index.resolve_name("Gallinula chloropus")
    assert old_world_sci is not None
    assert old_world_sci.kind is ResolutionKind.CURRENT
    assert [taxon.taxon_id for taxon in old_world_sci.taxa] == [10631]

    old_world_direct = pilot_index.get_taxon(10631)
    assert old_world_direct is not None
    assert old_world_direct.common_name == "Common Moorhen"


def test_resolve_name_returns_none_for_blank_or_unknown(pilot_index: TaxonomyIndex) -> None:
    assert pilot_index.resolve_name("") is None
    assert pilot_index.resolve_name("   ---  ") is None
    assert pilot_index.resolve_name("Carbonated Warbler") is None


def test_ancestors_and_descendants_walk_taxonomy_hierarchy(pilot_index: TaxonomyIndex) -> None:
    assert pilot_index.get_ancestors(705) == (
        ("genus", "Aegolius"),
        ("family", "Strigidae"),
        ("order", "Strigiformes"),
    )
    assert pilot_index.get_ancestors(12691) == (
        ("genus", "Anser"),
        ("subfamily", "Anserinae"),
        ("family", "Anatidae"),
        ("order", "Anseriformes"),
    )
    assert pilot_index.get_ancestors(999999) == ()

    owls = pilot_index.get_descendants("family", "strigidae")
    assert [owl.taxon_id for owl in owls] == [681, 682, 696, 699, 705]

    bubo = pilot_index.get_descendants("genus", "Bubo")
    assert [owl.common_name for owl in bubo] == ["Great Horned Owl", "Snowy Owl"]

    with pytest.raises(InvalidRankError, match="unsupported rank 'kingdom'"):
        pilot_index.get_descendants("kingdom", "Animalia")


def test_solr_style_comma_synonyms_and_mou_crosswalk_load_cleanly(tmp_path: Path) -> None:
    solr_file = tmp_path / "historical_names.txt"
    solr_file.write_text(
        "# Solr style splits use one line per target, and current name may appear on left\n"
        "Traill's Flycatcher, Alder Flycatcher\n"
        "Traill's Flycatcher, Willow Flycatcher\n"
        "Canada Jay, Whiskey Jack, Gray Jay\n"
        "Florida Gallinule, Common Moorhen, Common Gallinule\n",
        encoding="utf-8",
    )
    index = TaxonomyIndex.from_files(
        PILOT_CSV,
        solr_file,
        mou_crosswalk=(
            MouCrosswalkRow(
                species="Long-tailed Duck",
                previous_species="Oldsquaw",
                base_species="Long-tailed Duck",
            ),
            MouCrosswalkRow(
                species="Redpoll (Common)",
                previous_species="",
                base_species="Redpoll",
            ),
        ),
    )

    split = index.resolve_name("Traill's Flycatcher")
    assert split is not None
    assert split.kind is ResolutionKind.SPLIT
    assert tuple(taxon.taxon_id for taxon in split.taxa) == (1140, 1141)

    left_current = index.resolve_name("Whiskey Jack")
    assert left_current is not None
    assert left_current.kind is ResolutionKind.RENAMED
    assert tuple(taxon.taxon_id for taxon in left_current.taxa) == (1978,)

    homonym = index.resolve_name("Common Moorhen")
    assert homonym is not None
    assert homonym.kind is ResolutionKind.RENAMED
    assert tuple(taxon.taxon_id for taxon in homonym.taxa) == (357,)

    crosswalk = index.resolve_name("Oldsquaw")
    assert crosswalk is not None
    assert crosswalk.kind is ResolutionKind.RENAMED
    assert tuple(taxon.taxon_id for taxon in crosswalk.taxa) == (66,)

    form_lump = index.resolve_name("Redpoll (Common)")
    assert form_lump is not None
    assert form_lump.kind is ResolutionKind.LUMPED
    assert tuple(taxon.taxon_id for taxon in form_lump.taxa) == (1857,)


def test_incomplete_or_duplicate_split_rule_never_collapses_to_one_taxon(tmp_path: Path) -> None:
    syn_file = tmp_path / "incomplete_splits.txt"
    syn_file.write_text(
        "split: Mew Gull -> Short-billed Gull | Common Gull\n"
        "split: Traill's Flycatcher -> Alder Flycatcher | Wilow Flycatcher\n"
        "split: Fake Duplicate Split -> Canada Jay | Canada Jay\n",
        encoding="utf-8",
    )
    index = TaxonomyIndex.from_files(PILOT_CSV, syn_file)
    assert index.resolve_name("Mew Gull") is None
    assert index.resolve_name("Traill's Flycatcher") is None
    assert index.resolve_name("Fake Duplicate Split") is None


def test_load_nacc_csv_rejects_missing_columns_and_duplicate_ids(tmp_path: Path) -> None:
    bad_headers = tmp_path / "bad_headers.csv"
    bad_headers.write_text("id,common_name\n1,Snow Goose\n", encoding="utf-8")
    with pytest.raises(TaxonCsvError, match="missing required columns"):
        load_nacc_csv(bad_headers)

    dup_csv = tmp_path / "dup.csv"
    dup_csv.write_text(
        "id,rank,common_name,order,family,subfamily,genus,species\n"
        "705,species,Northern Saw-whet Owl,Strigiformes,Strigidae,,Aegolius,Aegolius acadicus\n"
        "705,species,Northern Saw-whet Owl,Strigiformes,Strigidae,,Aegolius,Aegolius acadicus\n",
        encoding="utf-8",
    )
    with pytest.raises(TaxonCsvError, match="duplicate taxon_id 705"):
        load_nacc_csv(dup_csv)


def test_load_historical_synonyms_rejects_malformed_lines(tmp_path: Path) -> None:
    bad_kind = tmp_path / "bad_kind.txt"
    bad_kind.write_text("invented: Old -> New\n", encoding="utf-8")
    with pytest.raises(SynonymRuleError, match="unknown rule kind"):
        load_historical_synonyms(bad_kind)

    bad_split = tmp_path / "bad_split.txt"
    bad_split.write_text("split: Traill's Flycatcher -> Alder Flycatcher\n", encoding="utf-8")
    with pytest.raises(SynonymRuleError, match="at least two target names"):
        load_historical_synonyms(bad_split)


def test_export_skos_jsonld_emits_hierarchy_and_alt_labels(pilot_index: TaxonomyIndex) -> None:
    doc = export_skos_jsonld(pilot_index)
    graph = doc["@graph"]
    assert isinstance(graph, list)

    nodes_by_id = {node["@id"]: node for node in graph}
    nswo = nodes_by_id["https://birdspotter-guide.local/taxonomy/taxon/705"]
    assert nswo["skos:prefLabel"] == "Northern Saw-whet Owl"
    assert nswo["skos:notation"] == "705"
    assert nswo["skos:broader"] == {
        "@id": "https://birdspotter-guide.local/taxonomy/genus/Aegolius"
    }
    assert nswo["skos:altLabel"] == ["Saw-whet Owl"]

    genus = nodes_by_id["https://birdspotter-guide.local/taxonomy/genus/Aegolius"]
    assert genus["skos:broader"] == {
        "@id": "https://birdspotter-guide.local/taxonomy/family/Strigidae"
    }
    order = nodes_by_id["https://birdspotter-guide.local/taxonomy/order/Strigiformes"]
    assert order["skos:topConceptOf"] == {
        "@id": "https://birdspotter-guide.local/taxonomy/scheme/aos-nacc"
    }
