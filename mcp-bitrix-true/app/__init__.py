# Гарантируем, что имя `Any` доступно при eval() строковых аннотаций Pydantic
# в модулях, где могли забыть сделать `from typing import Any`.
# Это решает ошибку `PydanticUndefinedAnnotation: name 'Any' is not defined`.
import builtins as _builtins
from typing import Any as _Any

# Экспортируем в пространство builtins, если ещё не объявлено
if not hasattr(_builtins, "Any"):
    _builtins.Any = _Any  # type: ignore[attr-defined]
