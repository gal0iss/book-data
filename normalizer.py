"""Second Gemini stage: normalize and relate existing semantic profiles."""
import json
import os
import hashlib
from collections import Counter
from datetime import datetime
from pathlib import Path

from taxonomy import validate_domains, load_taxonomy
from schemas import (
    SemanticProfile,
    ConceptInput,
    NormalizationInput,
    NormalizationOutput,
)

ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "data" / "output"
OUTPUT_DIR = ROOT / "data" / "semantic_normalization"
PROMPT_PATH = ROOT / "prompts" / "normalization.md"


def get_setting(name):
    value = os.getenv(name)
    if value:
        return value

    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() == name:
                return value.strip().strip('"\'')
    return None


MODEL = get_setting("GEMINI_MODEL") or "gemini-3.5-flash-lite"


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def has_invalid_controls(value):
    if isinstance(value, str):
        return any(ord(c) < 32 and c not in "\n\r\t" or 127 <= ord(c) <= 159 for c in value)
    if isinstance(value, list):
        return any(has_invalid_controls(item) for item in value)
    if isinstance(value, dict):
        return any(has_invalid_controls(item) for item in value.values())
    return False


def content_digest(data):
    """Hash exact field values using a versioned, canonical JSON encoding."""
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def assign_normalized_ids(payload, result):
    """Replace model-local IDs with content IDs independent of provenance.

    Validate before remapping so invalid model references cannot be hidden.
    Identical content is rejected, not silently merged. Changed wording or
    grouping across runs is not an incremental identity guarantee.
    """
    validate_integrity(payload, result)
    result = result.model_copy(deep=True)
    mapping = {
        concept.id: "nc_v1_" + content_digest({
            "name": concept.name,
            "definition": concept.definition,
            "domains": concept.domains,
        })
        for concept in result.normalized_concepts
    }
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Contenido normalizado duplicado o colisión de IDs")
    for concept in result.normalized_concepts:
        concept.id = mapping[concept.id]
    for relation in result.concept_relations:
        relation.source_id = mapping[relation.source_id]
        relation.target_id = mapping[relation.target_id]
    validate_integrity(payload, result)
    return result


def load_concepts(input_dir):
    """Read original profiles; no orthographic or semantic merging here."""
    concepts, sources, skipped, seen_books = [], {}, [], {}
    for path in sorted(input_dir.glob("*.json")):
        try:
            profile = SemanticProfile.model_validate_json(path.read_text(encoding="utf-8-sig"))
            if has_invalid_controls(profile.model_dump()):
                raise ValueError("El perfil contiene caracteres de control inválidos")
        except (ValueError, OSError) as exc:
            skipped.append({"file": path.name, "reason": str(exc)})
            continue

        if profile.book_id in seen_books:
            raise ValueError(
                f"book_id duplicado {profile.book_id}: {seen_books[profile.book_id]} y {path.name}. "
                f"Deja solo un perfil vigente por libro en {input_dir}."
            )
        seen_books[profile.book_id] = path.name

        if profile.knowledge_status == "insufficient_knowledge" or not profile.concepts:
            skipped.append({"file": path.name, "reason": "Sin conceptos utilizables"})
            continue

        for concept in profile.concepts:
            source_id = f"b{profile.book_id}_c_v1_{content_digest(concept.model_dump())}"
            if source_id in sources:
                raise ValueError(f"Concepto original duplicado o colisión de IDs: {source_id}")
            concepts.append(ConceptInput(
                id=source_id,
                book_id=profile.book_id,
                name=concept.name,
                definition=concept.definition,
                domains=concept.domains,
                relevance=concept.relevance,
                explanation=concept.explanation,
            ))
            sources[source_id] = {
                "book_id": profile.book_id,
                "file": path.name,
                "knowledge_status": profile.knowledge_status,
                **concept.model_dump(),
            }

    return NormalizationInput(concepts=concepts), sources, skipped


def validate_integrity(payload, result):
    """Check rules that depend on the entire input and output."""
    validate_domains(domain for concept in payload.concepts for domain in concept.domains)
    validate_domains(domain for concept in result.normalized_concepts for domain in concept.domains)
    expected = Counter(c.id for c in payload.concepts)
    received = Counter(s for c in result.normalized_concepts for s in c.source_ids)
    if received != expected:
        raise ValueError(
            f"Referencias de origen inválidas: faltantes={list((expected-received).elements())}, "
            f"sobrantes o repetidas={list((received-expected).elements())}"
        )

    ids = [c.id for c in result.normalized_concepts]
    if len(ids) != len(set(ids)) or any(not i.strip() for i in ids):
        raise ValueError("IDs normalizados duplicados o vacíos")

    if has_invalid_controls(result.model_dump()):
        raise ValueError("La respuesta contiene caracteres de control inválidos")

    valid_ids = set(ids)
    seen = set()
    for relation in result.concept_relations:
        a, b = relation.source_id, relation.target_id
        if a not in valid_ids or b not in valid_ids or a == b:
            raise ValueError(f"Relación inválida: {a} -> {b}")
        # related_to and contrasts_with are symmetric; the other types are directional.
        if relation.relation_type in {"related_to", "contrasts_with"}:
            a, b = sorted((a, b))
        key = (a, b, relation.relation_type)
        if key in seen:
            raise ValueError(f"Relación duplicada: {key}")
        seen.add(key)
            # Validate conceptual hierarchy.
    parents = {}

    for relation in result.concept_relations:
        if relation.relation_type == "specialization_of":
            parents.setdefault(
                relation.target_id, set()
            ).add(relation.source_id)

    children = {
        child
        for group in parents.values()
        for child in group
    }

    # Maximum two hierarchical levels; no cycles.
    if set(parents) & children:
        raise ValueError("Jerarquía circular o superior a dos niveles")

    # General concepts must group at least two specializations.
    for concept in result.normalized_concepts:
        if not concept.source_ids:
            if len(parents.get(concept.id, set())) < 2:
                raise ValueError(
                    f"Concepto general inválido: {concept.name}"
                )


def main():
    from google import genai

    payload, sources, skipped = load_concepts(INPUT_DIR)
    run_dir = OUTPUT_DIR / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    run_dir.mkdir(parents=True, exist_ok=False)
    save_json(run_dir / "input.json", payload.model_dump())
    save_json(run_dir / "sources.json", sources)
    save_json(run_dir / "skipped.json", skipped)
    print(f"Conceptos enviados: {len(payload.concepts)}")
    print(f"Perfiles omitidos: {len(skipped)}")
    for item in skipped:
        print(f"  - {item['file']}: {item['reason']}")
    print(f"Carpeta de ejecución: {run_dir}")
    if not payload.concepts:
        raise ValueError("No hay conceptos válidos para enviar a Gemini")

    prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{TAXONOMY}", json.dumps(load_taxonomy(), ensure_ascii=False, indent=2))
    api_key = get_setting("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Falta GEMINI_API_KEY en el entorno o en .env")
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=MODEL,
        contents=payload.model_dump_json(),
        config={
            "system_instruction": prompt,
            "response_mime_type": "application/json",
            "response_json_schema": NormalizationOutput.model_json_schema(),
        },
    )
    print("Consumo de tokens:", response.usage_metadata)
    if not response.text:
        raise ValueError("Gemini devolvió una respuesta vacía")

    # Keep the original response even if it fails validation.
    (run_dir / "raw_response.txt").write_text(response.text, encoding="utf-8")
    result = NormalizationOutput.model_validate_json(response.text)
    result = assign_normalized_ids(payload, result)
    save_json(run_dir / "normalized.json", result.model_dump())
    print(f"Conceptos normalizados: {len(result.normalized_concepts)}")
    print(f"Relaciones: {len(result.concept_relations)}")
    print("Validación de integridad: OK")
    print(f"Resultado: {run_dir / 'normalized.json'}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Error de normalización: {exc}") from exc
