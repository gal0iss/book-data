"""Offline regression tests: synthetic profiles and temporary output only."""
import ast
import json
from pathlib import Path
import tempfile
import unittest

from normalizer import assign_normalized_ids, load_concepts, validate_integrity
from schemas import NormalizationOutput


class NormalizerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.concepts = [dict(name=name, definition=f"Definición de {name}",
                              domains=["filosofia"], relevance="central",
                              explanation=f"Contexto de {name}")
                         for name in ("Trabajo", "Existencia")]
        self.write_profile(self.concepts)

    def write_profile(self, concepts, book_id=10):
        (self.root / "book.json").write_text(json.dumps(dict(
            book_id=book_id, knowledge_status="recognized", summary="Resumen",
            central_questions=[], central_theses=[], concepts=concepts)), encoding="utf-8")

    def output(self, payload):
        return NormalizationOutput.model_validate(dict(normalized_concepts=[
            dict(id=f"tmp{i}", name=c.name, definition=c.definition,
                 domains=c.domains, source_ids=[c.id])
            for i, c in enumerate(payload.concepts)
        ] + [dict(id="general", name="Experiencia", definition="Concepto general",
                  domains=["filosofia"], source_ids=[])], concept_relations=[
            dict(source_id=f"tmp{i}", target_id="general",
                 relation_type="specialization_of", strength="strong",
                 explanation="Especialización") for i in range(2)]))

    def test_source_reorder_context_and_content(self):
        payload, sources, _ = load_concepts(self.root)
        self.write_profile(self.concepts[::-1])
        reordered, other_sources, _ = load_concepts(self.root)
        self.assertEqual(sources, other_sources)
        self.assertEqual({c.id for c in payload.concepts}, {c.id for c in reordered.concepts})
        for c in payload.concepts:
            self.assertEqual(c.explanation, sources[c.id]["explanation"])
            self.assertEqual(c.relevance, sources[c.id]["relevance"])
        for field in self.concepts[0]:
            changed = [dict(c) for c in self.concepts]
            changed[0][field] = "secondary" if field == "relevance" else (["antropologia"] if field == "domains" else "Nuevo contenido")
            self.write_profile(changed)
            updated, _, _ = load_concepts(self.root)
            self.assertNotEqual(updated.concepts[0].id, payload.concepts[0].id)
        self.write_profile(self.concepts, book_id=11)
        updated, _, _ = load_concepts(self.root)
        self.assertNotEqual(updated.concepts[0].id, payload.concepts[0].id)

    def test_duplicate_sources_rejected(self):
        self.write_profile([self.concepts[0]] * 2)
        with self.assertRaises(ValueError):
            load_concepts(self.root)

    def test_normalized_identity_and_remapping(self):
        payload, _, _ = load_concepts(self.root)
        original = self.output(payload)
        result = assign_normalized_ids(payload, original)
        self.assertEqual(original.normalized_concepts[0].id, "tmp0")
        changed = original.model_copy(deep=True)
        changed.normalized_concepts.reverse()
        changed.normalized_concepts[1].source_ids, changed.normalized_concepts[2].source_ids = (
            changed.normalized_concepts[2].source_ids, changed.normalized_concepts[1].source_ids)
        other = assign_normalized_ids(payload, changed)
        self.assertEqual({c.name: c.id for c in result.normalized_concepts},
                         {c.name: c.id for c in other.normalized_concepts})
        validate_integrity(payload, result)
        changed.normalized_concepts[0].definition += " ampliado"
        updated = assign_normalized_ids(payload, changed)
        self.assertNotEqual(updated.normalized_concepts[0].id, other.normalized_concepts[0].id)

    def test_integrity_is_not_bypassed(self):
        payload, _, _ = load_concepts(self.root)
        for mutate in (
            lambda r: r.normalized_concepts[0].source_ids.clear(),
            lambda r: setattr(r.normalized_concepts[1], "id", "tmp0"),
            lambda r: setattr(r.concept_relations[0], "target_id", "missing"),
            lambda r: setattr(r.concept_relations[0], "target_id", "tmp0"),
            lambda r: r.concept_relations.append(r.concept_relations[0].model_copy()),
            lambda r: setattr(r.concept_relations[1], "target_id", "tmp0"),
        ):
            with self.subTest(mutate=mutate):
                result = self.output(payload)
                mutate(result)
                with self.assertRaises(ValueError):
                    assign_normalized_ids(payload, result)
        result = self.output(payload)
        for field in ("name", "definition", "domains"):
            setattr(result.normalized_concepts[1], field, getattr(result.normalized_concepts[0], field))
        with self.assertRaises(ValueError):
            assign_normalized_ids(payload, result)

    def test_graph_compatibility(self):
        # Load actual graph functions without executing its interactive demo.
        graph_path = Path(__file__).parent / "graphs" / "graph.py"
        tree = ast.parse(graph_path.read_text(encoding="utf-8-sig"))
        tree.body = [node for node in tree.body
                     if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef))]
        namespace = {"__file__": str(graph_path)}
        exec(compile(tree, str(graph_path), "exec"), namespace)
        payload, sources, _ = load_concepts(self.root)
        result = assign_normalized_ids(payload, self.output(payload))
        for name, data in (("normalized.json", result.model_dump()), ("sources.json", sources)):
            (self.root / name).write_text(json.dumps(data), encoding="utf-8")
        graph = namespace["build_graph"]([self.root])
        self.assertEqual(graph.number_of_nodes(), 4)
        self.assertEqual(graph.number_of_edges(), 4)
        weighted = namespace["build_weighted_graph"](graph)
        self.assertEqual(weighted.number_of_edges(), 4)
        for _, _, edge in graph.edges(data=True):
            if edge["relation_type"] == "has_concept":
                self.assertEqual(edge["relevance"], "central")
                self.assertTrue(edge["explanation"].startswith("Contexto"))


if __name__ == "__main__":
    unittest.main()
