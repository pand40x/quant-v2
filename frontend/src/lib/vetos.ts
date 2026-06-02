/** Human-readable Turkish labels + explanations for backend veto reasons.
 *
 * Each veto entry has:
 *  - label: short tag shown in compact lists/badges
 *  - title: full sentence shown on detail pages / tooltips
 *  - severity: 'info' | 'warn' | 'danger' for visual styling
 */

export type VetoSeverity = 'info' | 'warn' | 'danger'

export interface VetoInfo {
  key: string
  label: string
  title: string
  severity: VetoSeverity
}

const VETO_TABLE: Record<string, Omit<VetoInfo, 'key'>> = {
  no_fundamentals: {
    label: 'Bilanço yok',
    title:
      'Bilanço verisi yok — F-Score hesaplanamadı. Sadece teknik sinyaller ile STRONG_BUY verilmedi (60 tavanı uygulandı).',
    severity: 'warn',
  },
  bank_fundamentals_excluded: {
    label: 'Banka — F-Score uygulanmadı',
    title:
      'Bankalar için Piotroski F-Score endüstriyel kriterleri (cari oran, OCF, brüt marj) anlamlı değil — bu yüzden F-Score skor üretmedi. Diğer 3 sinyal (momentum + mean reversion + analyst) ile karar verildi; skor tavanı 75 olarak yumuşatıldı.',
    severity: 'info',
  },
  bank_fundamentals_insufficient: {
    label: 'Banka — yeterli veri yok',
    title:
      'Banka bilanço yapısı tespit edildi ancak BankFScore hesabı için en az 3 kriter değerlendirilemedi (özsermaye / aktifler / kâr değişimi verisi eksik). Kalite belirsiz; skor tavanı 75 ile sınırlandı.',
    severity: 'warn',
  },
  bank_low_quality: {
    label: 'Banka kalitesi düşük',
    title:
      'BankFScore < 60: zayıf sermaye yeterliği, daralan bilanço veya kâr/ROE bozulması. Skor tavanı 65 — STRONG_BUY hak edilmedi.',
    severity: 'danger',
  },
  bank_medium_quality: {
    label: 'Banka kalitesi orta',
    title:
      'BankFScore 60-80 arası: sermaye yeterliği yeterli ama strong tier değil, kârlılık veya büyüme tutarsız. Skor tavanı 80 — BUY mümkün ama STRONG_BUY için diğer sinyallerin onaylaması yetersiz.',
    severity: 'warn',
  },
  insurance_low_quality: {
    label: 'Sigorta kalitesi düşük',
    title:
      'InsuranceQualityScore < 60: zayıf sermaye yeterliği, kâr veya ROE bozulması. Sigorta firması için solvency riski yüksek. Skor tavanı 65 — STRONG_BUY hak edilmedi.',
    severity: 'danger',
  },
  insurance_medium_quality: {
    label: 'Sigorta kalitesi orta',
    title:
      'InsuranceQualityScore 60-80 arası: sermaye yeterliği var ama strong tier değil. Sigorta için sermaye eşikleri bankalardan yüksek (teknik karşılıklar nedeniyle). Skor tavanı 78.',
    severity: 'warn',
  },
  sparse_fundamentals: {
    label: 'Az kriterli F-Score',
    title:
      '7 kriterden az değerlendirme yapılabildi (bilanço alanları eksik). Skor 65 ile sınırlandı.',
    severity: 'warn',
  },
  low_quality: {
    label: 'Düşük kaliteli bilanço',
    title:
      'F-Score oranı %55 altında (Piotroski "düşük kalite" eşiği). Skor 50 ile sınırlandı.',
    severity: 'danger',
  },
  f_below_7: {
    label: 'Orta kaliteli bilanço',
    title:
      'F-Score oranı %55-78 arası — kalite tamamen onaylanmadı. Skor 60 ile sınırlandı, STRONG_BUY verilmedi.',
    severity: 'info',
  },
  panic_regime: {
    label: 'Piyasa paniği',
    title:
      'BIST100 endeksinin 60g ATR/fiyat oranı %4 üzerinde — olağandışı volatilite. Skor 40 ile sınırlandı (AVOID).',
    severity: 'danger',
  },
  momentum_in_bear: {
    label: 'Ayıda yüksek momentum',
    title:
      'Ayı piyasasında yüksek momentum güvenilmez — momentum skoru ortalamadan düşürüldü ve toplam 65 ile sınırlandı.',
    severity: 'warn',
  },
  unknown_regime: {
    label: 'Rejim belirsiz',
    title:
      'BIST100 endeks verisi 200 bardan az — piyasa rejimi sınıflandırılamadı. Fail-safe: skor 50 ile sınırlandı.',
    severity: 'warn',
  },
}

export function vetoInfo(key: string): VetoInfo {
  const entry = VETO_TABLE[key]
  if (entry) return { key, ...entry }
  return {
    key,
    label: key,
    title: key,
    severity: 'info',
  }
}

export function vetoBadgeClasses(severity: VetoSeverity): string {
  switch (severity) {
    case 'danger':
      return 'bg-neg/15 text-neg-soft border border-neg/30'
    case 'warn':
      return 'bg-warn/15 text-warn border border-warn/30'
    case 'info':
    default:
      return 'bg-muted text-muted-foreground border border-border'
  }
}
