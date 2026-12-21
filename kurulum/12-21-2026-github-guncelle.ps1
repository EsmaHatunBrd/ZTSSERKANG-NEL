<#
.SYNOPSIS
  Tek tıkla güncelleme: GitHub'daki son sürümü (main dalı) çeker, veritabanını yedekler, yeniden derler ve uygulamayı başlatır.

.DESCRIPTION
  Kök klasördeki 12-02-2026-guncelle.bat bu betiği çağırır. Sıra:
    1. Denetim: git var mı, klasör GitHub'dan kopyalanmış mı, elle değiştirilmiş dosya var mı (varsa hiçbir şeye dokunmadan durur).
    2. GitHub'daki son sürüme bakılır. Yeni sürüm yoksa "zaten güncel" der; uygulama kapalıysa başlatır, başka bir şey yapmaz.
    3. Kod son sürüme alınır (yalnız ileri sarma: yerelde GitHub'da olmayan commit varsa durur).
    4. 11-12-2026-guncelle.ps1 çalışır: veritabanı yedeği -> durdur -> bağımlılıklar ve arayüz derlemesi -> başlat.
  veri\ klasörüne (veritabanı), kurulum\ayarlar.env dosyasına ve kullanıcı hesaplarına dokunmaz; bunlar depoda yoktur.
  Betik PowerShell tarafından baştan sona belleğe okunduktan sonra çalışır: güncelleme bu dosyanın kendisini değiştirse de sorun olmaz.

.PARAMETER Dal
  Çekilecek dal. Varsayılan main.

.PARAMETER AyarDosyasi
  Ayar dosyası yolu. Verilmezse kurulum\ayarlar.env.

.PARAMETER GunlukDosyasi
  Verilirse ekrana yazılan her şey bu dosyaya da kaydedilir (uygulama içindeki Güncelle düğmesi verir).

.NOTES
  İnternet gerekir. Çıkış kodları: 0 başarılı (ya da zaten güncel), 1 hata.
#>
param(
    [string]$Dal = 'main',
    [string]$AyarDosyasi = '',
    [string]$GunlukDosyasi = ''
)

. (Join-Path $PSScriptRoot '11-12-2026-ortak.ps1')

function Git-Calistir([string[]]$Argumanlar) {
    # git'i proje kökünde çalıştırır; çıkış kodunu ve çıktı satırlarını döner. git'in bilgi satırları betiği durdurmasın.
    $eski = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    Push-Location -LiteralPath $ProjeKoku
    try {
        $cikti = @(& git @Argumanlar 2>&1 | ForEach-Object { "$_" })
        $kod = $LASTEXITCODE
    } finally {
        Pop-Location
        $ErrorActionPreference = $eski
    }
    return @{ Kod = $kod; Cikti = $cikti }
}

if ($GunlukDosyasi -ne '') {
    try { Start-Transcript -LiteralPath (Join-Path $ProjeKoku $GunlukDosyasi) -Force | Out-Null } catch { Yaz-Uyari "Günlük dosyası açılamadı: $($_.Exception.Message)" }
}

try {
    if ($AyarDosyasi -eq '') { $AyarDosyasi = $VarsayilanAyarDosyasi }

    # ---------- 1. Denetim ----------
    Write-Host ''
    Write-Host '=== 1/4 Denetim ==='
    if ($null -eq (Get-Command git -ErrorAction SilentlyContinue)) {
        throw 'git bulunamadı. git-scm.com adresinden kurun, sonra yeniden deneyin.'
    }
    if ((Git-Calistir @('rev-parse', '--is-inside-work-tree')).Kod -ne 0) {
        throw 'Bu klasör GitHub''dan kopyalanmamış (git deposu değil); bu yüzden kendini güncelleyemez. Klasörü bir kez GitHub''dan kopyalayıp 12-01-2026-gelistirme-kur.bat ile kurun.'
    }
    $degisen = Git-Calistir @('status', '--porcelain', '--untracked-files=no')
    if ($degisen.Kod -ne 0) { throw 'Klasörün durumu okunamadı (git status).' }
    if ($degisen.Cikti.Count -gt 0) {
        Yaz-Hata 'Bu klasörde elle değiştirilmiş dosyalar var; güncelleme BAŞLATILMADI (hiçbir şeye dokunulmadı):'
        $degisen.Cikti | Select-Object -First 20 | ForEach-Object { Write-Host "    $_" }
        throw 'Değişiklikleri geri alın ya da geliştiriciye bildirin, sonra yeniden deneyin.'
    }
    $once = (Git-Calistir @('rev-parse', '--short', 'HEAD')).Cikti | Select-Object -First 1
    Yaz-Bilgi "Kurulu sürüm: $once"

    # ---------- 2. Son sürüme bak ----------
    Write-Host ''
    Write-Host '=== 2/4 GitHub''daki son sürüm ==='
    $cek = Git-Calistir @('fetch', '--quiet', 'origin', $Dal)
    if ($cek.Kod -ne 0) {
        $cek.Cikti | Select-Object -First 8 | ForEach-Object { Write-Host "    $_" }
        throw 'GitHub''a ulaşılamadı. İnternet bağlantısını (depo gizliyse GitHub girişini) kontrol edin.'
    }
    $hedef = "origin/$Dal"
    $son = (Git-Calistir @('rev-parse', '--short', $hedef)).Cikti | Select-Object -First 1
    $tamOnce = (Git-Calistir @('rev-parse', 'HEAD')).Cikti | Select-Object -First 1
    $tamSon = (Git-Calistir @('rev-parse', $hedef)).Cikti | Select-Object -First 1
    $aktifDal = (Git-Calistir @('rev-parse', '--abbrev-ref', 'HEAD')).Cikti | Select-Object -First 1

    if ($tamOnce -eq $tamSon) {
        Yaz-Bilgi "Zaten güncel (sürüm $once). Yeniden derleme yapılmadı."
        $ayarlar = Ayarlari-Oku $AyarDosyasi
        $port = [int](Ayar $ayarlar 'PORT' '8000')
        if (@(Port-Dinleyenler $port).Count -eq 0 -and (Test-Path -LiteralPath $AyarDosyasi)) {
            Yaz-Bilgi 'Uygulama kapalı; başlatılıyor.'
            $kod = Betik-Calistir '11-12-2026-baslat.ps1' @{ AyarDosyasi = $AyarDosyasi }
            if ($kod -ne 0) { throw 'Sunucu başlatılamadı.' }
        }
        exit 0
    }
    if ((Git-Calistir @('merge-base', '--is-ancestor', 'HEAD', $hedef)).Kod -ne 0) {
        throw "Bu klasörde GitHub'daki $Dal dalında olmayan commit'ler var (geliştirme klasörü olabilir); otomatik güncelleme yapılmadı."
    }
    $yenilikler = Git-Calistir @('log', '--format=%ad  %s', '--date=format:%d.%m.%Y', "HEAD..$hedef")
    Yaz-Bilgi "Yeni sürüm: $son ($($yenilikler.Cikti.Count) değişiklik)"
    $yenilikler.Cikti | Select-Object -First 10 | ForEach-Object { Write-Host "    $_" }
    if ($yenilikler.Cikti.Count -gt 10) { Write-Host "    ... ve $($yenilikler.Cikti.Count - 10) değişiklik daha" }

    # ---------- 3. Kodu son sürüme al ----------
    Write-Host ''
    Write-Host '=== 3/4 Kod güncelleniyor ==='
    if ($aktifDal -ne $Dal) {
        $gec = Git-Calistir @('checkout', '--quiet', $Dal)
        if ($gec.Kod -ne 0) {
            $gec.Cikti | Select-Object -First 8 | ForEach-Object { Write-Host "    $_" }
            throw "$Dal dalına geçilemedi; kod değiştirilmedi."
        }
    }
    $sar = Git-Calistir @('merge', '--ff-only', '--quiet', $hedef)
    if ($sar.Kod -ne 0) {
        $sar.Cikti | Select-Object -First 12 | ForEach-Object { Write-Host "    $_" }
        throw 'Kod güncellenemedi (yukarıdaki dosyalar engelliyor olabilir). Veritabanına ve çalışan uygulamaya dokunulmadı.'
    }
    Yaz-Bilgi "Kod güncellendi: $once -> $son"

    # ---------- 4. Yedek, derleme, yeniden başlatma ----------
    Write-Host ''
    Write-Host '=== 4/4 Yedek, derleme ve yeniden başlatma (birkaç dakika sürer) ==='
    if (Test-Path -LiteralPath $AyarDosyasi) {
        $kod = Betik-Calistir '11-12-2026-guncelle.ps1' @{ AyarDosyasi = $AyarDosyasi }
        if ($kod -ne 0) { throw "Kod $son sürümüne alındı ama derleme / başlatma tamamlanamadı; yukarıdaki hataya bakın ve yeniden deneyin." }
    } else {
        # İlk kurulum: ayar dosyası şablondan oluşur; yalnız bu bilgisayar ve giriş zorunlu olacak biçimde ayarlanır.
        $kod = Betik-Calistir '11-12-2026-kur.ps1' @{ OzetYok = $true }
        if ($kod -ne 0) { throw 'Kurulum tamamlanamadı; yukarıdaki hataya bakın.' }
        if (Test-Path -LiteralPath $AyarDosyasi) {
            $t = Get-Content -LiteralPath $AyarDosyasi -Encoding UTF8
            $t = $t -replace '^HOST=.*$', 'HOST=127.0.0.1' -replace '^GIRIS_ZORUNLU=.*$', 'GIRIS_ZORUNLU=1'
            Set-Content -LiteralPath $AyarDosyasi -Value $t -Encoding UTF8
        }
        $kod = Betik-Calistir '11-12-2026-baslat.ps1' @{ AyarDosyasi = $AyarDosyasi }
        if ($kod -ne 0) { throw 'Sunucu başlatılamadı.' }
    }

    Write-Host ''
    Yaz-Bilgi "Güncelleme tamam: $once -> $son"
    exit 0
} catch {
    Yaz-Hata $_.Exception.Message
    exit 1
}
