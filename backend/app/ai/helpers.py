"""Two more AI tasks. Both work without a model, and both only make suggestions that a person must accept."""
import re
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import model_call
from app.ai.rule_parser import find_attributes
from app.core.errors import AppError
from app.models import Product
from app.repositories import catalogue
from app.schemas.b2b import RfqDraftText
from app.services.catalogue_service import make_attribute

SAFETY_FACTS = ("voltage",)  # never from a model alone


class Suggestion(BaseModel):
    name: str
    value: str | float
    evidence: str = ""


class Suggestions(BaseModel):
    attributes: list[Suggestion] = Field(max_length=20)


def suggest_attributes(db: Session, product: Product, org_id: UUID | None) -> list[str]:
    """Fill missing facts from title and description. They keep the label "suggested" until confirmed."""
    text, schema, added = f"{product.name}. {product.description}", product.category.attribute_schema, []
    found, _ = find_attributes(text.lower(), product.category)
    ideas = [Suggestion(name=f.name, value=f.value, evidence="") for f in found]
    answer = model_call.ask(db, "suggest_attributes_v1", {"attributes": schema}, text, Suggestions, org_id)
    if answer:  # the copied words must really be in the text
        ideas += [a for a in answer.attributes if a.evidence and a.evidence.lower() in text.lower()]
    for variant in product.variants:
        have = {a.name for a in variant.attributes}
        for idea in ideas:
            if idea.name in have or idea.name not in schema or idea.name in SAFETY_FACTS:
                continue
            try:
                attribute = make_attribute(idea.name, idea.value, product.category)
            except AppError:
                continue
            attribute.source, attribute.status = "suggestion", "suggested"
            variant.attributes.append(attribute)
            have.add(idea.name)
            added.append(idea.name)
    db.flush()
    return added


def draft_rfq(db: Session, sentence: str, org_id: UUID) -> RfqDraftText:
    answer = model_call.ask(db, "draft_rfq_v1", {}, sentence, RfqDraftText, org_id)
    if answer:
        return answer
    # Without a model: read quantity, category and numbers with the same patterns as the shop search.
    from app.ai import rule_parser
    from app.utils.time import business_today
    categories = [c for c in catalogue.categories(db) if c.parent_slug]
    f = rule_parser.parse(sentence, categories, business_today())
    category = next((c for c in categories if c.slug == f.category), None)
    schema = category.attribute_schema if category else {}
    facts = [f"{schema[a.name]['label']} {a.value:g} {schema[a.name].get('unit', '')}".strip() if isinstance(a.value, float)
             else f"{schema[a.name]['label']} {a.value}" for a in f.attributes]
    missing = [f"{spec['label']}?" for n, spec in schema.items() if n not in {a.name for a in f.attributes}]
    name = category.name if category else re.sub(r"\s+", " ", sentence)[:80]
    quantity = f.quantity if f.quantity > 1 else None
    return RfqDraftText(title=f"{quantity or ''} {name}".strip(), description=name, specifications=facts, quantity=quantity,
                    open_questions=[*missing, "Warranty?", "Delivery places?"] + ([] if quantity else ["Quantity?"]))
