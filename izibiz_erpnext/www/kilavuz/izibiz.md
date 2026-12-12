# İzibiz Kılavuzu

izibiz_erpnext, ERPNext'i İzibiz özel entegratörüne bağlar: trebelge'nin hazırladığı e-Fatura, e-Arşiv, e-İrsaliye ve irsaliye yanıtlarını İzibiz'e taşır, durumlarını İzibiz'e sorar, gelen belgeleri İzibiz'den alıp trebelge'ye verir. Belgeleri trebelge oluşturur, denetler ve saklar; kayıtlar, durumları ve ERPNext belgeleriyle bağları trebelge'nin **TR GIB Giden e-Belge** ve **TR GIB Gelen e-Belge** kayıtlarındadır (adı ETTN). Gönderme, gelen belgeler, veri kuralları ve özel durumlar için [e-Belge Kılavuzu](/kilavuz/e-belge)'na, ayarlar için [e-Belge Ayarları](/kilavuz/e-belge-ayarlar)'na, alanlar için [Alan Eşlemeleri](/kilavuz/e-belge-eslemeler)'ne bakın.

Eski İzibiz kayıtları (**Izibiz E-Belge**, **Izibiz E-Irsaliye**, **Izibiz Gelen …**) güncellemede durumları, dosyaları, yorumları ve bağlarıyla trebelge kayıtlarına taşınır; eskileri yalnız okunur kalır ve **TR GIB … Kaydını Aç** düğmesiyle yeni kaydı açar.

**Menü:** Uygulamalar ekranında **e-Belge** → sol şeritte **İzibiz**: giden ve gelen e-Belge kayıtları (trebelge), İzibiz Ayarları.

## Kurulum

izibiz_erpnext, trebelge ve trtaxoffices'i gerektirir.

1. `bench --site <site> backup`
2. `bench --site <site> install-app trebelge` (trtaxoffices'i de kurar)
3. `bench --site <site> install-app izibiz_erpnext`
4. `bench restart`

İzibiz Şirket Ayarları'nda **Gönderim Açık** işaretlenene kadar İzibiz hiçbir belgeyi taşımaz.

## İzibiz Şirket Ayarları (Izibiz Company Settings, şirket başına bir kayıt)

| Alan | Ne girilir | Değiştirince ne olur |
| --- | --- | --- |
| Şirket | Ayarın ait olduğu şirket; kayıt adı budur | — |
| Gönderim Açık | Açmak için kullanıcı adı ve şifre gerekir | **Kapatınca** gönderim, durum sorgusu ve gelen belgelerin alınması durur; açınca kaldığı yerden sürer |
| Ortam | Test ya da Production: şirketin kullandığı İzibiz sunucusu | Adresler İzibiz Ayarları'ndan gelir. **Production'da gönderilen her belge yasal belgedir** |
| Kullanıcı Adı / Şifre | İzibiz hesabı; şifre şifreli saklanır | Yanlışsa gönderilen belgeler Hata olur; **Bağlantıyı Test Et** ile deneyin |

Aynı sitede şirketlerden biri canlı, diğeri test sunucusunda çalışabilir.

**Gönderilmiş e-Belgeleri Al ve Eşleştir** (formun üstündeki düğme): İzibiz, şirketin seçilen dönemde gönderdiği e-Fatura ve e-İrsaliyeleri (İzibiz portalında kesilenler dahil) gün gün verir; trebelge her birini ERPNext belgesiyle eşleştirir (e-Belge kılavuzu → Entegratör portalında kesilmiş belgeler). Bir günde İzibiz'in bir seferde verdiği sayı dolarsa o gün eksik kalmış olabilir; Hata Günlüğü'ne yazılır. e-Arşiv faturaları henüz bu yolla alınmaz.

## İzibiz Ayarları (Izibiz Settings, tüm şirketler için tek kayıt)

Test ve canlı ortamın servis adresleri: REST API, oturum servisi (AuthenticationWS), e-Fatura servisi (EInvoiceWS), e-Arşiv servisi ve e-İrsaliye servisi. Alanlar İzibiz'in yayımladığı **tam adreslerle** (servisin yolu dahil) dolu gelir; İzibiz bir adresi değiştirirse burada düzeltilir. Uygulama yalnız bu alanlardaki adresi kullanır, kendisi yol eklemez. Kullanılan ortamın bir adresi boşaltılırsa o servis çağrılmaz ve eksik adres bildirilir. Değişince bütün şirketler sonraki istekte yeniden giriş yapar. Yalnız System Manager görür.

İzibiz numarayı serinin önekiyle verir, alıcının posta kutusunu kendisi seçebilir ve e-Arşiv faturasını imzalandıktan sonra trebelge'nin isteğiyle e-postalar. Bir istek en çok 5 MB olabilir (İzibiz sınırı).

**TR GIB eBelge Company Settings → Entegratör** alanında **İzibiz** seçili olmalıdır: başka bir yöntem (ör. **GİB Portal**) seçiliyse ya da alan boşsa trebelge belgeleri İzibiz'e vermez; böylece bir belge iki yoldan düzenlenmez. Gelen belgelerin alınması ve İzibiz'le gönderilmiş belgelerin durum sorgusu sürer.

**Doğrudan Entegrasyon** (`dogrudan_erpnext`) e-Fatura için açıksa satış faturalarının e-Fatura'ları İzibiz'e verilmez; e-Arşiv faturaları ve alış iadeleri İzibiz ile gitmeye devam eder. Bu kararı trebelge verir (`may_send`).

Şirketin gönderici posta kutuları (GB) artık **TR GIB eBelge Company Settings**'te tutulur; **Gönderici Etiketlerini Doldur** önce GİB gönderici listesinden, sonra İzibiz'e sorarak (CheckUser) **e-Fatura** ve **e-İrsaliye Gönderici Etiketi (GB)** alanlarını doldurur; İzibiz'in etiketi farklıysa onu yazar. Eski Izibiz Settings değerleri güncellemede oraya taşınır.

Seriler (önekler, başlangıç sayaçları, görsel şablonlar) **TR GIB eBelge Company Settings → Seriler** tablosunda tanımlanır ([etkileri](/kilavuz/e-belge-ayarlar)). Her önek İzibiz portalında da aynı sayaçla tanımlı olmalıdır; numarayı İzibiz verir. İzibiz'in verdiği numara serinin başlangıç sayacının altındaysa belgeye uyarı düşülür.

Kaydettikten sonra **İzibiz → Bağlantıyı Test Et** ile kullanıcı adı ve şifreyi doğrulayın.

## Gönderme ve gelen belgeler

Gönderme (**e-Belge → Entegratöre Gönder**), durumlar, e-Arşiv iptali ve e-postası, gelen belgelerin işlenmesi ve yanıtlanması trebelge'dedir: [e-Belge Kılavuzu](/kilavuz/e-belge). İzibiz'e özgü olanlar:

- İzibiz'in aldığı ama yanıtı kaybolmuş bir belge yeniden gönderilirse İzibiz onu mükerrer sayar (10009); kayıt İzibiz'in verdiği numarayla tamamlanır, belge ikinci kez gitmez.
- Durum İzibiz'in bildirdiği GİB zarf kodlarıyla (1000–1300) ve alıcının yanıtıyla (KABUL / RED) belirlenir; e-Arşivde İzibiz durumu 120 ya da 130 imzalandı demektir.
- **Yanıtı Entegratörden Sorgula** (ve trebelge'nin günlük sorgusu) gelen ticari faturanın yanıtını İzibiz'e sorar: yanıt (KABUL / RED) GetInvoiceStatus'tan, şirketin gönderdiği uygulama yanıtı belgesi GetInvoiceResponse'tan alınır; böylece İzibiz portalından verilen yanıtlar da ERPNext'e gelir. Belge yalnız o faturayı (ETTN'siyle) yanıtlıyorsa alınır. Gelen e-irsaliyenin yanıtı İzibiz'e sorulmaz.
- Gelen e-fatura, e-irsaliye ve irsaliye yanıtları her 30 dakikada alınır (sayfa 100 belgeyle dolu geldikçe hemen bir sonraki sayfa istenir); her biri trebelge'ye verilir ve İzibiz'de "alındı" işaretlenir. Eksik gelen belgeler **İzibiz Şirket Ayarları**'ndaki **Gelen e-Belgeleri Yeniden Al** düğmesiyle (Gönderim Açık iken) seçilen tarihten bugüne İzibiz'den yeniden alınır: sistemde olmayanlar eklenir, olanlar değişmez; iş arka planda yürür ve sonucu bildirilir (ayrıntı e-Belge Kılavuzu'nda). İzibiz bir sorguda en çok 100 belge verir.

## Eski İzibiz kayıtları

trebelge'den önce İzibiz uygulamasının kendi tuttuğu kayıtlar (Izibiz Gelen E-Fatura, Gelen E-Irsaliye, Gelen Irsaliye Yaniti, E-Belge, E-Irsaliye) silinmez; İzibiz kenar çubuğundaki kapalı **Eski İzibiz Kayıtları** grubundan açılır. Yalnız geçmişe bakmak içindir: yeni belgeler trebelge'nin e-Belge kayıtlarındadır.

## e-Belge kullanıcıları (İzibiz sorgusu)

Her gece 02:15'te (ya da **İzibiz Şirket Ayarları → e-Belge Kullanıcılarını Güncelle** ile) her carinin vergi numarası İzibiz'e sorulur ve **eFatura kullanıcısı** / **eIrsaliye kullanıcısı** işaretleri güncellenir. Yanıt alınamayan carinin işaretleri korunur; isimsiz alıcı numaraları sorulmaz. trebelge'nin GİB listesi dosyası aynı işaretleri entegratörden bağımsız günceller.

## Zamanlanmış işler

| Zaman | İş |
| --- | --- |
| Her 30 dakika | Gelen e-fatura, e-irsaliye ve irsaliye yanıtlarını alıp trebelge'ye verir |
| Her gece 02:15 | Carilerin e-belge kullanıcı işaretlerini İzibiz'e sorar |

Gönderim, durum sorgusu ve imzalı kopyalar trebelge'nin işleridir; İzibiz onları trebelge istedikçe taşır. Hepsi yalnız **Gönderim Açık** işaretli şirketler için çalışır; site zamanlayıcısı açık olmalıdır.

## Sık görülen mesajlar

| Mesaj (özet) | Neden | Çözüm |
| --- | --- | --- |
| … için İzibiz gönderimi kapalı | Şirketin İzibiz Şirket Ayarları kaydında Gönderim Açık işaretsiz | Ayarı açın |
| Belge İzibiz'in 5 MB istek sınırını aşıyor | Şablon ya da belge çok büyük | Şablondaki görselleri küçültün |
| İzibiz yalnız e-Arşiv faturasını iptal eder | e-Fatura iptal edilmek istendi | e-Faturada düzeltme iade faturasıyla yapılır |

Gönderimin diğer mesajları (seri, Doğrudan Entegrasyon, GİB doğrulaması, iptal) trebelge'nindir: [e-Belge Kılavuzu](/kilavuz/e-belge).
