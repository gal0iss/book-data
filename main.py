from pathlib import Path
from schemas import BookInput
from enrichment import enrich_book

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "data" / "output"

book = BookInput(
    book_id=21,
    title="El túnel",
    authors=["Ernesto Sabato"],
    original_publication_year=1948,
    book_type="novela"
)

profile = enrich_book(book)

# Crear la carpeta si no existe
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Generar el nombre del archivo
filename = book.title.replace(" ", "_") + ".json"
output_path = OUTPUT_DIR / filename

# Guardar el perfil semántico
output_path.write_text(
    profile.model_dump_json(indent=2),
    encoding="utf-8"
)

print(f"Archivo guardado: {output_path}")