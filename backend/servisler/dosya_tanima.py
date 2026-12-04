"""Toplu yükleme: bir Excel dosyasının NE olduğunu ve hangi ekrana gideceğini söyler. Hiçbir şey yazmaz, satırları yorumlamaz.

Tanıma dosya adına değil içeriğe bakar (şablon kimliği, sayfa adları, başlık satırı). Sıra, en kesin işaretten en zayıfa doğrudur:
şablon kimliği -> Canias ürün ağacı raporları -> Canias alım / satış / stok raporları -> tüm kitaplar (sayfa adları) -> başlık adlarıyla
düz tablolar -> kullanıcının kaydettiği sütun eşlemesiyle düz tablolar -> akıllı eşlemeyle düz tablolar (yalnız TEK aday varsa). Hiçbiri uymazsa dosya 'tanınmadı' döner; görülen sayfalar ve
başlıklar yanıtta yer alır.

Yükleme bu modülde yapılmaz: arayüz, dönen `yukleme` tarifine göre ilgili ekranın mevcut önizleme / yükleme uçlarını çağırır."""
from __future__ import annotations

from . import excel_ortak as eo
from . import smm_canias_okuyucu as co
from . import smm_excel_okuyucu as sx
from . import urun_agaci_finallist as fl
from .excel_ortak import Alan, baslik_anahtari
from .hatalar import DogrulamaHatasi, ServisHatasi

MAKS_BAYT = 60 * 1024 * 1024
BASLIK_ARAMA = 30

# ekran anahtarı -> (kullanıcıya gösterilen yer, alan). Arayüz anahtarı kendi rotasına çevirir.
EKRANLAR = {
    "smm_receteler": ("Maliyet Muhasebesi › Reçeteler", "smm"),
    "smm_veri": ("Maliyet Muhasebesi › Veri Girişi", "smm"),
    "smm_donemler": ("Maliyet Muhasebesi › Dönemler › SMM Excel'inden yükle", "smm"),
    "veri_aktar_kitap": ("Fiyat Çalışması › Veri Aktar › Tüm çalışma kitabı", "fiyat"),
    "veri_aktar_satin_alma": ("Fiyat Çalışması › Veri Aktar › Satın alma fiyat listesi", "fiyat"),
    "malzeme_fiyatlari": ("Fiyat Çalışması › Malzeme Fiyatları › Fiyat listesi yükle", "fiyat"),
    "veri_aktar_uretim": ("Fiyat Çalışması › Veri Aktar › Üretim adetleri", "fiyat"),
    "veri_aktar_gider": ("Fiyat Çalışması › Veri Aktar › Gider dağıtım", "fiyat"),
    "veri_aktar_recete": ("Fiyat Çalışması › Veri Aktar › Ürün reçetesi", "fiyat"),
    "veri_aktar_stok": ("Fiyat Çalışması › Veri Aktar › Stokta kalan", "fiyat"),
    "satis_gecmisi": ("Fiyat Çalışması › Satış Geçmişi", "fiyat"),
    "liste_calismasi": ("Fiyat Çalışması › Analiz › Liste çalışması", "fiyat"),
}
# şablon kimliği (excel_ortak.SABLONLAR) -> (tür, ekran, SMM kaynağı)
SABLON_HEDEFI = {
    "satin_alma_fiyat_listesi": ("satin_alma", "veri_aktar_satin_alma", None), "malzeme_fiyat_listesi": ("fiyat_listesi", "malzeme_fiyatlari", None),
    "uretim_adetleri": ("uretim_adetleri", "veri_aktar_uretim", None), "gider_dagitim": ("gider_dagitim", "veri_aktar_gider", None),
    "urun_recetesi": ("urun_recetesi", "veri_aktar_recete", None), "stokta_kalan": ("stokta_kalan", "veri_aktar_stok", None),
    "satis_gecmisi": ("satis_gecmisi", "satis_gecmisi", None), "liste_fiyatlari": ("liste_fiyatlari", "liste_calismasi", None),
    "canias_urun_agaci": ("urun_agaci", "smm_receteler", None),
    "smm_alim_satis": ("smm_kaynak", "smm_veri", "alim"), "smm_iadeler": ("smm_kaynak", "smm_veri", "iade"),
    "smm_uretim": ("smm_kaynak", "smm_veri", "uretim"), "smm_sayim": ("smm_kaynak", "smm_veri", "sayim"),
    "smm_sahit_numune": ("smm_kaynak", "smm_veri", "sahit"), "smm_gider_mizani": ("smm_kaynak", "smm_veri", "gider_mizan"),
    "smm_stok_mizani": ("smm_kaynak", "smm_veri", "stok_mizan"),
}
# Bu sayfadan (Dosya Yükle) yüklenebilen türler. Diğerleri tanınır ve kendi ekranına yönlendirilir: tüm kitaplar yeni çalışma / dönem
# açar; ürün reçetesi (şablon 05) ürün başına bir sayfadır ve kendi seçim / onay akışı vardır.
BURADAN = frozenset({"urun_agaci", "smm_kaynak", "satin_alma", "fiyat_listesi", "uretim_adetleri", "gider_dagitim", "stokta_kalan", "satis_gecmisi", "liste_fiyatlari"})
# tür -> yüklemek için kullanıcının seçmesi / girmesi gerekenler (arayüz bunları satırda ya da sayfanın üstünde sorar)
GEREKEN = {"satin_alma": ("calisma", "gecerlilik_basi", "neden"), "fiyat_listesi": ("calisma", "gecerlilik_basi", "neden"),
           "uretim_adetleri": ("calisma", "neden"), "gider_dagitim": ("calisma", "neden"), "stokta_kalan": ("calisma", "neden"), "satis_gecmisi": (), "liste_fiyatlari": ()}
FIYAT_KITABI_SAYFALARI = ("S.ALMA BF", "Gider Dağıtım", "Üretim Adetleri")
SMM_KITABI_SAYFALARI = ("DBS", "HM-YM ALIŞ SATIŞ", "DSS", "TABLO")


def _sonuc(dosya: str, tur: str, ad: str, ekran: str, *, kaynak: str | None = None, bicim: str | None = None, buradan: bool = False,
           notlar: list[str] | None = None, secenekler: list[dict] | None = None, tahminli: bool = False, okuyucu: str | None = None) -> dict:
    """`tahminli`: sütunlar akıllı tahminle tanındı (kullanıcı onaylamadan yüklenmez). `okuyucu`: düz tabloda okuyucu kimliği
    (arayüz eşleme penceresini bununla açar)."""
    ekran_adi, alan = EKRANLAR[ekran]
    if kaynak:
        from .smm_veri_servisi import KAYNAKLAR
        ekran_adi = f"{ekran_adi} › {KAYNAKLAR[kaynak]['ad']}"
    yukleme = None
    if buradan:   # bu sayfadan yüklenebilenler: arayüz mevcut uçları bu tarife göre çağırır
        tip = {"urun_agaci": "smm_recete", "smm_kaynak": "smm_kaynak"}.get(tur, tur)   # Fiyat Çalışması türlerinde tip = tür
        yukleme = {"tip": tip, "kaynak": kaynak if tip == "smm_kaynak" else None}
    gereken = []
    if yukleme:
        gereken = ["donem"] if yukleme["tip"] == "smm_kaynak" else list(GEREKEN.get(tur, ()))
    return {"dosya": dosya, "taninan": True, "tur": tur, "ad": ad, "bicim": bicim, "alan": alan, "ekran": ekran, "ekran_adi": ekran_adi,
            "kaynak": kaynak, "yukleme": yukleme, "gereken": gereken,
            "notlar": list(notlar or []), "secenekler": list(secenekler or []), "neden": None, "sayfalar": [], "basliklar": [], "eslenebilir": False,
            "tahminli": tahminli, "okuyucu": okuyucu}


def _taninmadi(dosya: str, neden: str, sayfalar: list[str] | None = None, basliklar: list[str] | None = None,
               eslenebilir: bool = False) -> dict:
    """`eslenebilir`: dosyada okunabilir bir tablo var; kullanıcı sütunları elle eşleyebilir (arayüz "Sütunları eşle" düğmesini gösterir)."""
    return {"dosya": dosya, "taninan": False, "tur": None, "ad": None, "bicim": None, "alan": None, "ekran": None, "ekran_adi": None,
            "kaynak": None, "yukleme": None, "gereken": [], "notlar": [], "secenekler": [], "neden": neden,
            "sayfalar": list(sayfalar or []), "basliklar": list(basliklar or []), "eslenebilir": eslenebilir, "tahminli": False, "okuyucu": None}


def _sayfa_var(wb, adlar: tuple[str, ...]) -> int:
    mevcut = {baslik_anahtari(a) for a in wb.sheetnames}
    return sum(1 for a in adlar if baslik_anahtari(a) in mevcut)


def _ilk_satirlar(ws, n: int = BASLIK_ARAMA + eo.ORNEK_SATIR) -> list[list]:
    return [list(r) for r in ws.iter_rows(max_row=n, values_only=True)]


def _duz_tablo_adaylari() -> list[tuple[str, str, str, str | None, list[Alan], tuple[str, ...], str]]:
    """(tür, görünen ad, ekran, SMM kaynağı, alanlar, sayfa adları, okuyucu kimliği): başlık adlarıyla tanınan düz tablolar.
    Okuyucu kimliği, kayıtlı sütun eşlemesinin (servisler/dosya_eslemesi) anahtarıdır; okuyucuların kendi geçtiği kimlikle aynıdır."""
    from . import aktarim_servisi as ak, import_servisi as imp, liste_servisi as ls, satis_okuyucu as so, smm_recete_servisi as sr
    from . import smm_veri_servisi as sv, stok_devri_servisi as sd
    out = [("urun_agaci", "Canias ürün ağacı dökümü (TBLRESULT)", "smm_receteler", None, sr.TANIM.alanlar, sr.TANIM.sayfalar, sr.TANIM.okuyucu)]
    for kaynak, t in sv.TANIMLAR.items():
        if kaynak != "stok_mizan":   # gider ve stok mizanı aynı sütunları taşır; hesap kodlarına bakılarak ayrılır (bkz. _mizan_turu)
            out.append(("smm_kaynak", f"SMM · {t.ad}", "smm_veri", kaynak, t.alanlar, t.sayfalar + sv.TANIMLAR["stok_mizan"].sayfalar
                        if kaynak == "gider_mizan" else t.sayfalar, t.okuyucu))
    out += [
        ("satin_alma", "Satın alma fiyat listesi", "veri_aktar_satin_alma", None, imp.salma_alanlari(True), ("S.ALMA BF", "SALMA BF"), "satin_alma"),
        ("uretim_adetleri", "Üretim adetleri", "veri_aktar_uretim", None, ak.uretim_alanlari(), (ak.SAYFA_URETIM, "Uretim Adetleri"), "uretim_adetleri"),
        ("stokta_kalan", "Stokta kalan", "veri_aktar_stok", None,
         [Alan(a, (a,) + sd.ESANLAMLAR.get(a, ()), zorunlu=a in sd.ZORUNLU_SUTUNLAR) for a in sd.SUTUNLAR], ("Stokta Kalan", "Stok Devri"), "stokta_kalan"),
        ("satis_gecmisi", "Satış geçmişi", "satis_gecmisi", None, [Alan(b, (b,) + so.ESANLAMLAR.get(b, ())) for b in so.BASLIKLAR], (), "satis_gecmisi"),
        ("liste_fiyatlari", "Liste fiyatları", "liste_calismasi", None,
         [Alan(b, (b,) + so.ESANLAMLAR.get(b, ()), zorunlu=b not in ls.ISTEGE_BAGLI) for b in ls.BASLIKLAR], (), "liste_fiyatlari"),
    ]
    return out


def _mizan_turu(satirlar: list[list], e: eo.Eslesme) -> str:
    """Hesap kodlarının çoğu 15 ile başlıyorsa stok mizanı, değilse gider mizanı (720 / 730)."""
    i = e.sutun.get("hesap")
    kodlar = [str(r[i]).strip() for r in satirlar[e.satir:] if i is not None and i < len(r) and r[i] not in (None, "")]
    stok = sum(1 for k in kodlar if k.startswith("15"))
    return "stok_mizan" if kodlar and stok * 2 > len(kodlar) else "gider_mizan"


def _duz_tablo(dosya: str, wb) -> dict | None:
    adaylar = _duz_tablo_adaylari()
    # Malzeme fiyat listesi satın alma listesiyle aynı sütunları taşır; başlıktan ayrılamaz. Yalnız kullanıcı o ekran için eşleme
    # kaydetmişse (kayıtlı eşleme aşaması) aday olur.
    from .import_servisi import salma_alanlari
    fiyat_listesi = ("fiyat_listesi", "Malzeme fiyat listesi", "malzeme_fiyatlari", None, salma_alanlari(False), ("S.ALMA BF", "SALMA BF"),
                     "fiyat_listesi")
    sayfalar = [(a, _ilk_satirlar(wb[a])) for a in sx.veri_sayfalari(wb)]
    # önce başlık adları birebir; hiçbiri uymazsa kullanıcının kaydettiği eşleme; o da yoksa akıllı eşleme (yalnız TEK aday varsa kabul)
    for asama in ("ad", "kayitli", "akilli"):
        uyan = []
        for tur, ad, ekran, kaynak, alanlar, sayfa_adlari, okuyucu in adaylar + ([fiyat_listesi] if asama == "kayitli" else []):
            for sayfa, satirlar in sayfalar:
                if asama == "kayitli":
                    e = eo.kayitli_eslestir(satirlar, alanlar, okuyucu, esler=False)   # yalnız eşlemenin kaydedildiği ekran
                    if e is None:
                        continue
                    tahminler = list(e.tahminler)
                else:
                    try:
                        e = eo.baslik_satirini_bul(satirlar, alanlar, akilli=asama == "akilli")
                    except DogrulamaHatasi:
                        continue
                    tahminler = eo.tahminleri_al() if asama == "akilli" else []
                if kaynak == "gider_mizan":
                    kaynak = _mizan_turu(satirlar, e)
                    from .smm_veri_servisi import TANIMLAR
                    ad = f"SMM · {TANIMLAR[kaynak].ad}"
                sayfa_uyuyor = baslik_anahtari(sayfa) in {baslik_anahtari(x) for x in sayfa_adlari}
                uyan.append((tur, ad, ekran, kaynak, tahminler, sayfa_uyuyor, okuyucu))
                break
        eo.tahminleri_al()
        eo.akilli_tahmin_var_mi()
        if not uyan:
            continue
        adli = [u for u in uyan if u[5]]   # sayfa adı da tutan aday varsa o kesindir
        kesin = adli[0] if len(adli) == 1 else (uyan[0] if len(uyan) == 1 else None)
        if kesin is None and asama == "akilli":
            # Adından (kısaltma, yazım hatası) tanınan aday, yalnız içerikten tanınan adaya üstündür: 'MalzmeKodu / Üretm Miktarı'
            # başlıklı dosya üretim dosyasıdır; kod + sayı içerdiği için sayım ya da şahit numuneye de "uyması" onu belirsiz yapmaz.
            adindan = [u for u in uyan if u[4] and not any("içeriğinden" in t for t in u[4])]
            if len(adindan) == 1:
                kesin = adindan[0]
        if kesin is not None:
            tur, ad, ekran, kaynak, tahminler, _, okuyucu = kesin
            return _sonuc(dosya, tur, ad, ekran, kaynak=kaynak, bicim="tablo", buradan=tur in BURADAN, notlar=tahminler,
                          tahminli=asama == "akilli", okuyucu=okuyucu)
        # başlıklar birden çok türe uyuyor: hedef kendiliğinden seçilmez, kullanıcı ilgili ekrandan yükler
        tur, ad, ekran, kaynak, _, _, _ = uyan[0]
        return _sonuc(dosya, tur, ad, ekran, kaynak=kaynak, bicim="tablo", buradan=False,
                      notlar=["Bu dosyanın başlıkları birden çok veri türüne uyuyor; doğru ekranı seçip oradan yükleyin."],
                      secenekler=[{"ad": u[1], "ekran": u[2], "ekran_adi": EKRANLAR[u[2]][0] + (f" › {u[1].split('· ')[-1]}" if u[3] else "")}
                                  for u in uyan])
    return None


def tani(icerik: bytes, dosya_adi: str) -> dict:
    """Tek dosyanın ne olduğu ve hedefi. Hata fırlatmaz: okunamayan dosya `taninan=False` ve `neden` ile döner."""
    dosya = (dosya_adi or "dosya")[-200:]
    if not icerik:
        return _taninmadi(dosya, "Dosya boş (0 bayt). Doğru dosyayı seçtiğinizden emin olun; dosya Excel'de açıksa kaydedip kapatın.")
    if not (dosya.lower().endswith((".xlsx", ".xlsm")) or icerik.startswith(b"PK")):
        return _taninmadi(dosya, "Yalnız .xlsx dosyaları tanınır (.xls ya da .csv ise Excel'de .xlsx olarak kaydedip yeniden deneyin).")
    okunamadi = "Dosya okunamadı (bozuk ya da beklenmeyen yapıda). Excel'de açıp .xlsx olarak yeniden kaydedin ve tekrar deneyin."
    try:
        wb = sx.calisma_kitabi(icerik, MAKS_BAYT)
    except ServisHatasi as e:
        return _taninmadi(dosya, e.mesaj)
    except Exception:   # noqa: BLE001 — bozuk iç yapı (XML vb.): tek dosya, birlikte bırakılan diğerlerinin tanımasını düşürmesin
        return _taninmadi(dosya, okunamadi)
    try:
        return _tani(dosya, wb)
    except ServisHatasi as e:   # tanıyıcılardan biri dosyayı anlaşılır bir nedenle reddetti
        return _taninmadi(dosya, e.mesaj, sx.veri_sayfalari(wb))
    except Exception:   # noqa: BLE001 — bkz. yukarısı
        return _taninmadi(dosya, okunamadi)
    finally:
        eo.tahminleri_al()
        eo.akilli_tahmin_var_mi()
        wb.close()


def _tani(dosya: str, wb) -> dict:
    # 1) bizim şablonumuz: gizli kimlik sayfası
    kimlik = eo.sablon_kimligi_oku(wb)
    if kimlik and kimlik[0] in SABLON_HEDEFI:
        tur, ekran, kaynak = SABLON_HEDEFI[kimlik[0]]
        return _sonuc(dosya, tur, f"Şablon: {eo.SABLONLAR[kimlik[0]]}", ekran, kaynak=kaynak, bicim="sablon",
                      buradan=tur in BURADAN)
    # 2) tüm kitaplar (sayfa adlarından): kendi ekranlarında yüklenir, yeni çalışma / dönem açarlar
    if _sayfa_var(wb, SMM_KITABI_SAYFALARI) >= 3:
        return _sonuc(dosya, "smm_kitabi", "Aylık SMM kitabı (tüm sayfalar)", "smm_donemler", bicim="kitap",
                      notlar=["Bu kitap yeni bir dönem açar; Dönemler ekranından yüklenir."])
    if _sayfa_var(wb, FIYAT_KITABI_SAYFALARI) >= 2:
        return _sonuc(dosya, "fiyat_kitabi", "Fiyat Çalışması kitabı (tüm sayfalar)", "veri_aktar_kitap", bicim="kitap",
                      notlar=["Bu kitap malzeme, fiyat, gider, ürün ve reçeteleri birlikte yükler; Veri Aktar ekranından yüklenir."])
    # 3) Canias ürün ağacı raporu (BOMT05, seviyeli)
    if fl.taniyor_mu(wb):
        # "yalnız dosyadaki ürünler güncellenir" bilgisi önizlemede sayısıyla birlikte gösterilir; burada tekrar edilmez
        return _sonuc(dosya, "urun_agaci", "Canias ürün ağacı raporu (BOMT05 / FINALLIST)", "smm_receteler", bicim="finallist", buradan=True)
    # 4) Canias alım / satış / stok raporları
    r = co.tani(wb)
    if r is not None:
        secenekler = []
        if r.bicim == "satis":
            secenekler.append({"ad": "Satış geçmişi (ürün satış fiyatları)", "ekran": "satis_gecmisi", "ekran_adi": EKRANLAR["satis_gecmisi"][0]})
        if r.bicim == "stok_detay":
            secenekler.append({"ad": "Stokta kalan (devreden ürün stoku)", "ekran": "veri_aktar_stok", "ekran_adi": EKRANLAR["veri_aktar_stok"][0]})
        if r.bicim == "alim_detay":
            secenekler.append({"ad": "Malzeme fiyat güncellemesi (son alış fiyatları)", "ekran": "malzeme_fiyatlari",
                               "ekran_adi": EKRANLAR["malzeme_fiyatlari"][0]})
        return _sonuc(dosya, "smm_kaynak", r.ad, "smm_veri", kaynak=r.kaynak, bicim=r.bicim, buradan=True, secenekler=secenekler)
    # 5) başlık adlarıyla (ve gerekirse akıllı eşlemeyle) düz tablolar
    bulunan = _duz_tablo(dosya, wb)
    if bulunan is not None:
        return bulunan
    sayfalar = sx.veri_sayfalari(wb)
    basliklar: list[str] = []
    eslenebilir = False
    for a in sayfalar[:1]:
        from .dosya_eslemesi import tablo_var_mi
        eslenebilir = tablo_var_mi(_ilk_satirlar(wb[a]))
        for satir in _ilk_satirlar(wb[a], BASLIK_ARAMA):
            dolu = [str(h).strip() for h in satir if h is not None and str(h).strip()]
            if len(dolu) >= 2 and all(isinstance(h, str) for h in satir if h is not None):
                basliklar = dolu[:30]
                break
    return _taninmadi(dosya, "Bu dosyanın hangi veri olduğu anlaşılamadı. Başlık satırındaki sütun adları bilinen hiçbir düzene uymuyor.",
                      sayfalar, basliklar, eslenebilir)
