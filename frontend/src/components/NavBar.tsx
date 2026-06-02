import { NavLink, Link } from "react-router-dom";
import { Activity, Database, LineChart, Moon, Sun, TrendingUp } from "lucide-react";
import { toggleTheme, useTheme } from "../lib/theme";
import { StatusBar } from "./StatusBar";

const linkBase =
  "inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors";

function navClass({ isActive }: { isActive: boolean }) {
  return `${linkBase} ${
    isActive
      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
  }`;
}

function ThemeToggle() {
  const theme = useTheme();
  const dark = theme === "dark";
  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={dark ? "Açık temaya geç" : "Koyu temaya geç"}
      title={dark ? "Açık tema" : "Koyu tema"}
      className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
    >
      {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

export function NavBar() {
  return (
    <header className="sticky top-0 z-20 w-full border-b border-slate-200 bg-white/85 backdrop-blur dark:border-slate-800 dark:bg-slate-900/85">
      <div className="flex w-full items-center justify-between gap-4 px-6 py-3">
        <Link to="/" className="flex items-center gap-3" aria-label="Ana sayfa">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
            <TrendingUp className="h-5 w-5" />
          </div>
          <div className="leading-tight">
            <div className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-100">
              BIST Quant Tarayıcı
            </div>
            <div className="hidden text-xs text-slate-400 sm:block dark:text-slate-500">
              Momentum &amp; kırılım stratejisi
            </div>
          </div>
        </Link>

        <nav className="flex items-center gap-1.5">
          {/* Eylem — günlük karar */}
          <NavLink to="/" className={navClass} end>
            <Activity className="h-4 w-4 shrink-0" />
            <span className="hidden sm:inline">Monitör</span>
          </NavLink>

          <span className="mx-1 h-6 w-px bg-slate-200 dark:bg-slate-700" />

          {/* Kanıt + Operasyon */}
          <NavLink to="/backtest" className={navClass}>
            <LineChart className="h-4 w-4 shrink-0" />
            <span className="hidden sm:inline">Backtest</span>
          </NavLink>
          <NavLink to="/veri-sagligi" className={navClass}>
            <Database className="h-4 w-4 shrink-0" />
            <span className="hidden sm:inline">Veri Sağlığı</span>
          </NavLink>

          <span className="mx-1 h-6 w-px bg-slate-200 dark:bg-slate-700" />
          <ThemeToggle />
        </nav>
      </div>

      <StatusBar />
    </header>
  );
}
