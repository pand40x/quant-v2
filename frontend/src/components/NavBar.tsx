import { NavLink } from "react-router-dom";
import { Activity, LineChart, ShieldCheck, TrendingUp } from "lucide-react";

const linkBase =
  "inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors";

function navClass({ isActive }: { isActive: boolean }) {
  return `${linkBase} ${
    isActive
      ? "bg-slate-900 text-white"
      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
  }`;
}

export function NavBar() {
  return (
    <header className="sticky top-0 z-20 w-full border-b border-slate-200 bg-white/85 backdrop-blur">
      <div className="flex w-full items-center justify-between gap-4 px-6 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white">
            <TrendingUp className="h-5 w-5" />
          </div>
          <div className="leading-tight">
            <div className="text-base font-bold tracking-tight text-slate-900">
              BIST Quant Tarayıcı
            </div>
            <div className="text-xs text-slate-400">
              Momentum &amp; kırılım stratejisi
            </div>
          </div>
        </div>

        <nav className="flex items-center gap-1.5">
          <NavLink to="/" className={navClass} end>
            <LineChart className="h-4 w-4" />
            Backtest Raporu
          </NavLink>
          <NavLink to="/monitor" className={navClass}>
            <Activity className="h-4 w-4" />
            Canlı Monitör
          </NavLink>
          <NavLink to="/validation" className={navClass}>
            <ShieldCheck className="h-4 w-4" />
            Validasyon
          </NavLink>
        </nav>
      </div>
    </header>
  );
}
