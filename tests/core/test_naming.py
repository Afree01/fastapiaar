import pytest

from app.core.naming import InvalidNameError, ModuleNames, pluralize


@pytest.mark.parametrize(
    ("raw", "module", "class_name", "table", "url"),
    [
        ("product", "product", "Product", "products", "products"),
        ("OrderItem", "order_item", "OrderItem", "order_items", "order-items"),
        ("order-item", "order_item", "OrderItem", "order_items", "order-items"),
        ("order item", "order_item", "OrderItem", "order_items", "order-items"),
        ("category", "category", "Category", "categories", "categories"),
        ("HTTPLog", "http_log", "HttpLog", "http_logs", "http-logs"),
    ],
)
def test_module_names(raw, module, class_name, table, url):
    names = ModuleNames.from_input(raw)
    assert (names.module, names.class_name, names.table, names.url) == (
        module,
        class_name,
        table,
        url,
    )


@pytest.mark.parametrize(
    ("word", "plural"),
    [
        ("box", "boxes"),
        ("status", "statuses"),
        ("branch", "branches"),
        ("day", "days"),
        ("person", "people"),
        ("news", "news"),
        ("user_category", "user_categories"),
    ],
)
def test_pluralize(word, plural):
    assert pluralize(word) == plural


def test_manual_plural_override():
    names = ModuleNames.from_input("cactus", plural="cacti")
    assert names.table == "cacti"
    assert names.url == "cacti"


@pytest.mark.parametrize("raw", ["", "123abc", "class", "produk!", "café"])
def test_invalid_names(raw):
    with pytest.raises(InvalidNameError):
        ModuleNames.from_input(raw)
