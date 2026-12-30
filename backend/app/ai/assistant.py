"""Buyer assistant: plain text in, validated search filters out.

1. The rule parser always runs. It is free, fast and predictable.
2. Only if words remain that the rules do not understand, and an LLM is configured, the LLM is asked once.
3. The LLM's answer must pass the Pydantic schema and may only use known categories and attributes.
4. The budget, PIN code and date that the rules found in the text always win over the LLM.
5. Any LLM problem means the rule result is used, and the screen says so.
"""
from uuid import UUID

from sqlalchemy.orm import Session

from app.ai import model_call, rule_parser
from app.integrations.llm import LLMProvider, get_llm_provider
from app.models import Category
from app.repositories import catalogue
from app.schemas.search import ParseResponse, Question, SearchFilters
from app.utils.time import business_today

WORD_SEARCH_NOTE = "We are using simple word search at the moment"


def parse_request(db: Session, text: str, org_id: UUID | None = None, provider: LLMProvider | None = None) -> ParseResponse:
    categories, today = [c for c in catalogue.categories(db) if c.parent_slug], business_today()
    from_rules = rule_parser.parse(text, categories, today, catalogue.brands(db))
    understood = from_rules.category is not None and not from_rules.unclear
    provider = provider or get_llm_provider()
    if understood or provider is None:
        return _answer(from_rules, "patterns", categories)
    attributes = {c.slug: {n: s.get("options") or s["type"] for n, s in c.attribute_schema.items()} for c in categories}
    answer = model_call.ask(db, "query_to_filters_v6", {
        "categories": [c.slug for c in categories], "attributes": attributes, "today": f"{today} ({today:%A})"},
        text, SearchFilters, org_id, provider)
    if answer is None:
        return _answer(from_rules, "words", categories, WORD_SEARCH_NOTE)
    return _answer(_combine(answer, from_rules, categories, today), "assistant", categories)


def _combine(answer: SearchFilters, rules: SearchFilters, categories: list[Category], today) -> SearchFilters:
    schema = {c.slug: c.attribute_schema for c in categories}
    if answer.category not in schema:
        return rules  # an unknown category is refused; the words are searched instead
    allowed = schema[answer.category]
    answer.attributes = [a for a in answer.attributes if a.name in allowed
                         and (allowed[a.name]["type"] == "number") == isinstance(a.value, float)]
    answer.max_landed_cost = rules.max_landed_cost or answer.max_landed_cost
    answer.deliver_to = rules.deliver_to  # a PIN code is either in the text or it is not
    answer.deliver_by = rules.deliver_by or answer.deliver_by
    if answer.deliver_by and answer.deliver_by < today:
        answer.deliver_by = None
    answer.sellers = []
    return answer


def _answer(filters: SearchFilters, mode: str, categories: list[Category], note: str | None = None) -> ParseResponse:
    return ParseResponse(filters=filters, mode=mode, note=note, question=_question(filters, categories))


def _question(filters: SearchFilters, categories: list[Category]) -> Question | None:
    """At most one question, with two or three choices."""
    if filters.category is None and not filters.keywords:
        return Question(text="What kind of product do you need?", field="category",
                        choices=[{"value": c.slug, "label": c.name} for c in categories[:3]])
    if filters.deliver_by and not filters.deliver_to:
        return Question(text="Which PIN code should it go to? A delivery date needs one", field="deliver_to", choices=[])
    return None
