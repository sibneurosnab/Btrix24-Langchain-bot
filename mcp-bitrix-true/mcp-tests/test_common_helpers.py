# Test file for common helper functions.
from app.mcp_tools.common_helpers import remove_empty_uf_fields


def test_remove_empty_uf_fields_removes_empty_string():
    """Проверяет, что поле с пустым строковым значением удаляется."""
    data = {"ID": "1", "TITLE": "My Deal", "UF_CRM_123": ""}
    expected = {"ID": "1", "TITLE": "My Deal"}
    assert remove_empty_uf_fields(data) == expected


def test_remove_empty_uf_fields_removes_none():
    """Проверяет, что поле со значением None удаляется."""
    data = {"ID": "1", "TITLE": "My Deal", "UF_CRM_456": None}
    expected = {"ID": "1", "TITLE": "My Deal"}
    assert remove_empty_uf_fields(data) == expected


def test_remove_empty_uf_fields_removes_empty_list():
    """Проверяет, что поле с пустым списком удаляется."""
    data = {"ID": "1", "TITLE": "My Deal", "UF_CRM_789": []}
    expected = {"ID": "1", "TITLE": "My Deal"}
    assert remove_empty_uf_fields(data) == expected


def test_remove_empty_uf_fields_keeps_non_empty_values():
    """Проверяет, что непустые UF-поля и обычные поля остаются на месте."""
    data = {
        "ID": "2",
        "TITLE": "Another Deal",
        "UF_CRM_1": "some value",
        "UF_CRM_2": ["a", "b"],
        "UF_CRM_3": 0,  # 0 - это непустое значение
        "MY_FIELD": "test",
    }
    # Ожидаем, что функция вернет словарь без изменений
    assert remove_empty_uf_fields(data) == data


def test_remove_empty_uf_fields_does_not_touch_non_uf_fields():
    """Проверяет, что поля, не начинающиеся с UF_CRM_, не затрагиваются."""
    data = {"MY_CUSTOM_FIELD": "", "ANOTHER_FIELD": None}
    # Ожидаем, что функция вернет словарь без изменений
    assert remove_empty_uf_fields(data) == data


def test_remove_empty_uf_fields_with_empty_dict():
    """Проверяет корректную работу с пустым словарем."""
    assert remove_empty_uf_fields({}) == {}
