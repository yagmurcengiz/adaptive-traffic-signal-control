# Simülasyon, Senaryo Tasarımı ve Deneysel Değerlendirme Raporu

## 1. Gerçek Konum ve Harita Seçim Gerekçesi

Simülasyon çalışma alanı olarak **Kocaeli ili, İzmit ilçe merkezi** sınırları içinde yer alan, merkez koordinatları **40.762883° K, 29.906058° D** olan kent içi yol ağı seçilmiştir. Seçilen bölge; **Adliye, Adliye Parkı, Akçacami Caddesi ve merkez arterler** çevresindeki yoğun şehir içi caddeler ile bu caddelere bağlanan çok sayıda yan sokağı kapsamaktadır.

- **Harita bağlantısı:** [OpenStreetMap – İzmit Merkez (40.762883, 29.906058)](https://www.openstreetmap.org/#map=16/40.762883/29.906058)

![İzmit Merkez Çalışma Alanı](izmit_harita.png)

**Seçim gerekçeleri ve ağ temizliği:**
- **OSM ağ temizliği:** İlk dönüşümde `K1` düğümünün yalnızca tramvaya ait (`railway.tram`) bir sinyal olduğu ve kesim sınırında kopuk yol adalarının kaldığı tespit edilmiştir. Bu nedenle `simulation/maps/map.osm` dosyası `netconvert` ile `--keep-edges.by-vclass passenger`, `--keep-edges.components 1`, `--tls.discard-simple` ve `--tls.set` parametreleri kullanılarak yalnızca binek araç yollarından oluşan tek bağlı bir ağa (`simulation/maps/network.net.xml`) dönüştürülmüştür.
- **Bağlantılı 3 gerçek araç kavşağı (`K1`, `K2`, `K3`):** Birbirine 280–455 metre mesafede, tüm yön çiftleri arasında çift yönlü tam bağlantılı (*strongly connected*) 3 çok kollu araç kavşağı sinyalize edilmiştir. Çevre yan sokaklar `priority`, `right_before_left` ve `dead_end` tipindedir.
- **Açık ve yeniden üretilebilir veri:** Yol geometrisi, şerit sayıları ve kavşak bağlantıları OpenStreetMap (ODbL) üzerinden alınmış olup tüm senaryo ve rota dosyaları depoda sabittir.

---

## 2. Veri ve Senaryo Hazırlama (OSM'den SUMO'ya, S1/S2/S3 ve Seed'ler)

Trafik simülasyonu **Eclipse SUMO 1.28.0** üzerinde yürütülmüştür. Ağ üzerindeki üç sinyalize kavşak, servisler arası sözleşme (`docs/contracts.md`) gereği kısa etiketlerle eşlenmiştir:

| Kavşak | SUMO TLS ID | Plan A (Normal) | Plan C (Orta) | Plan B (Yoğun) |
| :--- | :--- | :--- | :--- | :--- |
| **K1** | `1576266796` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K2** | `1295389641` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K3** | `cluster_1576266654_2363276167` | 20s `GGgGGgrrr`, 3s `y`, 3s `r`, 20s `GrrrrrGGG`, 3s `y` (49s) | 35s `GGgGGgrrr`, 3s `y`, 3s `r`, 25s `GrrrrrGGG`, 3s `y` (69s) | 48s `GGgGGgrrr`, 3s `y`, 3s `r`, 32s `GrrrrrGGG`, 3s `y` (89s) |

Her kavşağın izlenen giriş şeritleri TraCI `getControlledLanes()` çağrısıyla alınıp `sorted(set(...))` ile tekilleştirilmiştir. Boş şeritlerin serbest akış hızlarının ortalamayı yapay olarak yükseltmesini önlemek için araç sayısının sıfır olduğu adımlarda `mean_speed` alanı `null` üretilmiştir.

Trafik talebi, SUMO `randomTrips.py` ve `duarouter` araçlarıyla **3 senaryo** ve **3 rastgele tohum (`seed = 11, 22, 33`)** için toplam **9 rota dosyası** (`simulation/scenarios/{senaryo}_seed{seed}.rou.xml`) halinde kalibre edilmiştir. Sabit (`fixed`) ve adaptif (`adaptive`) kontrolcüler aynı seed altında birebir aynı talep ve başlangıç koşullarıyla karşılaştırılmıştır:

| Senaryo | Kod | Süre (sim sn) | Talep Kalibrasyonu | Toplam Araç (seed 11) | Açıklama |
| :--- | :---: | :---: | :--- | :---: | :--- |
| Normal Akış | `S1` | 1800 | Taban `randomTrips` (`-p 5.0`) | 360 | Dengeli, olağan şehir içi trafik akışı (tüm koşularda 0 teleport) |
| Yoğun Saat | `S2` | 1800 | Taban + 0–1800 sn arası `K1–K3` koridorlarına `150 vph` | 885 | Sürekli yüksek talep ve kavşak doygunluğu |
| Ani Yoğunluk / Darboğaz | `S3` | 1800 | Taban + 300–1200 sn arası `K1–K3` koridorlarına `170 vph` | 661 | Orta zaman diliminde ani yoğunluk/bozulma dalgası |

---

## 3. Karar Eşikleri, Hysteresis ve Minimum Kontrol Aralığı

Adaptif karar servisi (`decision_service`), Spark Structured Streaming tarafından 10 saniyelik kayar pencerelerde (5 sn kayma, 5 sn watermark) üretilen kavşak ortalamalarını (`avg_queue`, `avg_waiting`) `config/thresholds.yaml` eşikleriyle karşılaştırarak hedef sinyal planını (`A`, `C`, `B`) seçer. Eski Kafka metriklerinin yeniden işlenmesini önlemek için `max_produced_ts` yaşı 60 sn'den eski veya aktif `run_id` ile eşleşmeyen kayıtlar filtrelenmektedir.

### Parametre Tablosu (`config/thresholds.yaml`)

| Parametre / Seviye | Değişken | Değer | Açıklama / Hedef Plan |
| :--- | :--- | :---: | :--- |
| Pencere / Kayma / Watermark | Spark Structured Streaming | `10 sn / 5 sn / 5 sn` | `SIM_PACE = 0.2` ile 10 gerçek sn ≈ 50 sim sn |
| Ardışık pencere (Hysteresis) | `consecutive_windows` | `3` | Plan değişimi için art arda sağlanması gereken farklı `window_end` sayısı |
| Minimum kontrol aralığı | `min_control_interval_sec` | `60 sim sn` | Aynı kavşakta iki değişim arası bekleme (`12` gerçek sn) |
| **Düşük Yoğunluk (`low`)** | `avg_queue` / `avg_waiting` | `<= 1.0` araç / `<= 10.0 sn` | Normal akış — **Plan A** (kısa çevrim, baz plan) |
| **Orta Yoğunluk (`medium`)** | `avg_queue` / `avg_waiting` | `1.0 < q < 3.0` / `10.0 < w < 25.0 sn` | Artan yük — **Plan C** (orta çevrim) |
| **Yüksek Yoğunluk (`high`)** | `avg_queue` / `avg_waiting` | `>= 3.0` araç / `>= 25.0 sn` | Yoğunluk / darboğaz — **Plan B** (yüksek kapasiteli çevrim) |

- **Hysteresis Koruması:** Anlık tek pencere sıçramalarının plan titremesine (*oscillation*) yol açmaması için `consecutive_windows: 3` kuralı uygulanır.
- **Minimum Kontrol Aralığı (`cooldown`):** Plan değişikliği uygulanan bir kavşak, `60` simülasyon saniyesi (`12` duvar saati saniyesi) boyunca kilitli tutulur.

---

## 4. Deneysel Sonuçlar (Final 18 Koşu Karşılaştırması)

3 senaryo × 2 kontrolcü × 3 seed olmak üzere toplam **18 deney koşusu** (`experiments/run_experiments.py`) sıralı olarak yürütülmüş, özet metrikler ClickHouse `traffic.run_summary` tablosuna kaydedilip `experiments/analyze.py` ile analiz edilmiştir.

| Senaryo | Metrik | Sabit (`fixed`) | Adaptif (`adaptive`) | İyileşme (%) | İyileşen Seed |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **S1** (Normal) | Kavşak Ort. Bekleme (sn) | 17.03 | **16.93** | **+%0.61** | 1/3 |
| **S1** (Normal) | Kavşak Ort. Kuyruk (araç) | 0.61 | **0.60** | **+%1.00** | 1/3 |
| **S1** (Normal) | Ort. Hız (m/s) | 3.54 | 3.54 | -%0.16 | 1/3 |
| **S1** (Normal) | Tamamlanan Araç (Throughput) | 269.00 | 269.00 | %0.00 | — |
| **S1** (Normal) | Ort. Seyahat Süresi (sn) | 275.57 | **275.51** | **+%0.02** | 2/3 |
| **S1** (Normal) | Toplam Teleport (3 seed) | 0 | **0** | — | — |
| **S2** (Yoğun) | Kavşak Ort. Bekleme (sn) | 71.65 | **61.26** | **+%14.50** | **3/3** |
| **S2** (Yoğun) | Kavşak Ort. Kuyruk (araç) | 1.78 | **1.76** | **+%1.19** | 2/3 |
| **S2** (Yoğun) | Ort. Hız (m/s) | 3.89 | 3.79 | -%2.48 | 0/3 |
| **S2** (Yoğun) | Tamamlanan Araç (Throughput) | 531.67 | **539.33** | **+%1.44** | **3/3** |
| **S2** (Yoğun) | Ort. Seyahat Süresi (sn) | 187.60 | 193.59 | -%3.19 | 1/3 |
| **S2** (Yoğun) | Toplam Teleport (3 seed) | 18 | **11** | **+%38.89** | — |
| **S3** (Darboğaz) | Kavşak Ort. Bekleme (sn) | 69.19 | **45.54** | **+%34.17** | **3/3** |
| **S3** (Darboğaz) | Kavşak Ort. Kuyruk (araç) | 1.63 | **1.47** | **+%9.84** | **3/3** |
| **S3** (Darboğaz) | Ort. Hız (m/s) | 3.17 | **3.27** | **+%3.01** | **3/3** |
| **S3** (Darboğaz) | Tamamlanan Araç (Throughput) | 405.33 | **420.33** | **+%3.70** | **3/3** |
| **S3** (Darboğaz) | Ort. Seyahat Süresi (sn) | 218.65 | 223.50 | -%2.22 | 1/3 |
| **S3** (Darboğaz) | Toplam Teleport (3 seed) | 19 | **1** | **+%94.74** | — |

### Karşılaştırma Grafikleri

![Ortalama Bekleme Süresi](../experiments/results/avg_waiting.png)
![Ortalama Kuyruk Uzunluğu](../experiments/results/avg_queue.png)
![Throughput Karşılaştırması](../experiments/results/throughput.png)
![Ortalama Hız Karşılaştırması](../experiments/results/avg_speed.png)

---

## 5. Çevresel Etki (CO₂), Veri Akışı Sürekliliği ve Sistem Gecikmesi

- **Uçtan uca gecikme ve işleme hızı:** Tüm adaptif koşularda Spark penceresi, karar servisi ve TraCI uygulaması dahil uçtan uca ortalama gecikme **8.7–10.5 sn** (`p95: 8.8–11.4 sn`), veri işleme hızı ise **43.8–44.7 kayıt/sn** bandında kararlı kalmıştır.
- **Veri akışı sürekliliği:** ClickHouse `traffic.traffic_metrics` tablosu üzerinde yapılan boşluk analizinde 18 koşunun 17'sinde maksimum pencere aralığı Spark kayma süresiyle birebir uyumlu şekilde **5 sn** olarak doğrulanmıştır.
- **CO₂ emisyonu:** Normal akışta (`S1`) toplam CO₂ emisyonu sabit ve adaptif kontrolde neredeyse özdeştir (`110.97 kg` → `110.93 kg`, +%0.04). `S2` ve `S3` senaryolarında toplam CO₂ ve ortalama seyahat süresinin `%2–5` yüksek görünmesi, sabit kontrolde tıkanıp teleport edilen veya çıkışa ulaşamayan araçların adaptif kontrolde yolculuklarını tamamlayarak (`+7.7` ve `+15.0` ek araç) `tripinfo` toplamına dahil olmasından kaynaklanmaktadır.

---

## 6. Tartışma ve Kısıtlar

- **Yoğunluk arttıkça adaptif kazancın büyümesi:** Normal trafikte (`S1`) sabit plan zaten yeterli olduğundan iki yöntem denk performans vermiştir. Talep arttığında (`S2`) ortalama bekleme süresi **%14.50**, ani darboğazda (`S3`) ise **%34.17** azalmış ve bu iyileşme **3 seed'in tamamında** tutarlı biçimde gözlenmiştir.
- **Tıkanıklık (teleport) çözümü:** Özellikle `S3` darboğaz senaryosunda sabit plan toplam **19 teleport** üretirken adaptif kontrol bunu **1'e** indirmiş, kavşak kilitlenmesini büyük ölçüde önlemiştir.
- **Kısıtlar:** Trafik talebi gerçek sensör sayımı yerine sentetik olarak üretilmiştir. Ayrıca karar servisi kavşak bazlı yerel eşiklerle çalışmakta olup komşu kavşaklar arası yeşil dalga (*offset*) koordinasyonu kapsam dışındadır; gelecek çalışmalarda pekiştirmeli öğrenme veya koridor bazlı koordinasyon eklenerek seyahat süresi ve duruş sayısı daha da azaltılabilir.