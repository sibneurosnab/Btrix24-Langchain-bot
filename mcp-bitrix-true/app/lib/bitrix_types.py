from typing import NotRequired, TypedDict, Union


class FileInfo(TypedDict, total=False):
    """Минимальное описание структуры файла, которую возвращает Bitrix в активности звонка."""

    id: Union[str, int]
    ID: NotRequired[Union[str, int]]
    DOWNLOAD_URL: NotRequired[str]
    # te
