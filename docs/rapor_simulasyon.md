# Sim?lasyon, Senaryo Tasar?m? ve Deneysel De?erlendirme Raporu

## 1. Ger?ek Konum ve Harita Se?im Gerek?esi

Sim?lasyon ?al??ma alan? olarak **Kocaeli ili, ?zmit il?e merkezi** s?n?rlar? i?inde yer alan, merkez koordinatlar? **40.762883? K, 29.906058? D** olan kent i?i yol a?? se?ilmi?tir. Se?ilen b?lge; **Adliye, Adliye Park?, Ak?acami Caddesi ve merkez arterler** ?evresindeki yo?un ?ehir i?i caddeler ile bu caddelere ba?lanan ?ok say?da yan soka?? kapsamaktad?r.

- **Harita ba?lant?s?:** [OpenStreetMap ? ?zmit Merkez (40.762883, 29.906058)](https://www.openstreetmap.org/#map=16/40.762883/29.906058)

![?zmit Merkez ?al??ma Alan?](izmit_harita.png)

**Se?im gerek?eleri ve a? temizli?i:**
- **OSM a? temizli?i:** ?lk d?n???mde `K1` d???m?n?n yaln?zca tramvaya ait (`railway.tram`) bir sinyal oldu?u ve kesim s?n?r?nda kopuk yol adalar?n?n kald??? tespit edilmi?tir. Bu nedenle `simulation/maps/map.osm` dosyas? `netconvert` ile `--keep-edges.by-vclass passenger`, `--keep-edges.components 1`, `--tls.discard-simple` ve `--tls.set` parametreleri kullan?larak yaln?zca binek ara? yollar?ndan olu?an tek ba?l? bir a?a (`simulation/maps/network.net.xml`) d?n??t?r?lm??t?r.
- **Ba?lant?l? 3 ger?ek ara? kav?a?? (`K1`, `K2`, `K3`):** Birbirine 280?455 metre mesafede, t?m y?n ?iftleri aras?nda ?ift y?nl? tam ba?lant?l? (*strongly connected*) 3 ?ok kollu ara? kav?a?? sinyalize edilmi?tir. ?evre yan sokaklar `priority`, `right_before_left` ve `dead_end` tipindedir.
- **A??k ve yeniden ?retilebilir veri:** Yol geometrisi, ?erit say?lar? ve kav?ak ba?lant?lar? OpenStreetMap (ODbL) ?zerinden al?nm?? olup t?m senaryo ve rota dosyalar? depoda sabittir.

---

## 2. Veri ve Senaryo Haz?rlama (OSM'den SUMO'ya, S1/S2/S3 ve Seed'ler)

Trafik sim?lasyonu **Eclipse SUMO 1.28.0** ?zerinde y?r?t?lm??t?r. A? ?zerindeki ?? sinyalize kav?ak, servisler aras? s?zle?me (`docs/contracts.md`) gere?i k?sa etiketlerle e?lenmi?tir:

| Kav?ak | SUMO TLS ID | Plan A (Normal) | Plan C (Orta) | Plan B (Yo?un) |
| :--- | :--- | :--- | :--- | :--- |
| **K1** | `1576266796` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K2** | `1295389641` | 20s `GGrr`, 3s `yGrr`, 20s `rGGG`, 3s `rGyy` (46s) | 25s `GGrr`, 3s `yGrr`, 35s `rGGG`, 3s `rGyy` (66s) | 32s `GGrr`, 3s `yGrr`, 48s `rGGG`, 3s `rGyy` (86s) |
| **K3** | `cluster_1576266654_2363276167` | 20s `GGgGGgrrr`, 3s `y`, 3s `r`, 20s `GrrrrrGGG`, 3s `y` (49s) | 35s `GGgGGgrrr`, 3s `y`, 3s `r`, 25s `GrrrrrGGG`, 3s `y` (69s) | 48s `GGgGGgrrr`, 3s `y`, 3s `r`, 32s `GrrrrrGGG`, 3s `y` (89s) |

Her kav?a??n izlenen giri? ?eritleri TraCI `getControlledLanes()` ?a?r?s?yla al?n?p `sorted(set(...))` ile tekille?tirilmi?tir. Bo? ?eritlerin serbest ak?? h?zlar?n?n ortalamay? yapay olarak y?kseltmesini ?nlemek i?in ara? say?s?n?n s?f?r oldu?u ad?mlarda `mean_speed` alan? `null` ?retilmi?tir.

Trafik talebi, SUMO `randomTrips.py` ve `duarouter` ara?lar?yla **3 senaryo** ve **3 rastgele tohum (`seed = 11, 22, 33`)** i?in toplam **9 rota dosyas?** (`simulation/scenarios/{senaryo}_seed{seed}.rou.xml`) halinde kalibre edilmi?tir. Sabit (`fixed`) ve adaptif (`adaptive`) kontrolc?ler ayn? seed alt?nda birebir ayn? talep ve ba?lang?? ko?ullar?yla kar??la?t?r?lm??t?r:

| Senaryo | Kod | S?re (sim sn) | Talep Kalibrasyonu | Toplam Ara? (seed 11) | A??klama |
| :--- | :---: | :---: | :--- | :---: | :--- |
| Normal Ak?? | `S1` | 1800 | Taban `randomTrips` (`-p 5.0`) | 360 | Dengeli, ola?an ?ehir i?i trafik ak??? (t?m ko?ularda 0 teleport) |
| Yo?un Saat | `S2` | 1800 | Taban + 0?1800 sn aras? `K1?K3` koridorlar?na `150 vph` | 885 | S?rekli y?ksek talep ve kav?ak doygunlu?u |
| Ani Yo?unluk / Darbo?az | `S3` | 1800 | Taban + 300?1200 sn aras? `K1?K3` koridorlar?na `170 vph` | 661 | Orta zaman diliminde ani yo?unluk/bozulma dalgas? |

---

## 3. Karar E?ikleri, Hysteresis ve Minimum Kontrol Aral???

Adaptif karar servisi (`decision_service`), Spark Structured Streaming taraf?ndan 10 saniyelik kayar pencerelerde (5 sn kayma, 5 sn watermark) ?retilen kav?ak ortalamalar?n? (`avg_queue`, `avg_waiting`) `config/thresholds.yaml` e?ikleriyle kar??la?t?rarak hedef sinyal plan?n? (`A`, `C`, `B`) se?er. Eski Kafka metriklerinin yeniden i?lenmesini ?nlemek i?in `max_produced_ts` ya?? 60 sn'den eski veya aktif `run_id` ile e?le?meyen kay?tlar filtrelenmektedir.

### Parametre Tablosu (`config/thresholds.yaml`)

| Parametre / Seviye | De?i?ken | De?er | A??klama / Hedef Plan |
| :--- | :--- | :---: | :--- |
| Pencere / Kayma / Watermark | Spark Structured Streaming | `10 sn / 5 sn / 5 sn` | `SIM_PACE = 0.2` ile 10 ger?ek sn ? 50 sim sn |
| Ard???k pencere (Hysteresis) | `consecutive_windows` | `3` | Plan de?i?imi i?in art arda sa?lanmas? gereken farkl? `window_end` say?s? |
| Minimum kontrol aral??? | `min_control_interval_sec` | `60 sim sn` | Ayn? kav?akta iki de?i?im aras? bekleme (`12` ger?ek sn) |
| **D???k Yo?unluk (`low`)** | `avg_queue` / `avg_waiting` | `<= 1.0` ara? / `<= 10.0 sn` | Normal ak?? ? **Plan A** (k?sa ?evrim, baz plan) |
| **Orta Yo?unluk (`medium`)** | `avg_queue` / `avg_waiting` | `1.0 < q < 3.0` / `10.0 < w < 25.0 sn` | Artan y?k ? **Plan C** (orta ?evrim) |
| **Y?ksek Yo?unluk (`high`)** | `avg_queue` / `avg_waiting` | `>= 3.0` ara? / `>= 25.0 sn` | Yo?unluk / darbo?az ? **Plan B** (y?ksek kapasiteli ?evrim) |

- **Hysteresis Korumas?:** Anl?k tek pencere s??ramalar?n?n plan titremesine (*oscillation*) yol a?mamas? i?in `consecutive_windows: 3` kural? uygulan?r.
- **Minimum Kontrol Aral??? (`cooldown`):** Plan de?i?ikli?i uygulanan bir kav?ak, `60` sim?lasyon saniyesi (`12` duvar saati saniyesi) boyunca kilitli tutulur.

---

## 4. Deneysel Sonu?lar (Final 18 Ko?u Kar??la?t?rmas?)

3 senaryo ? 2 kontrolc? ? 3 seed olmak ?zere toplam **18 deney ko?usu** (`experiments/run_experiments.py`) s?ral? olarak y?r?t?lm??, ?zet metrikler ClickHouse `traffic.run_summary` tablosuna kaydedilip `experiments/analyze.py` ile analiz edilmi?tir.

| Senaryo | Metrik | Sabit (`fixed`) | Adaptif (`adaptive`) | ?yile?me (%) | ?yile?en Seed |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **S1** (Normal) | Kav?ak Ort. Bekleme (sn) | 17.03 | **16.93** | **+%0.61** | 1/3 |
| **S1** (Normal) | Kav?ak Ort. Kuyruk (ara?) | 0.61 | **0.60** | **+%1.00** | 1/3 |
| **S1** (Normal) | Ort. H?z (m/s) | 3.54 | 3.54 | -%0.16 | 1/3 |
| **S1** (Normal) | Tamamlanan Ara? (Throughput) | 269.00 | 269.00 | %0.00 | ? |
| **S1** (Normal) | Ort. Seyahat S?resi (sn) | 275.57 | **275.51** | **+%0.02** | 2/3 |
| **S1** (Normal) | Toplam Teleport (3 seed) | 0 | **0** | ? | ? |
| **S2** (Yo?un) | Kav?ak Ort. Bekleme (sn) | 71.65 | **61.26** | **+%14.50** | **3/3** |
| **S2** (Yo?un) | Kav?ak Ort. Kuyruk (ara?) | 1.78 | **1.76** | **+%1.19** | 2/3 |
| **S2** (Yo?un) | Ort. H?z (m/s) | 3.89 | 3.79 | -%2.48 | 0/3 |
| **S2** (Yo?un) | Tamamlanan Ara? (Throughput) | 531.67 | **539.33** | **+%1.44** | **3/3** |
| **S2** (Yo?un) | Ort. Seyahat S?resi (sn) | 187.60 | 193.59 | -%3.19 | 1/3 |
| **S2** (Yo?un) | Toplam Teleport (3 seed) | 18 | **11** | **+%38.89** | ? |
| **S3** (Darbo?az) | Kav?ak Ort. Bekleme (sn) | 69.19 | **45.54** | **+%34.17** | **3/3** |
| **S3** (Darbo?az) | Kav?ak Ort. Kuyruk (ara?) | 1.63 | **1.47** | **+%9.84** | **3/3** |
| **S3** (Darbo?az) | Ort. H?z (m/s) | 3.17 | **3.27** | **+%3.01** | **3/3** |
| **S3** (Darbo?az) | Tamamlanan Ara? (Throughput) | 405.33 | **420.33** | **+%3.70** | **3/3** |
| **S3** (Darbo?az) | Ort. Seyahat S?resi (sn) | 218.65 | 223.50 | -%2.22 | 1/3 |
| **S3** (Darbo?az) | Toplam Teleport (3 seed) | 19 | **1** | **+%94.74** | ? |

### Kar??la?t?rma Grafikleri

![Ortalama Bekleme S?resi](../experiments/results/avg_waiting.png)
![Ortalama Kuyruk Uzunlu?u](../experiments/results/avg_queue.png)
![Throughput Kar??la?t?rmas?](../experiments/results/throughput.png)
![Ortalama H?z Kar??la?t?rmas?](../experiments/results/avg_speed.png)

---

## 5. ?evresel Etki (CO?), Veri Ak??? S?reklili?i ve Sistem Gecikmesi

- **U?tan uca gecikme ve i?leme h?z?:** T?m adaptif ko?ularda Spark penceresi, karar servisi ve TraCI uygulamas? dahil u?tan uca ortalama gecikme **8.7?10.5 sn** (`p95: 8.8?11.4 sn`), veri i?leme h?z? ise **43.8?44.7 kay?t/sn** band?nda kararl? kalm??t?r.
- **Veri ak??? s?reklili?i:** ClickHouse `traffic.traffic_metrics` tablosu ?zerinde yap?lan bo?luk analizinde 18 ko?unun 17'sinde maksimum pencere aral??? Spark kayma s?resiyle birebir uyumlu ?ekilde **5 sn** olarak do?rulanm??t?r.
- **CO? emisyonu:** Normal ak??ta (`S1`) toplam CO? emisyonu sabit ve adaptif kontrolde neredeyse ?zde?tir (`110.97 kg` ? `110.93 kg`, +%0.04). `S2` ve `S3` senaryolar?nda toplam CO? ve ortalama seyahat s?resinin `%2?5` y?ksek g?r?nmesi, sabit kontrolde t?kan?p teleport edilen veya ??k??a ula?amayan ara?lar?n adaptif kontrolde yolculuklar?n? tamamlayarak (`+7.7` ve `+15.0` ek ara?) `tripinfo` toplam?na dahil olmas?ndan kaynaklanmaktad?r.

---

## 6. Tart??ma ve K?s?tlar

- **Yo?unluk artt?k?a adaptif kazanc?n b?y?mesi:** Normal trafikte (`S1`) sabit plan zaten yeterli oldu?undan iki y?ntem denk performans vermi?tir. Talep artt???nda (`S2`) ortalama bekleme s?resi **%14.50**, ani darbo?azda (`S3`) ise **%34.17** azalm?? ve bu iyile?me **3 seed'in tamam?nda** tutarl? bi?imde g?zlenmi?tir.
- **T?kan?kl?k (teleport) ??z?m?:** ?zellikle `S3` darbo?az senaryosunda sabit plan toplam **19 teleport** ?retirken adaptif kontrol bunu **1'e** indirmi?, kav?ak kilitlenmesini b?y?k ?l??de ?nlemi?tir.
- **K?s?tlar:** Trafik talebi ger?ek sens?r say?m? yerine sentetik olarak ?retilmi?tir. Ayr?ca karar servisi kav?ak bazl? yerel e?iklerle ?al??makta olup kom?u kav?aklar aras? ye?il dalga (*offset*) koordinasyonu kapsam d???ndad?r; gelecek ?al??malarda peki?tirmeli ??renme veya koridor bazl? koordinasyon eklenerek seyahat s?resi ve duru? say?s? daha da azalt?labilir.
