"""Relógio único do projeto: 'agora' sempre no horário de Brasília."""
from datetime import datetime

FUSO = "America/Sao_Paulo"


def agora() -> datetime:
    """Data/hora atual em Brasília, sem informação de fuso (compatível com os datetimes do
    banco). Se o tzdata não estiver disponível, usa o relógio local."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(FUSO)).replace(tzinfo=None)
    except Exception:  # noqa: BLE001 - sem tzdata (ex.: Windows sem o pacote)
        return datetime.now()
