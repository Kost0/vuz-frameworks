"""Поиск без учёта регистра для кириллицы в SQLite (ПР9).

Встроенный оператор LIKE в SQLite не различает регистр только у латинских
букв: `'Анна' LIKE 'анна'` даёт ложь. Django выполняет `iexact`,
`icontains`, `istartswith` и другие «i»-операции через LIKE, поэтому без
исправления `User.objects.filter(name__iexact="анна")` не нашёл бы «Анну».

Функция `unicode_like` заменяет встроенную like() в каждом новом
соединении с базой (см. `HomepageConfig.ready()`). SQLite вызывает её для
любого оператора LIKE, поэтому ORM-запросы остаются обычными.
"""

import re
import sqlite3
from functools import lru_cache
from typing import Any

from django.db.backends.signals import connection_created


@lru_cache(maxsize=256)
def _compile_pattern(pattern: str, escape: str | None) -> re.Pattern[str]:
    """Превратить шаблон LIKE (% и _) в регулярное выражение."""
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if escape and char == escape and index + 1 < len(pattern):
            # Символ после escape означает сам себя: \% – это знак «%».
            index += 1
            parts.append(re.escape(pattern[index]))
        elif char == "%":
            parts.append(".*")
        elif char == "_":
            parts.append(".")
        else:
            parts.append(re.escape(char))
        index += 1
    return re.compile("".join(parts), re.IGNORECASE | re.DOTALL)


def unicode_like(
    pattern: str | None,
    value: Any,
    escape: str | None = None,
) -> int | None:
    """like(шаблон, значение[, escape]) без учёта регистра для Unicode."""
    if pattern is None or value is None:
        return None
    compiled = _compile_pattern(pattern, escape)
    return int(compiled.fullmatch(str(value)) is not None)


def register_unicode_like(
    sender: Any, connection: Any, **kwargs: Any
) -> None:
    """Подключить unicode_like к только что открытому соединению SQLite."""
    if connection.vendor != "sqlite":
        return
    raw: sqlite3.Connection = connection.connection
    raw.create_function("like", 2, unicode_like, deterministic=True)
    raw.create_function("like", 3, unicode_like, deterministic=True)


def connect_signal() -> None:
    """Подписаться на сигнал открытия соединения с базой данных."""
    connection_created.connect(
        register_unicode_like,
        dispatch_uid="homepage.sqlite_like",
    )
