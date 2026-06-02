import { Routes, Route, Navigate } from "react-router-dom";
import { NavBar } from "./components/NavBar";
import BacktestPage from "./pages/BacktestPage";
import DataHealthPage from "./pages/DataHealthPage";
import MonitorPage from "./pages/MonitorPage";
import StockDetailPage from "./pages/StockDetailPage";

export default function App() {
  return (
    <div className="flex min-h-full flex-col">
      <NavBar />
      <main className="w-full flex-1 px-6 py-6">
        <Routes>
          <Route path="/" element={<MonitorPage />} />
          <Route path="/backtest" element={<BacktestPage />} />
          {/* legacy paths → redirect to the new home / location */}
          <Route path="/monitor" element={<Navigate to="/" replace />} />
          <Route path="/validation" element={<Navigate to="/backtest" replace />} />
          <Route path="/veri-sagligi" element={<DataHealthPage />} />
          <Route path="/stocks/:symbol" element={<StockDetailPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="w-full border-t border-slate-200 px-6 py-4 text-xs text-slate-400 dark:border-slate-800 dark:text-slate-500">
        BIST Quant Tarayıcı · Veriler bilgilendirme amaçlıdır, yatırım tavsiyesi
        değildir.
      </footer>
    </div>
  );
}
