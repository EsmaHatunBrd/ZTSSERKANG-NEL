"""Motor dataclass'ları ile JSON snapshot arasında dönüşüm. Decimal -> str, date -> ISO."""
import types
import typing
from dataclasses import MISSING, fields, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal


def decimal_str(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    if is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: decimal_str(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, dict):
        return {str(k): decimal_str(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [decimal_str(v) for v in obj]
    return obj


def zaman_iso(zaman: datetime | None) -> str | None:
    """Saklanan zaman damgası UTC'dir (SQLite saat dilimi tutmaz); ISO çıktı her zaman +00:00 ofsetli."""
    if zaman is None:
        return None
    if zaman.tzinfo is None:
        zaman = zaman.replace(tzinfo=timezone.utc)
    return zaman.isoformat()


dataclass_to_dict = decimal_str


def _tipe_cevir(tip, v):
    """Snapshot değeri -> alan tipi (Decimal, Decimal | None, dict[..], tuple[.., ...], iç içe dataclass); diğerleri olduğu gibi."""
    if v is None:
        return None
    if tip is Decimal:
        return Decimal(str(v))
    koken, argumanlar = typing.get_origin(tip), typing.get_args(tip)
    if koken in (types.UnionType, typing.Union):
        dolu = [a for a in argumanlar if a is not type(None)]
        return _tipe_cevir(dolu[0], v) if len(dolu) == 1 else v
    if koken is dict and argumanlar:
        return {_tipe_cevir(argumanlar[0], k): _tipe_cevir(argumanlar[1], x) for k, x in v.items()}
    if koken is tuple and argumanlar:
        return tuple(_tipe_cevir(argumanlar[0], x) for x in v)
    if isinstance(tip, type) and is_dataclass(tip):
        return dataclass_coz(tip, v)
    return v


def dataclass_coz(sinif, d: dict):
    """`decimal_str` ile saklanmış sözlükten motor dataclass'ını geri kurar (Decimal metinleri Decimal'e). Sözlükte olmayan alan varsayılanını
    alır (eski kayıtlarda sonradan eklenen alanlar); varsayılanı olmayan alan eksikse KeyError. Bilinmeyen anahtarlar atılır."""
    deger = {}
    for f in fields(sinif):
        if f.name in d:
            deger[f.name] = _tipe_cevir(f.type, d[f.name])
        elif f.default is MISSING and f.default_factory is MISSING:
            raise KeyError(f.name)
    return sinif(**deger)
