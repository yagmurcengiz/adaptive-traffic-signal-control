# Servisler Arası Sözleşme (v0.2)

Bu dosya, SUMO tarafı ile veri hattı tarafı arasındaki **tek gerçek kaynaktır**.
Alan adı veya tip değişecekse önce bu dosya güncellenir, sonra kod.

## 1. Genel kurallar

- Tüm mesajlar **UTF-8 JSON**, tek satır, bir mesaj = bir kayıt.
- Zaman damgaları (`*_ts`): **Unix epoch, saniye, float** (ör. `1795675756.123`), gerçek duvar saati.
- `sim_time`: simülasyon saniyesi (float), SUMO'nun kendi saati.
- Birimler: hız **m/s**, bekleme **saniye**, kuyruk **araç sayısı**, doluluk **0-1 oranı**.
- Alan adları `snake_case`. Topic adları yalnızca nokta içerir (alt çizgi yok).
- Topic ve servis adları koda gömülmez, `.env` üzerinden okunur.
- Mesaj anahtarı (Kafka key): `tls_id` (`run.events` için `run_id`).

## 2. Topic listesi

| Topic | Üretici | Tüketici | `.env` değişkeni |
|---|---|---|---|
| `traffic.raw` | sumo_bridge | Spark | `TOPIC_RAW` |
| `traffic.metrics` | Spark | decision_service | `TOPIC_METRICS` |
| `control.commands` | decision_service | sumo_bridge, event_sink | `TOPIC_COMMANDS` |
| `control.applied` | sumo_bridge | event_sink | `TOPIC_APPLIED` |
| `run.events` | sumo_bridge | experiments | `TOPIC_RUN_EVENTS` |

## 3. `traffic.raw`

Üretici: `sumo_bridge`. **Her kavşağın kontrol edilen her giriş şeridi için her örnekleme adımında bir mesaj.**

- **Şerit seçim kuralı:** Her kavşak için giriş şeritleri başlangıçta TraCI `traci.trafficlight.getControlledLanes(sumo_id)` çağrısıyla alınır ve tekrar eden şerit kimlikleri `sorted(set(...))` ile tekilleştirilir.
- **`mean_speed: null` kararı:** İlgili şeritte o adımda hiç araç yoksa (`traci.lane.getLastStepVehicleNumber(lane_id) == 0`), SUMO'nun boş şerit için döndürdüğü serbest akış hızının kavşak ortalamasını yapay olarak yükseltmemesi amacıyla `mean_speed` alanı `null` olarak gönderilir. Spark bu `null` değerleri ortalama hesabında otomatik olarak hariç tutar.

```json
{
  "run_id": "S2_adaptive_seed11",
  "scenario": "S2",
  "controller": "adaptive",
  "seed": 11,
  "sim_time": 345.0,
  "tls_id": "K3",
  "lane_id": "200976551#31_0",
  "queue_length": 2,
  "waiting_time": 12.5,
  "mean_speed": 3.2,
  "occupancy": 0.41,
  "produced_ts": 1795675756.123
}
```

| Alan | Tip | Açıklama | TraCI karşılığı |
|---|---|---|---|
| `run_id` | string | `{senaryo}_{kontrol}_seed{N}` | bridge üretir |
| `scenario` | string | `S1`, `S2`, `S3` | config |
| `controller` | string | `fixed` veya `adaptive` | config |
| `seed` | int | rastgele tohum (`11`, `22`, `33`) | config |
| `sim_time` | float | simülasyon saniyesi | `simulation.getTime()` |
| `tls_id` | string | `K1`, `K2`, `K3` (SUMO TLS eşlemesi `scenarios.yaml`) | `trafficlight` |
| `lane_id` | string | `getControlledLanes()` ile tekilleştirilen giriş şeridi | `lane` |
| `queue_length` | int | duran araç sayısı | `lane.getLastStepHaltingNumber` |
| `waiting_time` | float | şeritteki toplam bekleme (sn) | `lane.getWaitingTime` |
| `mean_speed` | float \| null | ortalama hız (m/s); araç sayısı 0 ise `null` | `lane.getLastStepMeanSpeed` |
| `occupancy` | float | doluluk, 0-1 aralığında | `lane.getLastStepOccupancy` / 100 |
| `produced_ts` | float | mesajın üretildiği gerçek an | `time.time()` |

## 4. `traffic.metrics`

Üretici: Spark. Kavşak başına, pencere başına bir mesaj. Alanlar `traffic.traffic_metrics` tablosuyla birebir aynıdır.

```json
{
  "run_id": "S2_adaptive_seed11",
  "scenario": "S2",
  "controller": "adaptive",
  "seed": 11,
  "tls_id": "K3",
  "window_start": "2026-12-12T10:20:00.000Z",
  "window_end": "2026-12-12T10:20:10.000Z",
  "avg_queue": 0.168,
  "max_queue": 2.0,
  "avg_waiting": 3.329,
  "avg_speed": 4.9,
  "avg_occupancy": 0.08,
  "record_count": 200,
  "max_produced_ts": 1795675756.123
}
```

- `max_produced_ts`: pencerede görülen en son `produced_ts`. Karar servisi bunu `trigger_produced_ts` olarak kopyalar.
- Pencereler kayar olduğundan karar servisi `window_end` değişimini izleyerek aynı pencereyi tekrar saymaz ve ardışık pencere sayacını (`streak`) yalnızca yeni `window_end` geldiğinde günceller.

## 5. `control.commands`

Üretici: `decision_service`. Tüketici: `sumo_bridge` (uygular), `event_sink` (kaydeder).

```json
{
  "run_id": "S2_adaptive_seed11",
  "tls_id": "K3",
  "old_plan": "A",
  "new_plan": "B",
  "reason": "high_congestion_3_windows",
  "trigger_produced_ts": 1795675756.123,
  "decision_ts": 1795675760.512
}
```

| Alan | Tip | Açıklama |
|---|---|---|
| `run_id` | string | Komutun ait olduğu koşu kimliği |
| `tls_id` | string | Hedef kavşak etiketi (`K1`, `K2`, `K3`) |
| `old_plan` | string | Değişim öncesi aktif plan (`A`, `B`, `C`) |
| `new_plan` | string | Geçiş yapılacak hedef plan (`A`, `B`, `C`) |
| `reason` | string | Tetikleyici sebep etiketi (`high_congestion_3_windows`, `medium_congestion_3_windows`, `normal_traffic_3_windows`) |
| `trigger_produced_ts` | float | Kararı tetikleyen penceredeki `max_produced_ts` |
| `decision_ts` | float | Kararın verildiği gerçek duvar saati (Unix epoch) |

- Plan adları: `A` (sabit/baz), `B` (yoğun trafik / ana yön uzun yeşil), `C` (orta yoğunluk / yan yön destekli). SUMO `tls_plans.add.xml` içindeki `programID` değerleriyle **aynıdır**.
- Komut yalnızca plan **değişeceği** zaman ve `controller == "adaptive"` koşularında gönderilir.
- `decision_service` sürekli çalışır ve durumunu `(run_id, tls_id)` anahtarıyla tutar; yeni bir `run_id` geldiğinde mevcut plan (`A`) ve ardışık pencere sayacı (`0`) otomatik sıfırlanır.

## 6. `control.applied`

Üretici: `sumo_bridge`. Komut `traci.trafficlight.setProgram()` ile uygulandıktan hemen sonra yazılır.

```json
{
  "run_id": "S2_adaptive_seed11",
  "tls_id": "K3",
  "new_plan": "B",
  "sim_time": 360.0,
  "applied_ts": 1795675760.904,
  "decision_ts": 1795675760.512
}
```

| Alan | Tip | Açıklama |
|---|---|---|
| `run_id` | string | Koşu kimliği |
| `tls_id` | string | Planın uygulandığı kavşak etiketi (`K1`, `K2`, `K3`) |
| `new_plan` | string | SUMO tarafında etkinleştirilen `programID` (`A`, `B`, `C`) |
| `sim_time` | float | Planın uygulandığı simülasyon saniyesi |
| `applied_ts` | float | Uygulama anının gerçek duvar saati (Unix epoch) |
| `decision_ts` | float | İlgili karar mesajından taşınan karar zamanı |

## 7. `run.events`

Koşu başında (`start`) ve sonunda (`end`) birer mesaj yazılır.

```json
{"run_id": "S2_adaptive_seed11", "event": "start", "sim_time": 0.0, "event_ts": 1795675700.0}
{"run_id": "S2_adaptive_seed11", "event": "end", "sim_time": 1800.0, "event_ts": 1795675990.0}
```

- Her koşu sonunda SUMO yolculuk çıktısı `experiments/sumo_out/{run_id}_tripinfo.xml` adıyla kaydedilir.

## 8. Gecikme zinciri

```
produced_ts ──► max_produced_ts ──► decision_ts ──► applied_ts
 (bridge)         (Spark)          (decision)       (bridge)
```

| Gecikme | Formül |
|---|---|
| Uçtan uca | `applied_ts - trigger_produced_ts` |
| Analiz + akış (Spark dahil) | `decision_ts - trigger_produced_ts` |
| Karar → uygulama | `applied_ts - decision_ts` |

## 9. Zamanlama parametreleri ve saat ölçeği

| Parametre | Değer | Saat ölçeği karşılığı | Tutulduğu yer |
|---|---|---|---|
| Örnekleme aralığı | 1 sim sn | 0.2 gerçek sn | `.env` `SAMPLE_EVERY_STEPS` |
| Hız oranı (`SIM_PACE`) | 0.2 gerçek sn / sim sn | Simülasyon gerçek zamandan ~5x hızlı | `.env` `SIM_PACE` |
| Spark pencere / kayma / watermark | 10 sn / 5 sn / 5 sn | Gerçek duvar saati (10 sn ≈ 50 sim sn) | `.env` `SPARK_*` |
| Ardışık pencere (hysteresis) | 2 pencere | İlk karar en erken ~100 sim sn (20 gerçek sn) | `config/thresholds.yaml` |
| Minimum kontrol aralığı | 30 sim sn | `30 * SIM_PACE = 6` gerçek sn (`cooldown_wall_sec`) | `config/thresholds.yaml` |
| Koşu süresi | 1800 sim sn | ~360 gerçek sn (~6 dk) | `config/scenarios.yaml` |

- Karar servisi minimum kontrol aralığını `min_control_interval_sec * SIM_PACE` formülüyle duvar saatine çevirir; böylece 30 simülasyon saniyesi boyunca aynı kavşakta ikinci kez plan değişimi engellenir.

## 10. Kimlikler, seed'ler ve adlandırma

- `run_id`: `{scenario}_{controller}_seed{seed}` (ör. `S1_fixed_seed11`).
- Seed'ler: `11, 22, 33`. Her senaryo ve seed için ayrı rota dosyası (`simulation/scenarios/{senaryo}_seed{seed}.rou.xml`, toplam 9 dosya) üretilir; aynı seed'de `fixed` ve `adaptive` birebir aynı araç talebiyle koşar.
- `tls_id` eşlemesi: SUMO'daki gerçek TLS kimlikleri `config/scenarios.yaml` içinde `K1/K2/K3` etiketlerine eşlenir.

## 11. Fixed-time koşuları

`controller=fixed` koşularında `sumo_bridge` tüm ham şerit metriklerini aynı biçimde `traffic.raw` topic'ine gönderir (Spark, ClickHouse ve Grafana akışı aynıdır). Ancak `sumo_bridge` komut dinleyicisini başlatmaz ve `decision_service` `controller != "adaptive"` mesajlarını yok sayarak komut üretmez.

## 12. Alınan kararlar

1. `control.applied` ve `run.events` topic'leri aktif olarak kullanılmaktadır.
2. `occupancy` 0-1 aralığındadır; `sumo_bridge` 100'e bölüp gönderir.
3. `waiting_time` şerit toplamıdır.
4. `mean_speed` boş şeritlerde (`vehicle_count == 0`) `null` gönderilir.
5. Giriş şeritleri `getControlledLanes()` çıktısının tekilleştirilmesiyle belirlenir.
6. Mesajlar şerit bazlıdır, kavşak ortalamalarını Spark hesaplar.
7. `SIM_PACE = 0.2` sabittir; `min_control_interval_sec = 30` simülasyon saniyesi (`6` gerçek sn) olarak uygulanır.
8. Koşular sıralı çalışır; `decision_service` durumunu `(run_id, tls_id)` bazında izole eder.
9. 9 ayrı seed rota dosyası ile 3 senaryo × 2 kontrolcü × 3 seed = 18 deney koşusu yürütülür.