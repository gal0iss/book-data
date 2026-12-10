import argparse
import csv
import re
import sqlite3
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent
COLUMNS = ('id', 'title', 'authors', 'original_language', 'work_type',
           'publisher', 'publication_year', 'page_count', 'isbn', 'language',
           'format', 'owner', 'identification_confidence',
           'original_publication_year', 'genres', 'collections')
EDITION_FIELDS = ('publisher', 'publication_year', 'page_count', 'isbn',
                  'language', 'format')


class Review(ValueError):
    """A row requires human review before it can be imported."""


def clean(value):
    if value is None:
        return None
    return ' '.join(unicodedata.normalize('NFC', value).split()) or None


def key(value):
    return (clean(value) or '').casefold()


def integer(value, field, positive=False):
    if value is None:
        return None
    try:
        result = int(value)
    except ValueError:
        raise Review(f'{field}: entero inválido') from None
    if positive and result <= 0:
        raise Review(f'{field}: debe ser positivo')
    return result


def isbn13(value):
    if value is None:
        return None
    code = re.sub(r'[\s-]', '', value).upper()
    if re.fullmatch(r'[0-9]{9}[0-9X]', code):
        digits = [int(c) for c in code[:9]] + [10 if code[-1] == 'X' else int(code[-1])]
        if sum((10-i)*d for i, d in enumerate(digits)) % 11:
            raise Review('ISBN-10: dígito de control inválido')
        code = '978' + code[:9]
        code += str((-sum(int(c)*(1 if i % 2 == 0 else 3) for i,c in enumerate(code))) % 10)
    if not re.fullmatch(r'97[89][0-9]{10}', code) or sum(int(c)*(1 if i % 2 == 0 else 3) for i,c in enumerate(code)) % 10:
        raise Review('ISBN inválido')
    return code


def normalize(raw):
    row = {c: clean(raw[c]) for c in COLUMNS}
    if not row['title']:
        raise Review('Título obligatorio')
    names = {}
    for name in (row['authors'] or '').split(';'):
        if clean(name):
            names.setdefault(key(name), clean(name))
    row['authors'] = list(names.values())
    for field in ('original_publication_year', 'publication_year', 'page_count'):
        row[field] = integer(row[field], field, field == 'page_count')
    for field in ('original_language', 'language', 'work_type', 'format', 'identification_confidence'):
        row[field] = key(row[field]) or None
    for field in ('original_language', 'language'):
        if row[field] and not re.fullmatch(r'[a-z]{2,3}', row[field]):
            raise Review(f'{field}: se espera un código de 2 o 3 letras')
    if row['identification_confidence'] not in (None, 'low', 'medium', 'high'):
        raise Review('identification_confidence inválida')
    row['isbn'] = isbn13(row['isbn'])
    return row


def named_id(db, table, name):
    # table is an internal constant, never supplied by the CSV.
    matches = [r for r in db.execute(f'SELECT id, name FROM {table}') if key(r['name']) == key(name)]
    if len(matches) > 1:
        raise Review(f'{table}: nombre ambiguo: {name}')
    if matches:
        return matches[0]['id']
    return db.execute(f'INSERT INTO {table} (name) VALUES (?)', (name,)).lastrowid


def fill_missing(db, table, record, values):
    updates = {}
    for field, value in values.items():
        if value is None:
            continue
        existing = record[field]
        if existing is None or existing == '':
            updates[field] = value
        elif (key(existing) != key(value) if isinstance(value, str) else existing != value):
            raise Review(f'{table}.{field}: conflicto con el registro existente')
    if updates:
        assignments = ', '.join(f'{f} = ?' for f in updates)
        if table == 'books':
            assignments += ', updated_at = CURRENT_TIMESTAMP'
        db.execute(f'UPDATE {table} SET {assignments} WHERE id = ?', (*updates.values(), record['id']))


def find_book(db, row):
    candidates = [r for r in db.execute('SELECT * FROM books') if key(r['title']) == key(row['title'])]
    incoming = {key(n) for n in row['authors']}
    matches = []
    unknown = []
    for book in candidates:
        names = {key(r['name']) for r in db.execute('''
            SELECT a.name FROM authors a JOIN book_authors ba ON a.id = ba.author_id
            WHERE ba.book_id = ?''', (book['id'],))}
        if incoming and incoming == names:
            matches.append(book)
        elif not incoming or not names or incoming & names:
            unknown.append(book)
    if len(matches) > 1 or unknown:
        raise Review('Posible duplicado: título coincidente y autoría ambigua')
    return matches[0] if matches else None


def import_edition(db, book_id, row):
    values = {f: row[f] for f in EDITION_FIELDS}
    if not any(v is not None for v in values.values()):
        return
    candidates = list(db.execute('SELECT * FROM editions WHERE book_id = ?', (book_id,)))
    if values['isbn']:
        # Check global ISBN uniqueness, including previously stored ISBN-10.
        matches = []
        for rec in db.execute('SELECT * FROM editions WHERE isbn IS NOT NULL'):
            try:
                code = isbn13(rec['isbn'])
            except Review:
                continue
            if code == values['isbn']:
                matches.append(rec)
        if len(matches) > 1 or (matches and matches[0]['book_id'] != book_id):
            raise Review('ISBN asociado a otro libro o a varias ediciones')
        if matches:
            # Existing ISBN-10 and ISBN-13 identify the same edition.
            fill_missing(db, 'editions', matches[0], {f: v for f, v in values.items() if f != 'isbn'})
            return
    else:
        matches = [r for r in candidates if all(
            v is None or (key(r[f]) == key(v) if isinstance(v, str) else r[f] == v)
            for f, v in values.items())]
        if len(matches) == 1:
            return
        if len(matches) > 1 or candidates:
            raise Review('Edición sin ISBN: no se puede identificar de forma inequívoca')
    if any(not r['isbn'] for r in candidates):
        raise Review('Existe una edición sin ISBN: revisar antes de añadir otra')
    db.execute('''INSERT INTO editions
        (book_id, publisher, publication_year, page_count, isbn, language, format)
        VALUES (?, ?, ?, ?, ?, ?, ?)''', (book_id, *values.values()))


def import_row(db, row):
    values = {'original_publication_year': row['original_publication_year'],
              'original_language': row['original_language'], 'book_type': row['work_type']}
    book = find_book(db, row)
    if book:
        book_id = book['id']
        fill_missing(db, 'books', book, values)
    else:
        book_id = db.execute('''INSERT INTO books
            (title, original_publication_year, original_language, book_type, created_at, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)''',
            (row['title'], *values.values())).lastrowid
    for order, name in enumerate(row['authors'], 1):
        author_id = named_id(db, 'authors', name)
        db.execute('''INSERT INTO book_authors (book_id, author_id, author_order)
            VALUES (?, ?, ?) ON CONFLICT(book_id, author_id) DO NOTHING''', (book_id, author_id, order))
    if row['owner']:
        owner_id = named_id(db, 'owners', row['owner'])
        db.execute('''INSERT INTO book_owners (book_id, owner_id) VALUES (?, ?)
            ON CONFLICT(book_id, owner_id) DO NOTHING''', (book_id, owner_id))
    import_edition(db, book_id, row)
    return book_id


def run(csv_path, db_path, schema_path, report_path):
    if len({p.resolve() for p in (csv_path, db_path, schema_path, report_path)}) != 4:
        raise ValueError('Las rutas de CSV, base, esquema e informe deben ser distintas')
    with csv_path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(COLUMNS):
            raise ValueError('El encabezado no coincide con las 16 columnas esperadas')
        rows = list(reader)
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys = ON')
        tables = ('books', 'authors', 'book_authors', 'editions', 'owners', 'book_owners')
        existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not existing:
            db.executescript(schema_path.read_text(encoding='utf-8-sig'))
        elif not set(tables).issubset(existing):
            raise ValueError('La base no contiene las seis tablas esperadas')
        report = []
        with db:
            db.execute('BEGIN IMMEDIATE')
            for line, raw in enumerate(rows, 2):
                db.execute('SAVEPOINT import_row')
                try:
                    if None in raw or any(v is None for v in raw.values()):
                        raise Review('Número de columnas incorrecto')
                    row = normalize(raw)
                    book_id = import_row(db, row)
                    status, message = 'ok', ''
                    if not row['authors']:
                        message = 'Autor desconocido; revisar antes de enriquecer'
                except (Review, sqlite3.IntegrityError) as exc:
                    db.execute('ROLLBACK TO import_row')
                    status, message, book_id = 'review', str(exc), ''
                finally:
                    db.execute('RELEASE import_row')
                report.append({**{c: raw.get(c) for c in COLUMNS}, 'csv_row': line,
                               'sqlite_book_id': book_id, 'status': status, 'message': message})
        counts = {t: db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in tables}
    finally:
        db.close()
    with report_path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[*COLUMNS, 'csv_row', 'sqlite_book_id', 'status', 'message'])
        writer.writeheader()
        writer.writerows(report)
    print(f"Filas procesadas: {len(rows)} | OK: {sum(r['status'] == 'ok' for r in report)} | Revisar: {sum(r['status'] == 'review' for r in report)}")
    for table, count in counts.items():
        print(f'{table}: {count}')
    print(f'Base: {db_path}\nInforme: {report_path}')
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Importar catálogo CSV a SQLite')
    parser.add_argument('--csv', type=Path, default=BASE / 'data' / 'books_test_formato.csv')
    parser.add_argument('--db', type=Path, default=BASE / 'book_data_test.db')
    parser.add_argument('--schema', type=Path, default=BASE / 'db_databook_sqlite.sql')
    parser.add_argument('--report', type=Path, default=BASE / 'import_report.csv')
    args = parser.parse_args()
    run(args.csv, args.db, args.schema, args.report)
