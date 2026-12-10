from google import genai
import os
from pathlib import Path
import json
from schemas import BookInput, SemanticProfile
from taxonomy import validate_domains, load_taxonomy


def get_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key

    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            name, separator, value = line.partition("=")
            if separator and name.strip() == "GEMINI_API_KEY":
                key = value.strip().strip('"\'')
                if key:
                    return key

    raise ValueError("Falta GEMINI_API_KEY en el entorno o en .env")


client = genai.Client(api_key=get_api_key())

MODEL = "gemini-3.5-flash-lite"

PROMPT = (
    Path(__file__).resolve().parent
    / "prompts"
    / "enrichment.md"
).read_text(encoding="utf-8")


def enrich_book(book: BookInput) -> SemanticProfile:

    prompt = PROMPT.replace("{TAXONOMY}", json.dumps(load_taxonomy(), ensure_ascii=False, indent=2))

    response = client.models.generate_content(
        model=MODEL,
        contents=book.model_dump_json(),
        config={
            "system_instruction": prompt,
            "response_mime_type": "application/json",
            "response_json_schema": SemanticProfile.model_json_schema()
        }
    )

    if not response.text:
        raise ValueError("Gemini devolvió una respuesta vacía")

    profile = SemanticProfile.model_validate_json(response.text)

    if profile.book_id != book.book_id:
        raise ValueError("El identificador del libro no coincide")

    validate_domains(domain for concept in profile.concepts for domain in concept.domains)

    print("Consumo de tokens:", response.usage_metadata)

    return profile
