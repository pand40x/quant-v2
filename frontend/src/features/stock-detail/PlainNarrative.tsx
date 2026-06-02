import type { SignalRow } from '@/lib/api'

/** Build a single paragraph-style "why" story by stringing together the
 * strongest signals. More natural than the previous bullet list — the
 * investor wants to read it like a colleague explaining why this name. */
function buildStory(signal: SignalRow): { positives: string[]; risks: string[] } {
  const positives: string[] = []
  const risks: string[] = []

  const momRank = signal.features.mom_xs_rank
  const momPct = signal.features.mom_12_1
  const rsi = signal.features.rsi
  const z = signal.features.zscore_20d_cum
  const atrPct = signal.features.atr_pct
  const fscore = signal.features.fscore
  const upside = signal.features.analyst_upside_pct

  // === Positives ===
  if (momRank !== undefined && momRank >= 80 && momPct !== undefined) {
    positives.push(
      `**Trend liderliği:** Son 12 ayda %${(momPct * 100).toFixed(0)} kazandırarak BIST100 evrenindeki en güçlü ${100 - Math.floor(momRank)}'inci dilime girdi. Momentum etkisi (Jegadeesh & Titman 1993) bu tür hisselerin trendlerini sürdürdüğünü gösteriyor.`
    )
  } else if (momRank !== undefined && momRank >= 60 && momPct !== undefined) {
    positives.push(
      `**Trend güçlü:** Son 12 ayda %${(momPct * 100).toFixed(0)} kazanmış — evrenin üst yarısında konumlanıyor.`
    )
  }

  if (rsi !== undefined && rsi < 35 && z !== undefined && z < -1) {
    positives.push(
      `**Geri dönüş fırsatı:** RSI ${rsi.toFixed(0)} ile aşırı satılmış, son 20 günün düşüşü tarihsel dağılımın çok altında (Z = ${z.toFixed(1)}). Bu kombinasyon mean-reversion'ın klasik sinyali.`
    )
  } else if (rsi !== undefined && rsi >= 45 && rsi <= 65) {
    positives.push(
      `**Dengeli teknik:** RSI ${rsi.toFixed(0)} ile sağlıklı yükseliş bandında — aşırı alım/satım baskısı yok.`
    )
  }

  if (atrPct !== undefined && atrPct < 0.045) {
    positives.push(
      `**Kontrollü oynaklık:** Günlük tipik dalgalanma %${(atrPct * 100).toFixed(1)} — pozisyon boyutlandırmasını daha rahat planlayabilirsin.`
    )
  }

  if (fscore !== undefined && fscore >= 7) {
    positives.push(
      `**Bilanço sağlam:** Piotroski F-Score ${Math.round(fscore)}/9 — kârlılık, borç ve verimlilik kriterlerinin büyük çoğunluğu olumlu. Akademik araştırmalar F≥7 hisselerin uzun vadede ortalamadan yüksek getiri sağladığını gösteriyor.`
    )
  }

  if (upside !== undefined && upside > 0.15) {
    positives.push(
      `**Analist desteği:** Konsensüs fiyat hedefi mevcut fiyatın %${(upside * 100).toFixed(0)} üzerinde — kapsanan analistler getiri potansiyeli görüyor.`
    )
  }

  // === Risks ===
  if (atrPct !== undefined && atrPct > 0.06) {
    risks.push(
      `**Yüksek oynaklık:** Günlük tipik hareket %${(atrPct * 100).toFixed(1)} — geniş stop gerekir, ufak pozisyon önerilir.`
    )
  }

  if (rsi !== undefined && rsi > 75) {
    risks.push(
      `**Aşırı alım:** RSI ${rsi.toFixed(0)} klasik aşırı alım bölgesinde — kısa vadeli geri çekilme riski yüksek.`
    )
  }

  if (fscore !== undefined && fscore < 5) {
    risks.push(
      `**Zayıf bilanço:** F-Score ${Math.round(fscore)}/9 — kalite kriterlerinin yarısından azı geçti, temel risk var.`
    )
  }

  if (signal.regime === 'BEAR') {
    risks.push(
      `**Ayı piyasası:** BIST100 200-günlük ortalamasının altında. Momentum stratejileri bu rejimde daha zayıf çalışır; analiz pencereni daraltıp pozisyonu küçük tut.`
    )
  } else if (signal.regime === 'PANIC') {
    risks.push(
      `**Panik rejimi:** Endeks volatilitesi veya kur stresi olağandışı yüksek. Çoğu strateji bu rejimde aksar; nakitte kalmak güvenli yol olabilir.`
    )
  } else if (signal.regime === 'UNKNOWN') {
    risks.push(
      `**Rejim belirsiz:** Endeks verisi yetersiz — gevşek konservatif (skor 50 tavanı) uygulandı.`
    )
  }

  if (signal.veto_reasons.length > 0) {
    risks.push(
      `**Otomatik uyarılar tetiklendi:** ${signal.veto_reasons.length} adet veto fire etti (örn. ${signal.veto_reasons.slice(0, 2).join(', ')}). Score Breakdown'da detaylarına bak.`
    )
  }

  // === Generic catch ===
  if (positives.length === 0) {
    positives.push(
      `Bu hisse için belirgin tematik olumlu sinyal yok — combined skoru ${Math.round(signal.combined_score)} büyük ölçüde regime + analist desteği gibi yumuşak faktörlerden geliyor.`
    )
  }

  return { positives, risks }
}

function renderMarkdownBold(text: string) {
  // Quick **bold** parser — only **...** segments become <strong>.
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((p, i) =>
    p.startsWith('**') && p.endsWith('**') ? (
      <strong key={i} className="text-foreground">{p.slice(2, -2)}</strong>
    ) : (
      <span key={i}>{p}</span>
    )
  )
}

/** Map raw exit_reason enum → Turkish one-liner for the exit banner. */
const EXIT_REASON_LABEL: Record<string, string> = {
  momentum_decay: 'Momentum çöktü',
  regime_flip: 'Piyasa rejimi değişti',
  f_score_collapse: 'Bilanço kalitesi düştü',
  vol_spike: 'Volatilite patlaması',
}

export default function PlainNarrative({ signal }: { signal: SignalRow }) {
  const { positives, risks } = buildStory(signal)

  const verdict =
    signal.label === 'STRONG_BUY' ? { tone: 'pos', text: 'Yüksek conviction — birden çok sinyal pozitif konverj ediyor.' }
    : signal.label === 'BUY' ? { tone: 'pos-soft', text: 'Pozitif sinyaller baskın, ama mutlak güçlü değil.' }
    : signal.label === 'HOLD' ? { tone: 'warn', text: 'Karışık görüntü — alım için yeterince güçlü değil; mevcut pozisyon korunabilir.' }
    : { tone: 'neg', text: 'Sinyallerin çoğu negatif — yeni alım önerilmez.' }

  // take_profit gain pct vs last_price — guards div-by-zero AND undefined.
  // (Old Signal docs predate take_profit/stop_loss, so the field is missing
  // from the projection — `!= null` catches both null and undefined.)
  const tpGainPct =
    signal.take_profit != null && typeof signal.last_price === 'number' && signal.last_price > 0
      ? ((signal.take_profit - signal.last_price) / signal.last_price) * 100
      : null

  const exitLabel = signal.exit_reason ? EXIT_REASON_LABEL[signal.exit_reason] ?? signal.exit_reason : null

  return (
    <div className="rounded border border-border bg-card p-4">
      {exitLabel && (
        <div className="mb-4 rounded border-2 border-neg bg-neg/15 p-3 font-mono text-sm text-foreground">
          <strong className="text-neg">🚪 ÇIKIŞ SİNYALİ:</strong>{' '}
          <span className="font-semibold">{exitLabel}.</span>{' '}
          Dün BUY rating'indeydi, bugün düştü ve tetikleyici net — pozisyonu kapatmayı ciddi şekilde değerlendir.
        </div>
      )}
      <h3 className="mb-3 font-mono text-xs uppercase tracking-widest text-muted-foreground">
        Sade Anlatım — Niye Seçildi
      </h3>

      <div className={`mb-4 rounded border-l-2 p-3 font-mono text-sm text-foreground ${
        verdict.tone === 'pos' ? 'border-pos bg-pos/10'
        : verdict.tone === 'pos-soft' ? 'border-pos-soft bg-pos-soft/10'
        : verdict.tone === 'warn' ? 'border-warn bg-warn/10'
        : 'border-neg bg-neg/10'
      }`}>
        <strong className="font-semibold">
          {signal.symbol} → {signal.label.replace('_', ' ')}, skor {Math.round(signal.combined_score)}/100.
        </strong>{' '}
        {verdict.text}
      </div>

      {positives.length > 0 && (
        <div className="mb-4">
          <h4 className="mb-2 font-mono text-[10px] uppercase tracking-wider text-pos-soft">
            ↑ Neden seçildi
          </h4>
          <div className="space-y-2">
            {positives.map((p, i) => (
              <p key={i} className="font-mono text-xs leading-relaxed text-foreground/85">
                {renderMarkdownBold(p)}
              </p>
            ))}
          </div>
        </div>
      )}

      {risks.length > 0 && (
        <div className="mb-4">
          <h4 className="mb-2 font-mono text-[10px] uppercase tracking-wider text-warn">
            ↓ Risk uyarıları
          </h4>
          <div className="space-y-2">
            {risks.map((r, i) => (
              <p key={i} className="font-mono text-xs leading-relaxed text-foreground/85">
                {renderMarkdownBold(r)}
              </p>
            ))}
          </div>
        </div>
      )}

      {signal.stop_loss != null && (
        <div className="mt-4 rounded border-l-2 border-accent bg-accent/5 p-3 font-mono text-xs text-foreground">
          {signal.suggested_position_pct != null && signal.suggested_position_pct > 0 && (
            <p className="mb-2 text-foreground">
              Önerilen pozisyon büyüklüğü: portföyün{' '}
              <strong className="text-accent">%{(signal.suggested_position_pct * 100).toFixed(1)}</strong>
              'i.{' '}
              <span className="text-muted-foreground">
                Bu rakam conviction (skor), volatilite ve rejim hesaba katılarak hesaplandı.
              </span>
            </p>
          )}
          <strong className="text-accent">Çıkış planı:</strong> Eğer fiyat ₺{signal.stop_loss.toFixed(2)} altına düşerse, normal volatilitenin ötesinde bir hareket var → pozisyonu kapat. Pozisyon büyüklüğü olarak portföyün %5-8'ini geçme; aynı sektörde 2+ pozisyon varsa toplam %15'i geçme.
        </div>
      )}

      {signal.take_profit != null && typeof signal.last_price === 'number' && (
        <div className="mt-3 rounded border-l-2 border-pos bg-pos/5 p-3 font-mono text-xs text-foreground">
          <strong className="text-pos">Kâr alma seviyesi:</strong> ₺{signal.take_profit.toFixed(2)} (mevcut ₺{signal.last_price.toFixed(2)} + ATR×4).
          {tpGainPct !== null && (
            <> Yaklaşık %{tpGainPct.toFixed(1)} kazançta otomatik kapatma için trailing seviye olarak kullan.</>
          )}
        </div>
      )}

      <div className="mt-3 rounded border border-muted/40 bg-muted/10 p-3 font-mono text-[10px] leading-snug text-muted-foreground">
        ⚠ <strong className="text-foreground">Bu yatırım tavsiyesi değildir.</strong> Sinyaller geçmiş veriden türetilir, gelecek getiriyi garanti etmez. Karar tamamen sana ait.
      </div>
    </div>
  )
}
