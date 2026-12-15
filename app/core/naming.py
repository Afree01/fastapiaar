"""Konversi nama mengikuti konvensi proyek.

modul   : tunggal, snake_case      -> order_item
class   : tunggal, PascalCase      -> OrderItem
tabel   : jamak,   snake_case      -> order_items
URL     : jamak,   kebab-case      -> order-items
"""

import keyword
import re
from dataclasses import dataclass

_IRREGULAR = {
    "person": "people",
    "man": "men",
    "woman": "women",
    "child": "children",
    "mouse": "mice",
    "goose": "geese",
    "tooth": "teeth",
    "foot": "feet",
}

_UNCOUNTABLE = {
    "data",
    "equipment",
    "fish",
    "information",
    "money",
    "news",
    "rice",
    "series",
    "sheep",
    "species",
}


def to_snake(name: str) -> str:
    """'OrderItem', 'order-item', 'order item' -> 'order_item'."""
    name = re.sub(r"[\s\-]+", "_", name.strip())
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    name = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    return re.sub(r"_+", "_", name).strip("_").lower()


def to_pascal(snake: str) -> str:
    return "".join(part.capitalize() for part in snake.split("_"))


def pluralize_word(word: str) -> str:
    if word in _UNCOUNTABLE:
        return word
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if re.search(r"[^aeiou]y$", word):
        return word[:-1] + "ies"
    if re.search(r"(s|x|z|ch|sh)$", word):
        return word + "es"
    return word + "s"


def pluralize(snake: str) -> str:
    """Hanya kata terakhir yang dijamakkan: 'order_item' -> 'order_items'."""
    *head, last = snake.split("_")
    return "_".join([*head, pluralize_word(last)])


class InvalidNameError(ValueError):
    pass


@dataclass(frozen=True)
class ModuleNames:
    module: str  # order_item
    class_name: str  # OrderItem
    table: str  # order_items
    url: str  # order-items
    title: str  # Order Items

    @classmethod
    def from_input(cls, raw: str, plural: str | None = None) -> "ModuleNames":
        module = to_snake(raw)
        if not module or not module.isidentifier() or not module.isascii():
            raise InvalidNameError(
                f"Nama '{raw}' tidak valid. Gunakan huruf, angka, dan garis bawah, "
                "dan jangan diawali angka."
            )
        if keyword.iskeyword(module):
            raise InvalidNameError(f"'{module}' adalah kata kunci Python, pilih nama lain.")

        table = to_snake(plural) if plural else pluralize(module)
        return cls(
            module=module,
            class_name=to_pascal(module),
            table=table,
            url=table.replace("_", "-"),
            title=table.replace("_", " ").title(),
        )
