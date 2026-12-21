import os
from pathlib import Path
from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import IntegrityError
from .depo.veritabani import oturum_ver
from .servisler import isitici, onbellek
from .servisler.hatalar import NEDEN_GIRIN, BulunamadiHatasi, CatismaHatasi, DogrulamaHatasi, KilitliHatasi, KimlikHatasi, YetkiHatasi
from .api import senaryolar, parametreler, malzemeler, gider, urunler, teklifler, fire, import_, disa_aktar, kapasite, satis, karsilastirma, aktarim, gunluk, kiyas, tutarlilik, kimlik, liste, analiz, smm, smm_stok, smm_mizan, stok_devri
from .api import fiyat_egilimi, yonetim, smm_rapor
from .api import duzenleme_kilidi
from .api import onay_ciktisi
from .api import sablonlar
from .api import musavir_excel
from .api import toplu_yukleme
from .api import sistem
from .api.bagimliliklar import kayitli_eslemeleri_bagla, kimlik_denetle


BULUNAMADI_MESAJI = "Aranan sayfa ya da kayıt bulunamadı."


def _hata(kod: int, hata: str, mesaj: str, alanlar: dict | None = None, ayrinti_kodu: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=kod, content={"hata": hata, "mesaj": mesaj, "alanlar": alanlar or {}, "kod": ayrinti_kodu})


YAZMA_YONTEMLERI = ("POST", "PUT", "PATCH", "DELETE")


def onbellegi_temizlemeli_mi(yontem: str, yol: str) -> bool:
    """Yazan /api/v1 istekleri dashboard önbelleğini boşaltır. İstisna: salt okunur POST'lar (`.../hesapla`, fiyat listesi önizlemesi)."""
    if yontem not in YAZMA_YONTEMLERI or not yol.startswith("/api/v1/"):
        return False
    yol = yol.rstrip("/")
    return not (yol.endswith("/hesapla") or yol == "/api/v1/import/fiyat-listesi" or yol.startswith("/api/v1/onay-ciktisi/")
                or yol in ("/api/v1/toplu-yukleme/tani", "/api/v1/toplu-yukleme/esleme/oner")
                or yol == "/api/v1/sablonlar/sorunlu-satirlar.xlsx")


def giris_zorunlu_mu() -> bool:
    """GIRIS_ZORUNLU=0 giriş ekranını kapatır (testler, eski tek kullanıcılı kurulum). Varsayılan: açık."""
    return os.environ.get("GIRIS_ZORUNLU", "1").strip().lower() not in ("0", "false", "hayir")


def uygulama_olustur(oturum_bagimliligi=None, giris_zorunlu: bool | None = None) -> FastAPI:
    app = FastAPI(title="Fiyat Çalışması API", version="0.2.0")
    app.state.giris_zorunlu = giris_zorunlu_mu() if giris_zorunlu is None else giris_zorunlu
    onbellek.temizle()   # yeni uygulama = temiz başlangıç (testlerde uygulamalar arası sızıntı olmaz)

    @app.middleware("http")
    async def _onbellek_gecersiz_kil(request: Request, call_next):
        try:
            return await call_next(request)
        finally:   # hata yanıtında da boşalt: kısmi yazma ihtimaline karşı güvenli taraf
            if onbellegi_temizlemeli_mi(request.method, request.url.path):
                onbellek.temizle()
                isitici.yazma_sonrasi(str(request.base_url))   # arka planda yeniden hesapla: kullanıcı dashboard'u soğuk bulmasın
    kokenler = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=kokenler, allow_methods=["*"], allow_headers=["*"])
    # Giriş ekranının uçları (giriş, çıkış, ben, şifre) denetimsiz; diğer tüm uçlar oturum ve rol denetiminden geçer.
    app.include_router(kimlik.acik_router, prefix="/api/v1")
    # Her uçta: oturum / rol denetimi + kullanıcının kaydettiği sütun eşlemelerinin (tembel) bağlanması; Excel okuyan her uç aynı ortak
    # eşleştiriciyi kullandığı için bağlam tek yerden kurulur. Sorgu yalnız başlığı adla tanınmayan bir dosya okunurken çalışır.
    ortak = [Depends(kimlik_denetle), Depends(kayitli_eslemeleri_bagla, scope="function")]
    for r in (senaryolar, parametreler, malzemeler, gider, urunler, teklifler, fire, import_, disa_aktar, kapasite, satis, karsilastirma, aktarim, gunluk, kiyas, tutarlilik, kimlik, liste, analiz, smm, smm_stok, smm_mizan, stok_devri,
              fiyat_egilimi, yonetim, smm_rapor):
        app.include_router(r.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(duzenleme_kilidi.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(onay_ciktisi.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(sablonlar.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(musavir_excel.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(toplu_yukleme.router, prefix="/api/v1", dependencies=ortak)
    app.include_router(sistem.router, prefix="/api/v1", dependencies=ortak)
    if oturum_bagimliligi is not None:
        app.dependency_overrides[oturum_ver] = oturum_bagimliligi

    @app.exception_handler(BulunamadiHatasi)
    async def _404(_: Request, e: BulunamadiHatasi):
        return _hata(404, "bulunamadi", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(DogrulamaHatasi)
    async def _422(_: Request, e: DogrulamaHatasi):
        return _hata(422, "dogrulama", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(RequestValidationError)
    async def _422b(_: Request, e: RequestValidationError):
        hatalar = e.errors()
        alanlar = {".".join(str(p) for p in x["loc"]): x["msg"] for x in hatalar}
        if hatalar and all(x["loc"] and x["loc"][-1] == "neden" for x in hatalar):   # yalnız neden eksik/boş: okunur tek mesaj
            return _hata(422, "dogrulama", NEDEN_GIRIN, alanlar)
        return _hata(422, "dogrulama", "Girilen bilgilerde hata var; işaretli alanları düzeltip yeniden deneyin.", alanlar)

    @app.exception_handler(KimlikHatasi)
    async def _401(_: Request, e: KimlikHatasi):
        return _hata(401, "giris", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(YetkiHatasi)
    async def _403(_: Request, e: YetkiHatasi):
        return _hata(403, "yetki", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(KilitliHatasi)
    async def _409k(_: Request, e: KilitliHatasi):
        return _hata(409, "kilitli", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(CatismaHatasi)
    async def _409c(_: Request, e: CatismaHatasi):
        return _hata(409, "catisma", e.mesaj, e.alanlar, e.kod)

    @app.exception_handler(IntegrityError)   # oturum_ver oturumu zaten geri alır
    async def _409(_: Request, e: IntegrityError):
        return _hata(409, "cakisma", "Bu kayıt var olan bir kayıtla çakışıyor: aynı kod zaten var ya da kayıt başka bir kayda bağlı.")

    @app.exception_handler(StarletteHTTPException)   # bilinmeyen adres (404) ve desteklenmeyen yöntem (405): {"detail": ...} yerine ortak biçim
    async def _http(_: Request, e: StarletteHTTPException):
        if e.status_code == 404:
            return _hata(404, "bulunamadi", BULUNAMADI_MESAJI)
        if e.status_code == 405:
            return _hata(405, "yontem", "Bu işlem burada yapılamaz.")
        return _hata(e.status_code, "http", str(e.detail) if e.detail else "İstek tamamlanamadı.")

    @app.exception_handler(Exception)        # yığın izi yanıta sızmaz
    async def _500(_: Request, e: Exception):
        return _hata(500, "sunucu", "Beklenmeyen bir hata oluştu. Yeniden deneyin; sürerse sistem sorumlusuna bildirin.")
    _arayuzu_bagla(app)
    return app


ARAYUZ_DIZINI = Path(os.environ.get("ARAYUZ_DIZINI", Path(__file__).resolve().parents[1] / "frontend" / "dist"))


def _arayuzu_bagla(app: FastAPI) -> None:
    """Üretim derlemesi (frontend/dist) varsa aynı sunucudan sunulur: http://<sunucu>:8000/ tek adres, Vite dev sunucusu gerekmez.
    /api/* yolları router'larda; diğer yollar dosyaysa dosya, değilse index.html (tarayıcı yönlendirmesi SPA'da çözülür).
    dist yoksa (yalnız API kullanımı, testler) hiçbir şey bağlanmaz."""
    index = ARAYUZ_DIZINI / "index.html"
    if not index.is_file():
        return
    app.mount("/assets", StaticFiles(directory=ARAYUZ_DIZINI / "assets"), name="arayuz-assets")

    @app.get("/{yol:path}", include_in_schema=False)
    async def _arayuz(yol: str):
        if yol.startswith("api/"):
            return _hata(404, "bulunamadi", BULUNAMADI_MESAJI)
        aday = (ARAYUZ_DIZINI / yol) if yol else index
        if yol and aday.is_file() and aday.resolve().is_relative_to(ARAYUZ_DIZINI.resolve()):
            return FileResponse(aday)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = uygulama_olustur()   # uvicorn backend.uygulama:app
