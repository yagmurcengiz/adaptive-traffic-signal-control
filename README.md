# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

Gerçek bir kentsel yol ağında (OpenStreetMap, İzmit merkez) bağlantılı sinyalize kavşakların trafik verisi SUMO ile üretilir, Kafka üzerinden akıtılır, Spark Structured Streaming ile pencere tabanlı işlenir, ClickHouse'ta saklanır ve Grafana'da izlenir. Eşik tabanlı bir karar servisi, hesaplanan göstergelere göre sinyal planını değiştirir. Sistem, sabit zamanlı kontrol ile aynı koşullarda karşılaştırılır.

```
OSM → SUMO ⇄ TraCI → sumo_bridge → Kafka (traffic.raw) → Spark → Kafka (traffic.metrics) → decision_service
                          ▲                                  │                                   │
                          │                                  ▼                                   ▼
                 control.applied ← sumo_bridge ← control.commands                         ClickHouse ← event_sink
                                                                                                 │
                                                                                              Grafana
```

Ayrıntılı şema: `docs/architecture.png`. Mesaj biçimleri: `docs/contracts.md`. Simülasyon, senaryo ve eşik ayrıntıları: `docs/rapor_simulasyon.md`.

## Gereksinimler

- Docker Desktop (Windows'ta WSL2 ile), en az **6 GB RAM** ayrılmış olmalı
- Git
- Python 3.10 veya üzeri (yalnızca analiz ve deney betikleri için)
- İnternet bağlantısı (ilk kurulumda yaklaşık 250 MB paket iner)

SUMO, Kafka, Spark, ClickHouse ve Grafana'yı ayrıca kurmanız gerekmez, hepsi Docker içinde çalışır.

## Hızlı başlangıç

1. Depoyu klonlayın ve klasöre girin.
2. Ayar dosyasını oluşturun:
   - Windows: `copy .env.example .env`
   - Mac/Linux: `cp .env.example .env`
3. Altyapı servislerini başlatın:
   ```
   docker compose up -d --build
   ```
4. Simülasyon servisini (ayrı profilde) derleyin:
   ```
   docker compose --profile sim build sumo_bridge
   ```
5. Durumu kontrol edin:
   ```
   docker compose ps -a
   ```
   `kafka-init` için `Exited (0)` normaldir (topic'leri oluşturup kapanır). `sumo_bridge` bir koşuyu bitirip kapanan bir iştir, `up -d` komutuyla otomatik başlamaz.

İlk kurulum internetten büyük paketler indirir. Bağlantı kesilirse aynı komutu tekrar çalıştırın, önbellek sayesinde kaldığı yerden devam eder.

## Bir koşu çalıştırma

Koşu; senaryo (`S1`, `S2`, `S3`), kontrol türü (`fixed` veya `adaptive`) ve seed (`11`, `22`, `33`) ile tanımlanır. Koşu adı `{senaryo}_{kontrol}_seed{N}` biçimindedir.

Windows PowerShell:
```
$env:SCENARIO="S2"; $env:CONTROLLER="adaptive"; $env:SEED="11"; docker compose --profile sim up -d --force-recreate sumo_bridge
docker wait sumo_bridge
```

Mac/Linux:
```
SCENARIO=S2 CONTROLLER=adaptive SEED=11 docker compose --profile sim up -d --force-recreate sumo_bridge
docker wait sumo_bridge
```

`docker wait` koşu bitince çıkış kodunu yazar (`0` başarılı). Bir koşu yaklaşık 6-10 dakika sürer.

Koşuyu izlemek için Grafana'yı açın (`http://localhost:3000`, kullanıcı adı ve parola `.env` dosyasında), `Traffic Control` dashboard'unda `run_id` listesinden koşuyu seçin.

## Tüm deneyi çalıştırma ve analiz

Yerel betikler için sanal ortam kurun:

```
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r experiments/requirements.txt
```

18 koşunun tamamını (3 senaryo × 2 kontrol × 3 seed) sırayla çalıştırmak için:

```
python experiments/run_experiments.py
```

Her koşunun özeti `run_summary` tablosuna yazılır, koşu günlüğü `experiments/sumo_out/` altına kaydedilir. Tüm koşular bitince karşılaştırma tablosu ve grafikleri üretmek için:

```
python experiments/analyze.py
```

Çıktılar `experiments/results/` klasörüne yazılır: ortalama ve standart sapma tablosu, yüzde iyileşme tablosu, seed bazlı eşleştirilmiş iyileşme ve metrik başına grafik. Tek bir koşunun özetini elle üretmek için:

```
python experiments/summarize_run.py RUN_ID --tripinfo experiments/sumo_out/RUN_ID_tripinfo.xml --force
```

Toplam deney süresi yaklaşık 2-3 saattir.

## Servisler ve adresler

| Servis | Görev | Adres |
|---|---|---|
| `kafka` | Olay akışı | `localhost:29092` (konteynerler arası `kafka:9092`) |
| `kafka-init` | Topic'leri oluşturur | - |
| `spark` | Pencere tabanlı akış analizi | - |
| `decision_service` | Eşik tabanlı karar servisi | - |
| `event_sink` | Karar ve uygulama olaylarını ClickHouse'a yazar | - |
| `clickhouse` | Zaman serisi depolama | `http://localhost:8123` |
| `grafana` | Dashboard | `http://localhost:3000` |
| `sumo_bridge` | SUMO + TraCI + Kafka (`sim` profili, koşu başına) | - |

## Kafka topic'leri

| Topic | Üretici | Tüketici |
|---|---|---|
| `traffic.raw` | sumo_bridge | Spark |
| `traffic.metrics` | Spark | decision_service |
| `control.commands` | decision_service | sumo_bridge, event_sink |
| `control.applied` | sumo_bridge | event_sink |
| `run.events` | sumo_bridge | deney betikleri |

## Yapılandırma

Portlar, parolalar, topic adları, Spark pencere değerleri (`SPARK_WINDOW`, `SPARK_SLIDE`, `SPARK_WATERMARK`), simülasyon hızı (`SIM_PACE`) ve koşu parametreleri `.env` dosyasından okunur. Karar eşikleri `config/thresholds.yaml` dosyasındadır. Depoda yalnızca `.env.example` bulunur, `.env` commit edilmez.

## Klasör yapısı

```
.
├── docker-compose.yml        # tüm servisler
├── .env.example              # ayar şablonu
├── config/                   # eşik ve senaryo ayarları
├── simulation/               # harita, ağ, ışık planları, rota dosyaları
├── services/
│   ├── producer/             # sumo_bridge: SUMO + TraCI + Kafka producer/consumer
│   ├── spark_streaming/      # Spark akış işi
│   ├── decision/             # eşik tabanlı karar servisi
│   └── event_sink/           # karar ve uygulama olaylarını ClickHouse'a yazar
├── infra/
│   ├── clickhouse/init.sql   # tablo şemaları
│   └── grafana/              # veri kaynağı ve dashboard tanımları
├── experiments/              # deney ve analiz betikleri, sonuçlar
└── docs/                     # mesaj sözleşmeleri, mimari şema, rapor taslakları
```

## Sık karşılaşılan sorunlar

| Sorun | Çözüm |
|---|---|
| `Cannot connect to the Docker daemon` | Docker Desktop açık değil, açıp "Engine running" yazmasını bekleyin |
| `failed to fetch oauth token` veya `Read timed out` (build sırasında) | İnternet bağlantısı kesildi. Bağlantıyı düzeltip komutu tekrar çalıştırın. Yeni build gerekmiyorsa `--build` olmadan `docker compose up -d` kullanın |
| `port is already allocated` | Port başka bir programda kullanımda, `.env` içinde portu değiştirin |
| Köprü `invalid literal for int()` ile çöküyor | `.env` içinde `SCENARIO`, `CONTROLLER`, `SEED` yok. `.env.example` içindeki tüm değişkenleri `.env` dosyasına kopyalayın |
| Parolayı değiştirdim ama eski parola geçerli | ClickHouse ve Grafana parolayı yalnızca ilk açılışta kaydeder. `docker compose down -v` ile verileri sıfırlayıp yeniden başlatın |
| Spark sürekli yeniden başlıyor | `docker compose logs spark --tail 80` çıktısındaki ilk hata satırına bakın, çoğunlukla `.env` içinde eksik değişkendir |
| Grafana'da dashboard görünmüyor | `docker compose logs grafana --tail 30` içinde `provisioning` hatası arayın |
| Paneller "No data" | `run_id` listesinde bir koşu seçili mi, koşu çalıştı mı, zaman aralığı güncel mi kontrol edin |
| `sumo_bridge` `Exited (0)` | Normal, koşu bitti. Hata `Exited (1)` ya da başka bir kodla görünür |
| `summarize_run.py` "tamamlanmamış" diyor | Koşu henüz bitmedi ya da yarıda kesildi, koşu bitince tekrar deneyin |

## Sıfırdan başlama

Tüm veriyi (Kafka topic'leri, ClickHouse tabloları, Grafana ayarları) silip temiz başlamak için:

```
docker compose down -v
docker compose up -d --build
```

## Kullanılan harita, veri kaynağı ve üçüncü taraf yazılımlar

- Harita: OpenStreetMap (© OpenStreetMap katkıda bulunanlar, ODbL lisansı), İzmit merkez
- Trafik talebi: kontrollü ve tekrarlanabilir biçimde sentetik üretilmiştir, gerçek sayım verisi kullanılmamıştır
- Simülasyon: Eclipse SUMO 1.28.0 (TraCI, sumolib)
- Apache Kafka 3.9.0, Apache Spark 3.5.3 (Structured Streaming), ClickHouse 24.8, Grafana 11.3.0 (ClickHouse eklentisi), Docker Compose
- Python kütüphaneleri: `confluent-kafka`, `clickhouse-connect`, `pandas`, `numpy`, `matplotlib`, `PyYAML`, `python-dotenv`
