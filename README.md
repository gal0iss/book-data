# Book Data

Herramientas en Python para importar un catálogo de libros en SQLite, enriquecer sus fichas con Gemini y explorar relaciones entre libros, conceptos y dominios.

## Instalación en PowerShell

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Uso con los datos incluidos

Desde la raíz del proyecto, estos comandos ejecutan las pruebas, importan el CSV de ejemplo y exportan el grafo de dominios para Gephi.

```powershell
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe importer.py
.\.venv\Scripts\python.exe -m graphs.graph_domains
```

El importador crea `book_data_test.db` e `import_report.csv` en la raíz. El informe identifica las filas que requieren revisión. El grafo se guarda en `graphs/graph_domains.gexf`.

## Enriquecimiento y normalización

Copia `.env.example` a `.env` y completa `GEMINI_API_KEY` para ejecutar estas etapas. `python main.py` consulta Gemini para el libro definido en ese archivo y escribe su perfil en `data/output/`. `python normalizer.py` procesa los perfiles de esa carpeta y guarda cada ejecución en una subcarpeta fechada de `data/semantic_normalization/`. Los scripts de grafos usan los ejemplos guardados en `codex_test` y `codex_test_20` dentro de ese directorio.
