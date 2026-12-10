"""Taxonomy loading and validation shared by the pipeline and graphs."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TAXONOMY_PATH = ROOT / "data" / "taxonomy.json"

def load_taxonomy(path: Path = TAXONOMY_PATH) -> dict[str, list[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(not isinstance(k, str) or not isinstance(v, list) or any(not isinstance(x, str) for x in v) for k, v in data.items()):
        raise ValueError(f"Taxonomía inválida: {path}")
    return data

def valid_domains(path: Path = TAXONOMY_PATH) -> set[str]:
    data = load_taxonomy(path)
    return set(data) | {child for children in data.values() for child in children}

def validate_domains(domains, path: Path = TAXONOMY_PATH) -> None:
    invalid = sorted({domain for domain in domains if domain not in valid_domains(path)})
    if invalid:
        raise ValueError(f"Dominios fuera de la taxonomía: {', '.join(invalid)}")
