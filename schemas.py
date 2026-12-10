from typing import Literal
from pydantic import BaseModel, Field


class BookInput(BaseModel):
    book_id: int
    title: str
    authors: list[str]
    original_publication_year: int | None
    book_type: str | None


class Concept(BaseModel):
    name: str
    definition: str
    domains: list[str]
    relevance: Literal[
        "central",
        "secondary",
        "peripheral"
    ]
    explanation: str


class SemanticProfile(BaseModel):
    book_id: int

    knowledge_status: Literal[
        "recognized",
        "partial",
        "insufficient_knowledge"
    ]

    summary: str | None

    central_questions: list[str] = Field(max_length=5)
    central_theses: list[str] = Field(max_length=5)
    concepts: list[Concept] = Field(max_length=12)




class ConceptInput(BaseModel):
    id: str
    book_id: int
    name: str
    definition: str
    domains: list[str]
    relevance: Literal["central", "secondary", "peripheral"]
    explanation: str


class NormalizationInput(BaseModel):
    concepts: list[ConceptInput]

class NormalizedConcept(BaseModel):
    id: str
    name: str
    definition: str
    domains: list[str]
    source_ids: list[str]

class ConceptRelation(BaseModel):
    source_id: str
    target_id: str

    relation_type: Literal[
        "specialization_of",
        "complements",
        "contrasts_with",
        "related_to"
    ]

    strength: Literal[
        "strong",
        "moderate",
        "weak"
    ]

    explanation: str


class NormalizationOutput(BaseModel):
    normalized_concepts: list[NormalizedConcept]
    concept_relations: list[ConceptRelation]    

if __name__ == "__main__":
    import json

    print(json.dumps(
        SemanticProfile.model_json_schema(),
        indent=2,
        ensure_ascii=False
    ))
