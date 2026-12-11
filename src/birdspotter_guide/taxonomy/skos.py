"""SKOS JSON-LD exporter for teaching inspection of the taxonomy layer."""

from __future__ import annotations

from birdspotter_guide.taxonomy.store import TaxonomyIndex

SKOS_BASE_IRI = "https://birdspotter-guide.local/taxonomy/"


def _rank_iri(rank: str, name: str) -> str:
    slug = name.strip().replace(" ", "_")
    return f"{SKOS_BASE_IRI}{rank}/{slug}"


def export_skos_jsonld(index: TaxonomyIndex) -> dict[str, object]:
    """Export the taxonomy index as a W3C SKOS JSON-LD concept scheme.

    @param index: populated TaxonomyIndex.
    @returns JSON-serializable SKOS JSON-LD document.
    """
    scheme_id = f"{SKOS_BASE_IRI}scheme/aos-nacc"
    graph: list[dict[str, object]] = [
        {
            "@id": scheme_id,
            "@type": "skos:ConceptScheme",
            "skos:prefLabel": "AOS NACC Bird Taxonomy",
        }
    ]
    seen_groups: set[str] = set()

    for taxon in index.taxa:
        ancestors = index.get_ancestors(taxon.taxon_id)
        for pos, (rank, name) in enumerate(ancestors):
            group_id = _rank_iri(rank, name)
            if group_id in seen_groups:
                continue
            seen_groups.add(group_id)
            node: dict[str, object] = {
                "@id": group_id,
                "@type": "skos:Concept",
                "skos:inScheme": {"@id": scheme_id},
                "skos:prefLabel": name,
                "taxonRank": rank,
            }
            if pos + 1 < len(ancestors):
                parent_rank, parent_name = ancestors[pos + 1]
                node["skos:broader"] = {"@id": _rank_iri(parent_rank, parent_name)}
            else:
                node["skos:topConceptOf"] = {"@id": scheme_id}
            graph.append(node)

        concept: dict[str, object] = {
            "@id": f"{SKOS_BASE_IRI}taxon/{taxon.taxon_id}",
            "@type": "skos:Concept",
            "skos:inScheme": {"@id": scheme_id},
            "skos:notation": str(taxon.taxon_id),
            "skos:prefLabel": taxon.common_name,
            "scientificName": taxon.scientific_name,
            "taxonRank": taxon.rank,
            "skos:broader": {"@id": _rank_iri("genus", taxon.genus)},
        }
        alt_labels = index.synonyms_for(taxon.taxon_id)
        if alt_labels:
            concept["skos:altLabel"] = list(alt_labels)
        graph.append(concept)

    return {
        "@context": {
            "skos": "http://www.w3.org/2004/02/skos/core#",
            "scientificName": f"{SKOS_BASE_IRI}vocab#scientificName",
            "taxonRank": f"{SKOS_BASE_IRI}vocab#taxonRank",
        },
        "@graph": graph,
    }
