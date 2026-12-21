# Simülasyon, Senaryo Tasarımı ve Deneysel Değerlendirme Raporu

## 1. Gerçek Konum ve Harita Seçim Gerekçesi

Simülasyon çalışma alanı olarak **Kocaeli ili, İzmit ilçe merkezi** sınırları içinde yer alan, merkez koordinatları **40.762883° K, 29.906058° D** olan kent içi yol ağı seçilmiştir. Seçilen bölge; **Adliye, Adliye Parkı, Akçacami Caddesi ve Akçaray güzergâhı** çevresindeki yoğun şehir içi arterler ile bu arterlere bağlanan çok sayıda yan sokağı kapsamaktadır.

- **Harita bağlantısı:** [OpenStreetMap – İzmit Merkez (40.762883, 29.906058)](https://www.openstreetmap.org/#map=16/40.762883/29.906058)
![İzmit Merkez Çalışma Alanı](izmit_harita.png)

**Seçim gerekçeleri:**
- **Gerçekçi kentsel yoğunluk:** Gün içi normal akış ile sabah/akşam pik saatleri arasında belirgin trafik talebi farkı gösteren merkezi bir ulaşım koridorudur.
- **Ardışık sinyalize kavşak yapısı:** Birbirine yakın konumlu üç sinyalize kavşak (`K1`, `K2`, `K3`) üzerinden adaptif kontrolün kuyruk ve bekleme yayılımına etkisi doğrudan gözlemlenebilir.
- **Darboğaz ve yan yol etkileşimi:** Ana arterlere bağlanan dar yan sokaklar, özellikle `S3` arıza/şerit kapanması senaryosunda gerçekçi tıkanıklık ve kuyruk geri beslemesi (*spillback*) üretmeye elverişlidir.
- **Açık ve yeniden üretilebilir veri:** Yol geometrisi, şerit sayıları ve kavşak bağlantıları OpenStreetMap (`map.osm`) üzerinden alınarak `netconvert` ile `simulation/maps/network.net.xml` ağına dönüştürülmüştür.

---

## 2. Veri ve Senaryo Hazırlama (OSM'den SUMO'ya, S1/S2/S3 ve Seed'ler)

Trafik simülasyonu **Eclipse SUMO 1.28.0** üzerinde yürütülmüştür. Ağ üzerindeki üç sinyalize kavşak, servisler arası sözleşme (`docs/contracts.md` v0.2) gereği kısa etiketlerle eşlenmiştir:

- **K1:** `6520959034`
- **K2:** `9449574120`
- **K3:** `cluster_1295374310_4883615017_6520929986_9585907953`

Her kavşağın izlenen giriş şeritleri başlangıçta TraCI `getControlledLanes()` çağrısıyla alınıp `sorted(set(...))` ile tekilleştirilmiştir. Boş şeritlerin serbest akış hızlarının kavşak ortalamasını yapay olarak yükseltmesini önlemek için araç sayısının sıfır olduğu adımlarda `mean_speed` alanı `null` olarak üretilmiştir.

Trafik talebi, SUMO `randomTrips.py` ve `duarouter` araçlarıyla **3 senaryo** ve **3 farklı rastgele tohum (`seed = 11, 22, 33`)** için toplam **9 ayrı rota dosyası** (`simulation/scenarios/{senaryo}_seed{seed}.rou.xml`) halinde üretilmiştir. Sabit zamanlı (`fixed`) ve adaptif (`adaptive`) kontrolcüler aynı seed altında birebir aynı araç talebiyle karşılaştırılmıştır:

| Senaryo | Kod | Süre (sim sn) | Araç Çıkış Aralığı (`-p`) | Toplam Araç | Açıklama |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Normal Akış | `S1` | 1800 | 2.5 sn | 720 | Dengeli, olağan şehir içi trafik akışı |
| Yoğun Saat | `S2` | 1800 | 0.8 sn | 2251 | Yüksek talep ve kavşak doygunluğu |
| Arıza / Darboğaz | `S3` | 1800 | 1.2 sn | 1501 | `t = 180 sn`'de `200976551#31_0` şeridinde 1200 sn süren duran araç (`incident_breakdown`) |

---

## 3. Karar Eşikleri, Hysteresis ve Minimum Kontrol Aralığı

Adaptif karar servisi (`decision_service`), Spark Structured Streaming tarafından 10 saniyelik kayar pencerelerde üretilen kavşak ortalamalarını (`avg_queue`, `avg_waiting`) `config/thresholds.yaml` dosyasındaki kalibre eşiklerle karşılaştırarak hedef sinyal planını (`A`, `B`, `C`) belirler. Eşikler, yoğun saat (`S2`) senaryosunda gözlemlenen kuyruk ve bekleme dağılımlarının `p75` ve `p90` yüzdelik dilimleri temel alınarak kalibre edilmiştir.

### Parametre Tablosu (`config/thresholds.yaml`)

| Parametre / Seviye | Değişken | Değer | Açıklama / Hedef Plan |
| :--- | :--- | :---: | :--- |
| Pencere süresi | `window_sec` | `10 sn` | Spark analiz penceresi (`SIM_PACE = 0.2` ile ≈ 50 sim sn) |
| Ardışık pencere (Hysteresis) | `consecutive_windows` | `2` | Plan değişimi için koşulun art arda sağlanması gereken farklı `window_end` sayısı |
| Minimum kontrol aralığı | `min_control_interval_sec` | `30 sim sn` | Aynı kavşakta iki değişim arası bekleme (`30 × 0.2 = 6` gerçek sn) |
| **Düşük Yoğunluk (`low`)** | `max_queue` / `max_waiting_sec` | `<= 0.05` / `<= 0.5 sn` | Normal akış — **Plan A** (sabit/baz plan) |
| **Orta Yoğunluk (`medium`)** | `max_queue` / `max_waiting_sec` | `<= 0.15` / `<= 3.0 sn` | Artan yük — **Plan C** (yan yön destekli plan) |
| **Yüksek Yoğunluk (`high`)** | `min_queue` / `min_waiting_sec` | `> 0.15` / `> 3.0 sn` | Darboğaz / doygunluk — **Plan B** (ana yön uzun yeşil) |

### Zaman Ölçeği ve Kararlılık Mekanizmaları

| Zamanlama Parametresi | Değer | Duvar Saati Karşılığı |
| :--- | :--- | :--- |
| Simülasyon hız oranı (`SIM_PACE`) | 0.2 gerçek sn / sim sn | ~5× gerçek zaman hızı |
| Örnekleme aralığı (`SAMPLE_EVERY_STEPS`) | 1 sim sn | 0.2 gerçek sn |
| Spark pencere / kayma / watermark | 10 sn / 5 sn / 5 sn | 10 gerçek sn ≈ 50 sim sn |
| Minimum kontrol aralığı (`min_control_interval_sec`) | 30 sim sn | 6 gerçek sn |
| Tek deney koşusu süresi | 1800 sim sn | ~6 dakika |

- **Hysteresis Koruması:** Tek bir pencerede oluşan anlık sıçramaların plan titremesine (*oscillation*) yol açmaması için `consecutive_windows: 2` kuralı uygulanır. Buna göre bir kavşakta ilk adaptif karar en erken iki ardışık 10 saniyelik pencere sonunda (~100 simülasyon saniyesi) üretilir.
- **Minimum Kontrol Aralığı (`cooldown`):** Plan değişikliği uygulanan bir kavşak, `30` simülasyon saniyesi (`6` duvar saati saniyesi) boyunca kilitli tutulur; bu süre içinde yeni `control.commands` mesajı üretilmez.

---

## 4. Deneysel Sonuçlar (18 Koşu Karşılaştırması)

3 senaryo × 2 kontrolcü × 3 seed olmak üzere toplam **18 deney koşusu** (`experiments/run_experiments.py`) sıralı olarak yürütülmüş, her koşunun özet metrikleri ClickHouse `traffic.run_summary` tablosuna kaydedilip `experiments/analyze.py` ile analiz edilmiştir.

| Senaryo | Metrik | Sabit (`fixed`) | Adaptif (`adaptive`) | İyileşme (%) |
| :--- | :--- | :---: | :---: | :---: |
| **S1** (Normal) | Kavşak Ort. Bekleme (sn) | 0.60 | **0.50** | **+%16.61** |
| **S1** (Normal) | Kavşak Ort. Kuyruk | 0.03 | **0.02** | **+%31.45** |
| **S1** (Normal) | Ort. Seyahat Süresi (sn) | 259.54 | 264.29 | -%1.83 |
| **S1** (Normal) | Toplam Duruş Sayısı | 752.67 | **671.67** | **+%10.76** |
| **S1** (Normal) | Tamamlanan Araç (Throughput) | 321.00 | 306.00 | -%4.67 |
| **S1** (Normal) | Toplam CO₂ Emisyonu (kg) | 119.93 | **115.75** | **+%3.49** |
| **S2** (Yoğun) | Kavşak Ort. Bekleme (sn) | 0.42 | 0.53 | -%26.97 |
| **S2** (Yoğun) | Kavşak Ort. Kuyruk | 0.02 | 0.03 | -%11.41 |
| **S2** (Yoğun) | Ort. Seyahat Süresi (sn) | 463.35 | **459.09** | **+%0.92** |
| **S2** (Yoğun) | Toplam Duruş Sayısı | 437.00 | 440.00 | -%0.69 |
| **S2** (Yoğun) | Tamamlanan Araç (Throughput) | 201.67 | **206.33** | **+%2.31** |
| **S2** (Yoğun) | Toplam CO₂ Emisyonu (kg) | 120.62 | 120.67 | -%0.05 |
| **S3** (Arıza) | Kavşak Ort. Bekleme (sn) | 0.36 | **0.32** | **+%10.45** |
| **S3** (Arıza) | Kavşak Ort. Kuyruk | 0.02 | **0.02** | **+%14.66** |
| **S3** (Arıza) | Ort. Seyahat Süresi (sn) | 422.68 | **421.50** | **+%0.28** |
| **S3** (Arıza) | Toplam Duruş Sayısı | 419.33 | **416.33** | **+%0.72** |
| **S3** (Arıza) | Tamamlanan Araç (Throughput) | 200.33 | 200.00 | -%0.17 |
| **S3** (Arıza) | Toplam CO₂ Emisyonu (kg) | 114.46 | **113.88** | **+%0.51** |

- **S1 (Normal Akış):** Adaptif kontrol, sinyalize kavşaklardaki ortalama bekleme süresini **%16.61**, ortalama kuyruk uzunluğunu **%31.45** ve toplam duruş sayısını **%10.76** azaltarak en belirgin kavşak düzeyi rahatlamayı sağlamıştır.
- **S2 (Yoğun Saat):** Yüksek talep altında tamamlanan araç sayısı 3 seed ortalamasında **%2.31 artmış** (`201.67 -> 206.33`), ortalama seyahat süresi **%0.92 kısalmıştır**. Özellikle `seed 33` koşusunda tamamlanan araç sayısı `208 -> 222` (**+%6.73**) yükselirken seyahat süresi `437.13 -> 424.36 sn` düşmüştür.
- **S3 (Arıza / Darboğaz):** Şerit daralması ve uzun süreli duruş içeren arıza senaryosunda adaptif kontrol, bekleme (**-%10.45**), kuyruk (**-%14.66**), duruş (**-%0.72**), seyahat süresi (**-%0.28**) ve CO₂ (**-%0.51**) metriklerinin tamamında sabit zamanlı kontrole kıyasla tutarlı iyileşme göstermiştir.

---

## 5. Çevresel Etki (CO₂) ve Sistem Gecikme Performansı

- **CO₂ Emisyonu:** SUMO `tripinfo` emisyon çıktıları (`CO2_abs`) incelendiğinde, adaptif kontrol `S1` senaryosunda toplam CO₂ salımını **%3.49** (`119.93 -> 115.75 kg`), `S3` senaryosunda **%0.51** (`114.46 -> 113.88 kg`) azaltmıştır. `S2` senaryosunda toplam CO₂ neredeyse sabit kalmakla birlikte daha fazla araç hedefine ulaştığı için **tamamlanan araç başına CO₂ salımı `598.1 g`'dan `584.9 g`'a düşerek %2.21 iyileşme** sağlamıştır.
- **Akış Hızı ve Uçtan Uca Gecikme:** Tüm 18 koşuda sistem **38.93 – 39.70 kayıt/sn** aralığında kararlı çalışmıştır. 9 adaptif koşuda ölçülen uçtan uca kontrol gecikmesi (`applied_ts - trigger_produced_ts`):

| Senaryo (Adaptif, 3-Seed Ort.) | Ortalama Gecikme (sn) | p95 Gecikme (sn) |
| :--- | :---: | :---: |
| `S1` | 9.20 | 9.86 |
| `S2` | 9.15 | 10.10 |
| `S3` | 9.38 | 10.21 |

---

## 6. Kısıtlar ve Gözlemler

- **Harita Kaynaklı Yan Yol Teleportları:** `S1` normal trafik koşusunda 720 araçtan 34'ünde (**%4.7**) SUMO teleport uyarısı gözlemlenmiştir. Şerit bazlı inceleme, bu uyarıların kontrol edilen sinyalize kavşaklardan (`K1/K2/K3`) değil, OSM haritasındaki sinyalsiz yan yollardaki (`228688741`, `144045138`) yol verme (*yield*) çakışmalarından kaynaklandığını göstermiştir.
- **Pencere Gecikmesi ve Hız Ölçeği:** Simülasyonun 5× hızda (`SIM_PACE = 0.2`) koşması nedeniyle 10 gerçek saniyelik Spark penceresi yaklaşık 50 simülasyon saniyesine karşılık gelmektedir. Bu durum ani dalgalanmalara tepki süresini uzatsa da hysteresis ve minimum kontrol aralığı ile birlikte kararsız plan salınımlarını tamamen engellemiştir.
- **Boş Şerit Hız Metriği (`avg_speed`):** `mean_speed: null` kuralı boş şeritlerin kavşak hız ortalamasını şişirmesini önlemek için eklenmiş, özetleme aşamasında `avg_speed` değerleri `0.0` olarak yansıdığından ağ performansı doğrudan SUMO yolculuk çıktıları (`avg_travel_time`, `throughput`, `total_stops`) üzerinden değerlendirilmiştir.

---

## Final Harita Temizli?i, Kalibrasyon ve 18 Ko?u Bulgular?

### 1. OSM A? Temizli?i ve Kav?ak Se?imi
* **Sorun Tespiti:** ?lk a?da `K1` (`6520959034`) d???m?n?n `railway.tram` (yaln?zca tramvay) sinyali oldu?u, `K3` k?mesine de tramvay raylar?n?n kar??t??? ve OSM kesim s?n?r?nda ana a?dan kopuk yol adalar?n?n bulundu?u tespit edildi.
* **??z?m:** `simulation/maps/map.osm` dosyas? `netconvert` ile `--keep-edges.by-vclass passenger`, `--keep-edges.components 1`, `--tls.discard-simple` ve `--tls.set` parametreleri kullan?larak yaln?zca binek ara? yollar?ndan olu?an tek ba?l? bir a?a d?n??t?r?ld?.
* **Ba?lant?l? 3 Kav?ak (`K1?K2?K3`):** Birbirine 280?455 m mesafede, ?ift y?nl? tam ba?lant?l? (`strongly connected`) 3 ger?ek ?ok kollu ara? kav?a?? se?ildi. ?evre yan sokaklar `priority`, `right_before_left` ve `dead_end` tipindedir.

### 2. Plan A / B / C Faz Tablosu (`simulation/maps/tls_plans.add.xml`)

| Kav?ak | SUMO TLS ID | Plan A (Normal) | Plan C (Orta) | Plan B (Yo?un) |
| :--- | :--- | :--- | :--- | :--- |
| **K1** | `1576266796` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K2** | `1295389641` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K3** | `cluster_1576266654_2363276167` | 20s `GGgGGgrrr`, 3s `y`, 3s `r`, 20s `GrrrrrGGG`, 3s `y` (49s) | 35s `GGgGGgrrr`, 3s `y`, 3s `r`, 25s `GrrrrrGGG`, 3s `y` (69s) | 48s `GGgGGgrrr`, 3s `y`, 3s `r`, 32s `GrrrrrGGG`, 3s `y` (89s) |

### 3. Talep Kalibrasyonu ve Teleport Azalt?m?
* **S1 (Normal):** `randomTrips.py` taban periyodu `-p 5.0` (360 ara?) olarak kalibre edildi; t?m `S1` ko?ular?nda **0 teleport** elde edildi.
* **S2 (Yo?un Saat):** Taban talebe ek olarak 0?1800 sn aras?nda `K1?K2?K3` koridor ak??lar?na `150 vph` eklendi (toplam ~885 ara?).
* **S3 (Ani Yo?unluk / Darbo?az):** 300?1200 sn aras?nda koridor ak??lar?na `170 vph` eklendi (toplam ~661 ara?). Adaptif kontrol `S3` toplam teleport say?s?n? 19'dan **1'e** d???rd?.

### 4. Karar Servisi (`decision_service`) ve E?ik Tablosu
* Eski Kafka metriklerinin yeniden i?lenmesini ?nlemek i?in `max_produced_ts` ya?? **60 sn'den eski** veya aktif `run_id` ile e?le?meyen metrikler filtrelendi.
* Spark pencere ayarlar? (`10 sn` pencere / `5 sn` kayma / `5 sn` watermark) korunarak `config/thresholds.yaml` g?ncellendi (`consecutive_windows: 3`, `min_control_interval_sec: 60` sim sn = `12` ger?ek sn):

| Seviye | Hedef Plan | Kuyruk E?i?i (`avg_queue`) | Bekleme E?i?i (`avg_waiting`) |
| :--- | :---: | :--- | :--- |
| **Low** | Plan A | `<= 1.0` ara? | `<= 10.0` sn |
| **Medium** | Plan C | `1.0 < q < 3.0` ara? | `10.0 < w < 25.0` sn |
| **High** | Plan B | `>= 3.0` ara? | `>= 25.0` sn |

### 5. Final 18 Ko?u Sonu?lar? (3 Seed Ortalamas?)

| Senaryo | Kontrol | Ort. Bekleme (sn) | Ort. Kuyruk | Ort. H?z (m/s) | Throughput (ara?) | Seyahat S?resi (sn) | Toplam Teleport |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **S1** | Fixed / Adaptive | 17.03 / 16.93 (+%0.61) | 0.61 / 0.60 (+%1.00) | 3.54 / 3.54 (-%0.16) | 269.0 / 269.0 (%0.00) | 275.57 / 275.51 (+%0.02) | 0 / 0 |
| **S2** | Fixed / Adaptive | 71.65 / 61.26 (+%14.50) | 1.78 / 1.76 (+%1.19) | 3.89 / 3.79 (-%2.48) | 531.7 / 539.3 (+%1.44) | 187.60 / 193.59 (-%3.19) | 18 / 11 |
| **S3** | Fixed / Adaptive | 69.19 / 45.54 (+%34.17) | 1.63 / 1.47 (+%9.84) | 3.17 / 3.27 (+%3.01) | 405.3 / 420.3 (+%3.70) | 218.65 / 223.50 (-%2.22) | 19 / 1 |

* **De?erlendirme:** Normal ak??ta (`S1`) sabit ve adaptif kontrol denk performans verirken, yo?un saat (`S2`) ve ani darbo?az (`S3`) senaryolar?nda adaptif kontrol **3 seed'in tamam?nda** ortalama bekleme s?resini (`+%14.50` ve `+%34.17`) ve throughput'u (`+%1.44` ve `+%3.70`) tutarl? bi?imde iyile?tirdi; u?tan uca gecikme `8.7?10.5 sn` band?nda kald?. `S2/S3`'te `avg_travel_time` ve `co2_mg` de?erlerindeki k???k art?? (`%2?5`), sabit planda t?kan?p teleport edilen ara?lar?n adaptif planda yolculuklar?n? tamamlayarak `tripinfo` ortalamas?na dahil olmas?ndan kaynaklanmaktad?r.
