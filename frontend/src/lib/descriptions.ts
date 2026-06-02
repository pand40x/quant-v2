/** Centralized Turkish explanations — what each metric / algorithm / health item means.
 *  Surfaced as hover tooltips (InfoTip) and inline descriptions across the UI. */

/** Backtest metric explanations. */
export const METRIC_DESC: Record<string, string> = {
  cagr: "Yıllık Bileşik Büyüme Oranı — sermayenin yıllık ortalama bileşik getirisi. Tüm dönemin getirisini tek bir yıllık orana indirger.",
  total_return:
    "Tüm dönem boyunca elde edilen kümülatif getiri (başlangıç sermayesine göre toplam kazanç).",
  alpha_annual:
    "Jensen Alpha — endeksin hareketiyle açıklanamayan, stratejiye özgü yıllık fazla getiri. Pozitif = piyasanın ötesinde değer üretimi.",
  beta: "Stratejinin BIST100'e duyarlılığı. 1 = endeksle birlikte hareket eder, <1 = endeksten daha az oynak.",
  sharpe:
    "Risk başına getiri (getiri ÷ oynaklık). Aynı risk için ne kadar getiri alındığını gösterir; >1 iyi kabul edilir.",
  max_drawdown:
    "Zirveden dibe yaşanan en büyük sermaye kaybı. Stratejinin en kötü anında ne kadar düştüğünü gösterir (sıfıra yakın = iyi).",
  win_rate: "Pozitif getiren ayların oranı — dönemdeki ayların yüzde kaçının kârlı kapandığı.",
  vol_annual:
    "Getirilerin yıllık standart sapması — oynaklık/risk ölçüsü (küçük = daha istikrarlı).",
  excess_cagr: "Stratejinin yıllık getirisinin (CAGR) BIST100'ünkini aşan kısmı.",
  final_equity: "1₺ başlangıç sermayesinin dönem sonundaki değeri (kat olarak).",
};

/** What each scoring/observability algorithm captures. */
export const ALGO_DESC: Record<string, string> = {
  momentum_12_1:
    "Son 12 ayın getirisi (en yakın ay hariç). Uzun vadeli kazananların kazanmaya devam etme eğilimi; evren içinde göreceli sıralanır (Jegadeesh-Titman). En yüksek ağırlıklı faktör.",
  trend_leaders:
    "Yerleşik yükseliş trendi liderleri: fiyat EMA50/200 üstünde, endekse göre güçlü ve trend sağlam (ADX). Sağlam yükseliş kanalındaki hisseleri seçer.",
  fifty_two_week:
    "52 haftalık zirveye yakınlık + hacim onayı. Zirveye yapışan hisseler yükselişe devam etme eğilimindedir (George-Hwang).",
  sector_rotation_short:
    "Paranın son 5 günde aktığı sektörü, ardından o sektör içindeki lider hisseyi yakalar (kısa vadeli sektör rotasyonu).",
  momentum_acceleration:
    "Momentumun ivmesi: kısa vadeli getiri hızı uzun vadeliyi aşıyor mu? 'Uyanan', hızlanan hisseyi erken yakalar.",
  mean_reversion_rsi:
    "Aşırı satım sıçraması: düşük RSI + olağandışı negatif kısa-vade getiri → tepki yükselişi beklentisi (küçük ağırlıklı).",
  short_momentum_3_1:
    "Son 3 ayın getirisi (en yakın ay hariç) — daha hızlı, kısa vadeli momentum penceresi.",
  relative_breakout_vs_index:
    "Hisse/BIST100 oranının yeni göreli zirveye kırması — hissenin endekse karşı liderliğe geçtiği an.",
  vol_filter:
    "Volatilite filtresi: ATR ile stop/hedef seviyelerini üretir ve aşırı oynak hisselere skor tavanı (veto) uygular. Birleşik skora KATKI VERMEZ, gözlem amaçlıdır.",
  low_risk_momentum:
    "Volatiliteye göre düzeltilmiş momentum + trend düzgünlüğü (R²) + sığ düşüş. Sakin, istikrarlı yükselişleri ödüllendirir (sadece fiyat).",
  piotroski_fscore:
    "9 kriterli bilanço kalitesi (kârlılık, nakit akışı, kaldıraç, cari oran, marj, seyrelme). Sanayi şirketleri; banka/sigorta hariç.",
  analyst_consensus:
    "Analist hedef fiyat yukarı potansiyeli × öneri eğilimi. Kapsama olmayan hisselerde yok.",
  quality_value_momentum:
    "Kalite (ROA) + Değer (kazanç getirisi) + Momentum kompoziti.",
  value_composite:
    "Değer: kazanç getirisi (E/P) + defter/piyasa (B/P) kesitsel sıralaması. BIST'in en güçlü faktörü; momentumla negatif korelasyonlu (çöküş yastığı). PIT (İş Yatırım MaliTablo), banka/sigorta hariç. Gözlemde — OOS marjıyla scoring'e terfi sınanıyor.",
  gross_profitability:
    "Brüt kârlılık: brüt kâr ÷ toplam aktif (Novy-Marx). Değer kadar güçlü bir kalite ölçüsü; 'ucuz + kârlı' birlikte güçlü. PIT, banka/sigorta hariç. Gözlemde — OOS sınanıyor.",
  low_volatility:
    "Düşük volatilite: 120-gün gerçekleşen oynaklığın tersi (Frazzini-Pedersen / Blitz-van Vliet). Düşük-oynak hisse risk-ayarlı üstün getirir; momentumu çeşitlendirir. Sadece fiyat. Gözlemde — OOS sınanıyor.",
  residual_momentum:
    "Residüel momentum: piyasaya (XU100) göre arındırılmış 12-1 momentum, residüel oynaklığa göre standardize (Blitz-Huij-Martens). Klasik momentumun ~yarı oynaklığı, daha az çöküş. Fiyat+endeks. Gözlemde — OOS sınanıyor.",
  foreign_flow:
    "Yabancı yatırımcı oranındaki değişim (akıllı para akışı) — İş Yatırım. BIST'e özgü, yfinance'te yok. Pozitif = yabancı alımı.",
  dilution_flag:
    "Yakın zamanda bedelli sermaye artırımı = hisse sulandırması (İş Yatırım, olay-tarihli). 100 = temiz, düşük = yakında sulandı.",
  bank_quality:
    "Banka düzenleyici sağlığı: SYR/sermaye yeterliliği + NPL + ROE + net faiz marjı + gider-gelir. Sadece banka sektörü.",
};

/** Health composite — overall + per component. */
export const HEALTH_DESC =
  "Tutulan bir pozisyonun bozulup bozulmadığını izleyen küçük kompozit gösterge (0-100). Yüksek = pozisyon sağlıklı, düşük = momentum/güç kaybı. Birleşik skordan ayrıdır.";

export const HEALTH_COMPONENT_DESC: Record<string, string> = {
  rel_strength_60d:
    "Son 60 günde hissenin BIST100'e göre göreli gücü — endeksi yeniyor mu?",
  momentum_20d: "Son 20 günlük fiyat momentumu — kısa vadeli yön.",
  volume_ratio:
    "Son 5 günün işlem hacminin 60 günlük ortalamaya oranı — ilgi artıyor mu?",
};

/** Technical feature explanations (Teknik Özellikler grid). */
export const FEATURE_DESC: Record<string, string> = {
  atr_pct: "Average True Range ÷ fiyat — günlük ortalama oynaklık yüzdesi.",
  rs60: "60 günlük göreli güç; 1.0 = endeksle aynı, >1 = endeksi yendi.",
  mom_12_1: "12 aylık getiri (en yakın ay hariç), ondalık.",
  mom_3_1: "3 aylık getiri (en yakın ay hariç), ondalık.",
  rsi: "Relative Strength Index (14) — 0-100; <30 aşırı satım, >70 aşırı alım.",
  adx14: "Trend gücü (14) — yüksek = güçlü trend (yön bağımsız).",
  ret20d: "Son 20 günlük getiri (ondalık).",
  ret90d: "Son 90 günlük getiri (ondalık).",
  ema50_slope: "EMA50'nin son 5 bardaki eğimi — trend yönü.",
  proximity_52w: "Fiyatın 52 hafta zirvesine yakınlığı (%, 100 = zirvede).",
  rvol_5d: "Son 5 günün hacminin uzun ortalamaya oranı (göreli hacim).",
  accel: "Momentum ivmesi (kısa vade hız − uzun vade hız).",
  ret20d_z: "20 günlük getirinin 120 günlük dağılıma göre Z-skoru.",
  rel_proximity: "Hisse/endeks oranının 40 günlük göreli zirveye yakınlığı.",
  rel_accel: "Göreli oranın son 20 gündeki ivmesi.",
  stock_40d_ret: "Son 40 günlük getiri (ondalık).",
  sector_5d_excess: "Sektörün 5 günde BIST100'ü aşan getirisi.",
  stock_5d_excess: "Hissenin 5 günde sektörünü aşan getirisi.",
};

export const metricDesc = (k: string) => METRIC_DESC[k] ?? "";
export const algoDesc = (id: string) => ALGO_DESC[id] ?? "";
export const featureDesc = (k: string) => FEATURE_DESC[k] ?? "";

/** Why an algorithm produced no score (gate not passed / data missing). */
const GATE_FAIL: Record<string, string> = {
  momentum_12_1: "Momentum verisi yetersiz (≥14 ay gerekir)",
  trend_leaders: "Trend kapısı geçilemedi (EMA50/200 · RS · ADX koşulları)",
  fifty_two_week: "52h zirvesine uzak ya da hacim/EMA onayı yok",
  sector_rotation_short: "Sektör rotasyonu tespit edilmedi",
  momentum_acceleration: "Momentum hızlanması tespit edilmedi",
  mean_reversion_rsi: "Yeterli veri yok",
  short_momentum_3_1: "Kısa vadeli momentum verisi yok",
  relative_breakout_vs_index: "Göreli kırılım yok",
  residual_momentum: "Residüel momentum verisi yetersiz (endeks/geçmiş)",
};

/** Value-aware verdict for a scoring algorithm (what THIS score means now). */
export function algoVerdict(id: string, sc: number | null): string {
  if (sc == null) return GATE_FAIL[id] ?? "Veri yok · kapı geçilemedi";
  const hi = sc >= 60;
  const lo = sc <= 40;
  switch (id) {
    case "momentum_12_1":
      return hi
        ? "Trend sağlam — son 12 ayda emsallerinden güçlü."
        : lo
          ? "Momentum zayıf — emsallerinin gerisinde."
          : "Orta seviye momentum — evrenin ortalarında.";
    case "trend_leaders":
      return hi
        ? "Trend lideri — endekse göre güçlü ve trend yapısı sağlıklı."
        : "Trend mevcut ama lider seviyenin altında.";
    case "fifty_two_week":
      return hi
        ? "52 hafta zirvesine yakınlık güçlü; trend devamı teyitli."
        : "Zirveye yakın ama onay zayıf.";
    case "sector_rotation_short":
      return hi
        ? "Sektör güçlü dönüyor — hisse sektör içinde lider."
        : "Sektör rotasyonu ılımlı.";
    case "momentum_acceleration":
      return hi ? "Momentum belirgin hızlanıyor." : "Momentum hafif hızlanıyor.";
    case "mean_reversion_rsi":
      return hi
        ? "Aşırı satım — tepki yükselişi olası."
        : lo
          ? "Aşırı alınmış — düzeltme riski."
          : "RSI nötr bölgede.";
    case "short_momentum_3_1":
      return hi
        ? "Kısa vadeli momentum güçlü pozitif."
        : lo
          ? "Kısa vadeli momentum zayıf."
          : "Kısa vadeli momentum nötr.";
    case "relative_breakout_vs_index":
      return hi
        ? "Endeksten bağımsız güçlü kırılım — rotasyon lideri."
        : "Göreli kırılım ılımlı.";
    case "residual_momentum":
      return hi
        ? "Piyasadan bağımsız (residüel) momentum güçlü."
        : lo
          ? "Residüel momentum zayıf — emsallerinin gerisinde."
          : "Orta residüel momentum.";
    default:
      return "";
  }
}

/** Diagnostic (observability) contextual note. */
export function diagNote(id: string, sc: number | null): string {
  if (sc == null) {
    return id === "analyst_consensus"
      ? "Analist kapsaması yok"
      : id === "piotroski_fscore" || id === "quality_value_momentum"
        ? "Fundamental veri yok (ya da banka/sigorta)"
        : id === "bank_quality"
          ? "Banka değil / veri yok"
          : id === "foreign_flow"
            ? "Yabancı akış verisi yok"
            : "Veri yok";
  }
  const hi = sc >= 60;
  const lo = sc <= 35;
  switch (id) {
    case "vol_filter":
      return hi
        ? "Düşük oynaklık — pozisyon güvenle boyutlandırılabilir."
        : sc <= 30
          ? "Yüksek oynaklık — skor tavanı (veto) riski."
          : "Orta oynaklık.";
    case "low_risk_momentum":
      return hi ? "İstikrarlı, düşük-riskli yükseliş." : lo ? "Zayıf / riskli momentum." : "Orta.";
    case "piotroski_fscore":
      return hi ? "Güçlü bilanço kalitesi." : lo ? "Zayıf bilanço sinyalleri." : "Orta kalite.";
    case "analyst_consensus":
      return hi ? "Analistler yukarı yönü görüyor." : lo ? "Sınırlı/negatif analist görünümü." : "Nötr analist görünümü.";
    case "quality_value_momentum":
      return hi ? "Kalite + değer + momentum birlikte güçlü." : lo ? "Zayıf kompozit." : "Orta kompozit.";
    case "value_composite":
      return hi ? "Ucuz — evrenin en yüksek değer dilimi (E/P+B/P)." : lo ? "Pahalı — düşük değer sıralaması." : "Orta değer sıralaması.";
    case "gross_profitability":
      return hi ? "Yüksek brüt kârlılık — kaliteli." : lo ? "Düşük brüt kârlılık." : "Orta brüt kârlılık.";
    case "low_volatility":
      return hi ? "Düşük oynaklık — sakin, istikrarlı." : lo ? "Yüksek oynaklık — riskli." : "Orta oynaklık.";
    case "residual_momentum":
      return hi ? "Güçlü piyasa-bağımsız (residüel) momentum." : lo ? "Zayıf residüel momentum." : "Orta residüel momentum.";
    case "foreign_flow":
      return hi ? "Yabancı girişi güçlü." : lo ? "Yabancı çıkışı." : "Yabancı akışı nötr.";
    case "dilution_flag":
      return sc >= 99 ? "Yakın zamanda sulandırma yok." : "Dikkat: yakın zamanda bedelli artırım.";
    case "bank_quality":
      return hi ? "Sağlam banka bilançosu." : lo ? "Zayıf banka rasyoları." : "Orta banka kalitesi.";
    default:
      return ALGO_DESC[id] ?? "";
  }
}
