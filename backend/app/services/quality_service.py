"""Product data quality: 100 points, and a plain list of what is missing."""
from app.models import Product


def score(product: Product) -> tuple[int, list[str]]:
    issues, points = [], 100
    if len(product.description or "") < 40:
        issues.append("Write a description of at least 40 characters")
        points -= 15
    if not product.model:
        issues.append("Add the model number")
        points -= 10
    if product.image_file_id is None:
        issues.append("Add a photo")
        points -= 15
    schema = product.category.attribute_schema
    wanted = [n for n, spec in schema.items() if spec.get("required")] or list(schema)
    slots, missing = len(wanted) * max(len(product.variants), 1), 0
    for variant in product.variants:
        have = {a.name: a.status for a in variant.attributes}
        for name in wanted:
            label = schema[name]["label"].lower()
            if name not in have:
                missing += 1
                issues.append(f"{variant.name}: add {label}")
            elif have[name] == "suggested":
                missing += 0.5
                issues.append(f"{variant.name}: confirm {label}")
    if slots:
        points -= round(60 * missing / slots)
    return max(points, 0), issues
