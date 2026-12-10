CREATE TABLE "books" (
  "id" INTEGER PRIMARY KEY,
  "title" text NOT NULL,
  "original_title" text,
  "original_publication_year" integer,
  "original_language" text,
  "book_type" text,
  "created_at" TEXT,
  "updated_at" TEXT
);

CREATE TABLE "authors" (
  "id" INTEGER PRIMARY KEY,
  "name" text NOT NULL,
  "birth_year" integer,
  "death_year" integer,
  "gender" text
);

CREATE TABLE "book_authors" (
  "book_id" integer NOT NULL,
  "author_id" integer NOT NULL,
  "author_order" integer DEFAULT 1,
  PRIMARY KEY ("book_id", "author_id"),
  FOREIGN KEY ("book_id") REFERENCES "books" ("id") DEFERRABLE INITIALLY IMMEDIATE,
  FOREIGN KEY ("author_id") REFERENCES "authors" ("id") DEFERRABLE INITIALLY IMMEDIATE
);

CREATE TABLE "editions" (
  "id" INTEGER PRIMARY KEY,
  "book_id" integer NOT NULL,
  "title" text,
  "isbn" text UNIQUE,
  "publisher" text,
  "publication_year" integer,
  "page_count" integer,
  "language" text,
  "format" text,
  "cover_url" text,
  FOREIGN KEY ("book_id") REFERENCES "books" ("id") DEFERRABLE INITIALLY IMMEDIATE
);

CREATE TABLE "owners" (
  "id" INTEGER PRIMARY KEY,
  "name" text NOT NULL
);

CREATE TABLE "book_owners" (
  "book_id" integer NOT NULL,
  "owner_id" integer NOT NULL,
  PRIMARY KEY ("book_id", "owner_id"),
  FOREIGN KEY ("book_id") REFERENCES "books" ("id") DEFERRABLE INITIALLY IMMEDIATE,
  FOREIGN KEY ("owner_id") REFERENCES "owners" ("id") DEFERRABLE INITIALLY IMMEDIATE
);
