from scripts import make_types


def test_website_types_match_the_api():
    """If this fails, run: python -m scripts.make_types"""
    for module in make_types.MODULES:
        assert (make_types.FOLDER / f"{module}.ts").read_text() == make_types.build(module)
