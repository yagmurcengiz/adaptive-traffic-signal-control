"""run_summary tablosundan fixed vs adaptive karşılaştırması üretir.

Kullanım (depo ana klasöründen):
    python experiments/analyze.py                          # gerçek koşular (ClickHouse) -> experiments/results/
    python experiments/analyze.py --csv experiments/results/run_summary.csv
                                                           # ClickHouse olmadan, CSV'den (aynı çıktılar)
    python experiments/analyze.py --fake                   # FAKE_ koşular -> experiments/results_fake/ (commit'lenmez)

Çıktılar:
    summary_stats.csv         senaryo x kontrol bazında ortalama ve standart sapma
    improvement.csv           ortalamalar üzerinden yüzde iyileşme
    paired_improvement.csv    aynı seed'de fixed ve adaptive farkı (ortalama, std, kaç seed'de iyileşti)
    <metrik>.png              her metrik için karşılaştırma grafiği
"""
import os
import sys

import matplotlib

matplotlib.use("Agg")  # ekran gerektirmeyen backend
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

USE_FAKE = "--fake" in sys.argv
OUT = "experiments/results_fake" if USE_FAKE else "experiments/results"
os.makedirs(OUT, exist_ok=True)

CSV_PATH = sys.argv[sys.argv.index("--csv") + 1] if "--csv" in sys.argv else None

if CSV_PATH:
    # ClickHouse gerekmez: run_summary dışa aktarımı (CSV) okunur
    df = pd.read_csv(CSV_PATH)
    is_fake = df["run_id"].astype(str).str.startswith("FAKE_")
    df = df[is_fake] if USE_FAKE else df[~is_fake]
else:
    import clickhouse_connect
    from dotenv import load_dotenv

    load_dotenv()
    client = clickhouse_connect.get_client(
        host="localhost",
        port=int(os.getenv("CLICKHOUSE_HTTP_PORT", "8123")),
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        database=os.getenv("CLICKHOUSE_DB", "traffic"),
    )
    condition = "startsWith(run_id, 'FAKE_')" if USE_FAKE else "NOT startsWith(run_id, 'FAKE_')"
    df = client.query_df(f"SELECT * FROM run_summary WHERE {condition}")

if df.empty:
    raise SystemExit("run_summary içinde uygun satır yok.")

# Araç başına CO2 (varış yapan araç sayısı iki kontrolde farklı olabilir)
df["co2_per_vehicle_mg"] = df["co2_mg"] / df["throughput"].where(df["throughput"] > 0)

# Düşük olması iyi olanlar / yüksek olması iyi olanlar
LOWER_BETTER = ["avg_waiting", "avg_queue", "avg_travel_time", "total_stops",
                "co2_mg", "co2_per_vehicle_mg"]
HIGHER_BETTER = ["avg_speed", "throughput"]
METRICS = LOWER_BETTER + HIGHER_BETTER

# Tüm koşularda 0 olan metrikleri uyar (örn. avg_speed NaN hatası)
for metric in METRICS:
    if (df[metric].fillna(0) == 0).all():
        print(f"UYARI: {metric} tüm koşularda 0. Özetleri yeniden üretin (summarize_run.py --force).")


def gain_pct(fixed, adaptive, metric):
    """Yüzde iyileşme. Yüksek olması iyi olan metriklerde işaret ters çevrilir."""
    if pd.isna(fixed) or fixed == 0:
        return np.nan
    if metric in LOWER_BETTER:
        return (fixed - adaptive) / fixed * 100
    return (adaptive - fixed) / fixed * 100


# 1) Senaryo x kontrol bazında ortalama ve standart sapma
grouped = df.groupby(["scenario", "controller"])[METRICS]
grouped.agg(["mean", "std"]).to_csv(f"{OUT}/summary_stats.csv")
means = grouped.mean()
stds = grouped.std()

# 2) Ortalamalar üzerinden yüzde iyileşme
rows = []
for scenario in sorted(df["scenario"].unique()):
    if (scenario, "fixed") not in means.index or (scenario, "adaptive") not in means.index:
        print(f"{scenario}: fixed ve adaptive birlikte yok, atlandı")
        continue
    for metric in METRICS:
        fixed = means.loc[(scenario, "fixed"), metric]
        adaptive = means.loc[(scenario, "adaptive"), metric]
        rows.append({
            "scenario": scenario, "metric": metric,
            "fixed": fixed, "adaptive": adaptive,
            "improvement_pct": gain_pct(fixed, adaptive, metric),
        })
improvement = pd.DataFrame(rows)
improvement.to_csv(f"{OUT}/improvement.csv", index=False)

# 3) Seed bazlı eşleştirilmiş iyileşme: aynı seed'in fixed ve adaptive koşusu karşılaştırılır
paired_rows = []
for scenario in sorted(df["scenario"].unique()):
    sub = df[df["scenario"] == scenario]
    for metric in METRICS:
        pivot = sub.pivot_table(index="seed", columns="controller", values=metric)
        if "fixed" not in pivot.columns or "adaptive" not in pivot.columns:
            continue
        pivot = pivot.dropna(subset=["fixed", "adaptive"])
        gains = [gain_pct(row["fixed"], row["adaptive"], metric) for _, row in pivot.iterrows()]
        gains = [g for g in gains if not pd.isna(g)]
        if not gains:
            continue
        paired_rows.append({
            "scenario": scenario, "metric": metric, "n_seeds": len(gains),
            "mean_pct": float(np.mean(gains)),
            "std_pct": float(np.std(gains, ddof=1)) if len(gains) > 1 else 0.0,
            "seeds_improved": int(sum(g > 0 for g in gains)),
        })
paired = pd.DataFrame(paired_rows)
paired.to_csv(f"{OUT}/paired_improvement.csv", index=False)

print("\n=== Ortalamalar üzerinden iyileşme (pozitif = adaptive daha iyi) ===")
print(improvement.round(2).to_string(index=False))
print("\n=== Seed bazlı eşleştirilmiş iyileşme ===")
print(paired.round(2).to_string(index=False))

# 4) Grafikler: her metrik için senaryo bazında fixed vs adaptive (hata çubuğu = std)
for metric in METRICS:
    mean_piv = means[metric].unstack("controller").reindex(columns=["fixed", "adaptive"])
    std_piv = stds[metric].unstack("controller").reindex(columns=["fixed", "adaptive"]).fillna(0)
    ax = mean_piv.plot(kind="bar", yerr=std_piv, capsize=3, figsize=(6, 4))
    ax.set_title(metric)
    ax.set_xlabel("Senaryo")
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.savefig(f"{OUT}/{metric}.png", dpi=150)
    plt.close()

print(f"\nÇıktılar: {OUT}/")