from copy import deepcopy
import unittest

from bsm_atlas.citation_chains import response_schema, validate_chain


def hop(source_id, status="proposes_here", relation="linked_start", **kwargs):
    value = dict(source_id=source_id, url="", title="", status=status,
                 relation=relation, next_source_id="", next_citation="",
                 next_url="", locator="section 1", origin_summary="summary")
    value.update(kwargs)
    return value


def result(*hops):
    return dict(decision="supported_proposal", terminal_reason="source proposal",
                sources=[dict(source_id=h["source_id"]) for h in hops],
                proposals=[dict(source_id=hops[0]["source_id"])],
                citation_chain=list(hops))


class CitationChainsTests(unittest.TestCase):
    def test_schema_is_independent_and_requires_trace(self):
        base = {"type": "object", "properties": {}, "required": []}
        original = deepcopy(base)
        schema = response_schema(base)
        self.assertEqual(base, original)
        self.assertEqual(set(schema["required"]), {"citation_chain", "terminal_reason"})
        self.assertEqual(schema["properties"]["citation_chain"]["minItems"], 1)

    def test_missing_trace_and_source_binding_rejected(self):
        with self.assertRaises(ValueError):
            validate_chain({})
        r = result(hop("a"))
        r["sources"] = []
        with self.assertRaises(ValueError):
            validate_chain(r)

    def test_positive_and_generic_background(self):
        r = result(hop("a"), hop("b", "unavailable", "background_comparison"))
        validate_chain(r)
        r["citation_chain"][1]["relation"] = "origin_citation"
        with self.assertRaises(ValueError):
            validate_chain(r)

    def test_known_earlier_primary_can_be_credited(self):
        r = result(hop("later"), hop("early", relation="known_earlier_primary"))
        r["proposals"] = [{"source_id": "early"}]
        validate_chain(r)

    def test_incomplete_origin_and_proposal_binding(self):
        r = result(hop("a", "cites_earlier", next_source_id="b", next_citation="ref"))
        with self.assertRaises(ValueError):
            validate_chain(r)
        r = result(hop("a"))
        r["proposals"] = [{"source_id": "other"}]
        with self.assertRaises(ValueError):
            validate_chain(r)

    def test_successful_two_hop_origin(self):
        r = result(hop("later", "cites_earlier", next_source_id="early", next_citation="ref"),
                   hop("early", relation="origin_citation"))
        r["proposals"] = [{"source_id": "early"}]
        validate_chain(r)

    def test_citation_cycle_rejected(self):
        r = result(hop("a", "cites_earlier", "origin_citation", next_source_id="b", next_citation="B"),
                   hop("b", "cites_earlier", "origin_citation", next_source_id="a", next_citation="A"))
        r["decision"] = "documented_use"
        with self.assertRaisesRegex(ValueError, "cycle"):
            validate_chain(r)


if __name__ == "__main__":
    unittest.main()
