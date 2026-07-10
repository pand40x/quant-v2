export interface ProductNavItem {
  to: '/' | '/strateji' | '/backtest' | '/veri-sagligi'
  label: string
  title: string
}

export interface ValidationLabTab {
  id: 'backtest' | 'track' | 'strategies' | 'algorithms'
  label: string
  shortLabel: string
  directPath: '/backtest' | '/track' | '/strategies' | '/algorithms'
  question: string
  description: string
}

export const PRODUCT_NAV_ITEMS: ProductNavItem[] = [
  {
    to: '/',
    label: 'MONİTÖR',
    title: 'Anasayfa — MarketPulse + signal tower + master-detail',
  },
  {
    to: '/strateji',
    label: 'STRATEJİ',
    title: 'Aylık açılış sepeti, risk ağırlığı ve stop disiplini',
  },
  {
    to: '/backtest',
    label: 'BACKTEST',
    title: 'Standart sabit 3 yıllık backtest raporu',
  },
  {
    to: '/veri-sagligi',
    label: 'VERİ SAĞLIĞI',
    title: 'Veri kaynaklarının varlık/kapsam/tazelik/PIT sağlık denetimi',
  },
]

export const VALIDATION_LAB_TABS: ValidationLabTab[] = [
  {
    id: 'backtest',
    label: 'Geçmiş Simülasyon',
    shortLabel: 'Backtest',
    directPath: '/backtest',
    question: 'Bu strateji geçmişte nasıl davranırdı?',
    description:
      'Tarih aralığı, Top-N, rebalance, maliyet ve sektör kısıtlarıyla gerçek simülasyon çalıştırır.',
  },
  {
    id: 'track',
    label: 'Canlı Kanıt',
    shortLabel: 'Canlı',
    directPath: '/track',
    question: 'Üretilen sinyaller canlı takipte ne yaptı?',
    description:
      'Geçmişte kaydedilmiş BUY/STRONG_BUY sinyallerinin bugüne kadarki gerçekleşmiş performansını gösterir.',
  },
  {
    id: 'strategies',
    label: 'Algoritma Sağlık',
    shortLabel: 'Sağlık',
    directPath: '/strategies',
    question: 'Tek skorlar production’a göre güçleniyor mu zayıflıyor mu?',
    description:
      'Mevcut Signal.scores verisinden what-if karşılaştırma üretir; canlı backtest değildir.',
  },
  {
    id: 'algorithms',
    label: 'Kütüphane',
    shortLabel: 'Kütüphane',
    directPath: '/algorithms',
    question: 'Skorların ve filtrelerin sözlüğü nedir?',
    description:
      'Çalışan algoritmaların rolünü, referansını, parametrelerini ve versiyonlarını tek yerde açıklar.',
  },
]
