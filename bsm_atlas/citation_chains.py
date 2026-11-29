"""Schema and integrity checks for the optional attribution origin trace."""

from copy import deepcopy

_STATUSES = ("proposes_here", "cites_earlier", "no_exact_model", "unavailable", "ambiguous")
_RELATIONS = ("linked_start", "origin_citation", "known_earlier_primary", "background_comparison")
_FIELDS = (
    "source_id", "url", "title", "status", "relation", "next_source_id",
    "next_citation", "next_url", "locator", "origin_summary",
)

PROTOCOL = '''# Original-proposer citation-chain protocol 3

The task is to find the authors who introduced the recorded model, using the user's rule: start with the oldest associated primary paper; if it introduces the model, credit its authors; if it attributes the model to an earlier reference, retrieve that reference and repeat. This is research on uncredited entries, not an independent verification pass on positive attributions.

1. Read the oldest linked paper's model definition, origin statements and bibliography. The input supplies retained complete texts where available. If that association is demonstrably wrong, inspect the next earliest linked matching sources and flag the bad association separately. Do not conclude that the mathematical entry has no literature simply because one linked source is wrong. The linked metadata list is chronologically ordered and may be limited to the earliest 50 references; do not claim that unseen links were inspected.

2. Trace references that actually attribute this model's introduction to an earlier work. A citation for a general framework, mechanism, Standard Model baseline or experimental constraint is not automatically an origin citation for the specific new model. If a primary paper introduces the complete new construction and does not attribute it elsewhere, it can be credited under this rule. Do not demand an exhaustive worldwide search or keep refusing credit merely because an older related framework might exist.

3. Do not ignore an already known earlier primary proposal. Prior research may identify a matching earlier paper outside the linked article's own references: inspect it and credit the earliest supported proposing source. Record a known-earlier comparison honestly; never fabricate a citation edge that the later article does not contain. Distinguish an independent proposal from a mere later application.

4. A source-explicit complete parameter or generation family includes the recorded member when its stated equations and allowed parameter domain actually admit that member. Show the substitution and any explicitly optional field branch. Do not require a separate numerical benchmark if the source already proposes the full family. Never invent replicas, optional omissions, a parameter domain or a free-charge family that the source does not allow.

5. Apply the supplied matching guidance, conjugations, charge normalization, scalar real-module counts and flavor multiplicities. Explicitly inherited SM/MSSM content need not be repeated in every paper. For a historical proposal of a defining SM extension, distinguish its historical baseline from the modern standard baseline; record the continuation explicitly rather than falsely claiming the old paper enumerated today's three generations. Do not use baseline inheritance to invent any new-sector fields or ignore an actual new-sector discrepancy.

6. A source-defined effective or decoupled spectrum is a legitimate model. Do not demand proof that no unknown UV completion or heavy sector exists. Identify the regime and retain every field the source keeps in that regime, including scalars. A merely possible decoupling chosen by the atlas is not evidence of a source-defined model. Keep a genuine missing/extra field or charge mismatch as a catalogue issue; do not silently change the target or assign the wrong model's authors.

7. Actively retrieve earlier primaries through arXiv, journal, author or institutional archives. Bibliographic metadata and abstracts identify candidates but do not prove their inventory. Browser cache errors are not proof that a paper is absent: record the exact URL/identifier and try legitimate alternative repository resources. Public institutional metadata, OCR, METS/IIIF manifests and authorized preprints may reveal the complete paper. Do not bypass access controls or anti-bot challenges.

8. Return citation_chain with one hop per inspected or attempted primary source. Every hop refers to a source_id in sources, with its URL, title, status, relation, locator and paraphrased origin_summary. An actual cites_earlier hop names next_source_id, next_citation/next_url and a corresponding origin_citation hop, even if that target is unavailable. The linked start, exact origin citations, known earlier comparisons and generic background comparisons have different relation values. Avoid loops; if the citation cannot be disambiguated, explain the concrete blocker. Proposing sources must have proposes_here hops. terminal_reason names the specific proposing primary or exact remaining source/inventory blocker, not a generic claim that universal priority is unknown.

9. proposals is nonempty only for supported_proposal. Supply individual primary authors, title, date, precision and date_basis. A version date is not the initial submission date. Source read_scope is honest: complete, relevant_sections, abstract_only or metadata_only. Keep short literal evidence with exact raw math spelling and at most 24 quoted words per source total. citation_chain.origin_summary is a paraphrase, not an extra quotation. Matching uses belong in documented_uses and do not create original-proposer credit.

10. Record genuine source-to-entry discrepancies as separate correction candidates with paper, authors, locators and precise recorded-versus-source differences in notes/remaining_leads. Do not mutate the frozen mathematical entry or fabricate a credited author merely to fill a field. The coordinator saves your JSON; no shell, file-writing, separate verifier or paid worker calls are available or requested.
'''


def response_schema(base_schema):
    """Return an independent response schema requiring a structured origin trace."""
    schema = deepcopy(base_schema)
    properties = schema.setdefault("properties", {})
    hop_properties = {name: {"type": "string"} for name in _FIELDS}
    hop_properties["status"]["enum"] = list(_STATUSES)
    hop_properties["relation"]["enum"] = list(_RELATIONS)
    properties["citation_chain"] = {
        "type": "array", "minItems": 1,
        "items": {"type": "object", "properties": hop_properties,
                  "required": list(_FIELDS), "additionalProperties": False},
    }
    properties["terminal_reason"] = {"type": "string"}
    required = schema.setdefault("required", [])
    for name in ("citation_chain", "terminal_reason"):
        if name not in required:
            required.append(name)
    return schema


def validate_chain(result):
    """Raise ValueError when an origin trace cannot support its decision."""
    if not isinstance(result, dict):
        raise ValueError("result must be an object")
    chain = result.get("citation_chain")
    if not isinstance(chain, list) or not chain:
        raise ValueError("citation_chain must contain at least one hop")
    if not isinstance(result.get("terminal_reason"), str) or not result["terminal_reason"].strip():
        raise ValueError("terminal_reason must be a nonempty string")
    sources = result.get("sources")
    if not isinstance(sources, list) or any(not isinstance(s, dict) for s in sources):
        raise ValueError("sources must be a list of objects")
    source_ids = {s.get("source_id") for s in sources if isinstance(s.get("source_id"), str)}
    by_id = {}
    for hop in chain:
        if not isinstance(hop, dict) or any(not isinstance(hop.get(k), str) for k in _FIELDS):
            raise ValueError("each hop must contain all string fields")
        if not hop["source_id"].strip() or not hop["locator"].strip():
            raise ValueError("hop source_id and locator must be nonempty")
        if hop["source_id"] not in source_ids:
            raise ValueError("hop source_id is not bound to a source")
        if hop["status"] not in _STATUSES or hop["relation"] not in _RELATIONS:
            raise ValueError("invalid hop status or relation")
        by_id.setdefault(hop["source_id"], []).append(hop)
    edges = {}
    for hop in chain:
        if hop["status"] != "cites_earlier":
            continue
        target = hop["next_source_id"]
        if not target.strip() or target not in by_id or not (hop["next_citation"].strip() or hop["next_url"].strip()):
            raise ValueError("cited origin must have a citation and a hop")
        if not any(h["relation"] == "origin_citation" for h in by_id[target]):
            raise ValueError("cited origin hop must have origin_citation relation")
        edges.setdefault(hop["source_id"], set()).add(target)
    visited, active = set(), set()

    def visit(source_id):
        if source_id in active:
            raise ValueError("unresolved origin-citation cycle")
        if source_id in visited:
            return
        active.add(source_id)
        for target in edges.get(source_id, ()):
            visit(target)
        active.remove(source_id)
        visited.add(source_id)

    for source_id in edges:
        visit(source_id)
    if result.get("decision") == "supported_proposal":
        proposals = result.get("proposals")
        if not isinstance(proposals, list) or not proposals:
            raise ValueError("supported proposal requires proposals")
        if any(not isinstance(p, dict) or not isinstance(p.get("source_id"), str) or not any(h["status"] == "proposes_here" for h in by_id.get(p["source_id"], ())) for p in proposals):
            raise ValueError("each proposal requires a proposing hop")
        if any(h["relation"] == "origin_citation" and h["status"] in ("unavailable", "ambiguous") for h in chain):
            raise ValueError("unresolved cited origin blocks supported proposal")
