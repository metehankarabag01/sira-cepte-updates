# GitHub güncellemeleri

Durum: kod ve doğrulama akışı hazırdır; GitHub hesabı bağlanmadığından depo henüz oluşturulmadı. Mevcut APK 2.0.2+40 olarak korunur. Bu dosyalar kendi başlarına sürüm artırmaz veya yayın yapmaz.

Önerilen depo: hesabınız altında herkese açık `sira-cepte-updates`. Yalnız `updates/`, `.github/workflows/publish-approved.yml` ve bu deponun README dosyası yüklenir. Uygulamanın tam kaynak kodu, sunucu ayarları, veritabanı, hesap bilgileri, key.properties veya JKS dosyası bu depoya yüklenmez. APK zaten indirme sitesinden herkese açıktır.

GitHub bağlantısından sonra deponun `production` ortamına zorunlu yönetici onayı ve yalnız varsayılan dal kuralı eklenir. Depo ayarlarında release immutability etkinleştirilmesi önerilir. Workflow yalnız elle çalışır; push/tag olayları yayın tetiklemez. İş akışı dosyası tek başına GitHub ortam korumalarını oluşturmaz.

Sunucu `/etc/sira-cepte.env` dosyasına `SIRA_GITHUB_REPOSITORY=HESAP/sira-cepte-updates` eklenip servis yeniden başlatılır. Herkese açık sürümlerin okunması için GitHub şifresi/token gerekmez. GitHub erişilemezse sunucu doğrulama hatası verir; yanlış biçimde “güncel” sonucu döndürmez.

Sahibi yeni sürüm istediğinde:

1. İstenen sürüm adı/kodu pubspec.yaml üzerinde elle belirlenir. Kod mevcut yayından büyük olmalıdır; şu anda taban 40. APK aynı korunan JKS ile derlenir.
2. Python bağımlılıklarını `python -m pip install -r updates/requirements.txt` ile kurun. Java 17 ve Android SDK build-tools 36.0.0 gerekir.
3. Yeni APK için yerel doğrulanmış dosyalar hazırlayın:

```powershell
python updates/prepare_release.py --apk YENI_APK --sdk ANDROID_SDK --java JAVA_EXE --signing-properties mobile/android/key.properties --notes-file SURUM_NOTLARI.txt --output YENI_KLASOR
```

`--upload-draft --repository HESAP/sira-cepte-updates` eklenirse, ortamdan alınan `GH_TOKEN` ile **yayımlanmamış taslak** yüklenir. Token yalnız bu depoda Contents write kapsamına sahip olmalıdır. Şifreyi komut satırına veya sohbete yazmayın. İmza anahtarı yerelde kalır; GitHub Actions'a yüklenmez.

4. Taslakta tam olarak `SiraCepte.apk`, `release.json`, `SHA256SUMS.txt` bulunur. Yayın için Actions → Publish explicitly approved release iş akışına tag ve `PUBLISH <tag>` yazılır; varsa `production` onayı da tamamlanır. Yerel alternatif `publish_draft.py --repository ... --tag ... --confirm "PUBLISH ..." --sdk ...` komutudur. Bu adım açık yayın talimatından önce çalıştırılmaz.

Yayın aracı taslağı yeniden indirip APK'nın paket adı, sürümü, sertifikası, boyutu ve SHA-256 değerini doğrular; imzalı manifesti ve tüm dosyaları karşılaştırır; doğrulama sırasında değişen taslağı reddeder. Sunucu RS256 imzasını sabitlenmiş sertifikayla doğrular, sürüm gerilemesini ve aynı kodla dosya değiştirmeyi reddeder; APK'yı doğruladıktan sonra kendi HTTPS alan adından sunar. Android istemcisi ayrıca manifest imzasını, APK imzasını ve sürümünü kontrol eder; iptal/tekrar deneme ve kurulum izni akışı vardır.

Mevcut yayımlanmış APK temel indiriciye sahiptir. Geliştirilmiş istemci, sahibi sonraki Android sürümünü istediğinde APK'ya dahil olur; sunucu kodunu güncellemek telefondaki APK'yı değiştirmez. Gerçek GitHub uçtan uca yayın/telefon yükseltme testi, hesap bağlandıktan ve yeni sürüm için açık talimat geldikten sonra yapılır. Yerel testler yayın yapmaz.
