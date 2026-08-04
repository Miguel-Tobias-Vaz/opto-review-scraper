import { useCallback, useEffect, useState } from "react";
import { Moon, Sun, RefreshCw } from "lucide-react";
import { Sidebar, type PageId } from "./components/layout/Sidebar";
import { StatsCards } from "./components/dashboard/StatsCards";
import {
  RecentActivity,
  CategoryBars,
} from "./components/dashboard/RecentActivity";
import { MultiStoreMatches } from "./components/dashboard/MultiStoreMatches";
import { ProductsTable } from "./components/products/ProductsTable";
import { ScraperPanel } from "./components/scraper/ScraperPanel";
import { InventoryPlan } from "./components/scraper/InventoryPlan";
import { LogsPage } from "./components/scraper/LogsPage";
import { fetchProdutos, type Produto } from "./lib/supabase";
import { getStatus, type ScraperStatus } from "./lib/scraperApi";

const PAGE_TITLES: Record<PageId, { title: string; subtitle: string }> = {
  dashboard: {
    title: "Dashboard",
    subtitle: "Visão geral dos produtos no Supabase",
  },
  produtos: {
    title: "Produtos",
    subtitle: "Listagem completa com filtros e specs",
  },
  scraper: {
    title: "Scraper",
    subtitle: "Inicie, pare e acompanhe a coleta",
  },
  logs: {
    title: "Logs",
    subtitle: "Histórico de execuções e quantidade de scrapers rodados",
  },
};

export default function App() {
  const [page, setPage] = useState<PageId>("dashboard");
  const [isDark, setIsDark] = useState(true);
  const [rows, setRows] = useState<Produto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dataWarning, setDataWarning] = useState<string | null>(null);
  const [selected, setSelected] = useState<Produto | null>(null);
  const [filterMultiStore, setFilterMultiStore] = useState(false);
  const [scraperStatus, setScraperStatus] = useState<ScraperStatus | null>(null);
  const [apiOffline, setApiOffline] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
  }, [isDark]);

  const loadData = useCallback(async () => {
    setLoading(true);
    const { rows: data, error: err, warning } = await fetchProdutos();
    setRows(data);
    setError(err);
    setDataWarning(warning);
    setLoading(false);
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const refreshStatus = useCallback(async () => {
    try {
      const status = await getStatus();
      setScraperStatus(status);
      setApiOffline(false);
    } catch {
      setApiOffline(true);
    }
  }, []);

  // Poll do status: 2s com scraper rodando ou na página do scraper, senão 10s
  useEffect(() => {
    refreshStatus();
    const fast = scraperStatus?.running || page === "scraper";
    const interval = setInterval(refreshStatus, fast ? 2000 : 10000);
    return () => clearInterval(interval);
  }, [refreshStatus, scraperStatus?.running, page]);

  // Ao terminar uma execução, recarrega os produtos
  const [wasRunning, setWasRunning] = useState(false);
  useEffect(() => {
    const running = scraperStatus?.running ?? false;
    if (wasRunning && !running) loadData();
    setWasRunning(running);
  }, [scraperStatus?.running, wasRunning, loadData]);

  function openMultiStoreProducts(row?: Produto | null) {
    setFilterMultiStore(true);
    setSelected(row ?? null);
    setPage("produtos");
  }

  const { title, subtitle } = PAGE_TITLES[page];

  return (
    <div className={`flex min-h-screen w-full ${isDark ? "dark" : ""}`}>
      <div className="flex w-full bg-gray-50 dark:bg-black text-gray-900 dark:text-gray-100">
        <Sidebar
          page={page}
          onNavigate={(p) => {
            setPage(p);
            setSelected(null);
            if (p !== "produtos") setFilterMultiStore(false);
          }}
          scraperRunning={scraperStatus?.running ?? false}
        />

        <div className="flex-1 bg-gray-50 dark:bg-black p-6 overflow-auto min-w-0">
          <div className="flex items-center justify-between mb-8">
            <div>
              <h1 className="text-3xl font-bold text-gray-900 dark:text-gray-100">
                {title}
              </h1>
              <p className="text-gray-600 dark:text-gray-400 mt-1">{subtitle}</p>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={loadData}
                disabled={loading}
                title="Recarregar produtos do Supabase"
                className="flex h-10 w-10 items-center justify-center rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-neutral-900 hover:text-gray-900 dark:hover:text-gray-100 transition-colors disabled:opacity-50"
              >
                <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              </button>
              <button
                onClick={() => setIsDark(!isDark)}
                title="Alternar tema"
                className="flex h-10 w-10 items-center justify-center rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-neutral-900 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
              >
                {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {page === "dashboard" && (
            <>
              {error && (
                <div className="mb-6 rounded-lg border border-neutral-500 dark:border-neutral-600 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
                  {error}
                </div>
              )}
              <StatsCards
                rows={rows}
                plan={scraperStatus?.inventory}
                onMultiStoreClick={() => openMultiStoreProducts()}
              />
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
                <div className="lg:col-span-2 space-y-8">
                  <MultiStoreMatches
                    rows={rows}
                    onOpen={() => openMultiStoreProducts()}
                    onSelect={(row) => openMultiStoreProducts(row)}
                  />
                  <RecentActivity
                    rows={rows}
                    onSelect={(row) => {
                      setFilterMultiStore(false);
                      setSelected(row);
                      setPage("produtos");
                    }}
                  />
                  <InventoryPlan inventory={scraperStatus?.inventory ?? {}} />
                </div>
                <CategoryBars rows={rows} />
              </div>
            </>
          )}

          {page === "produtos" && (
            <ProductsTable
              rows={rows}
              loading={loading}
              error={error}
              warning={dataWarning}
              selected={selected}
              onSelect={setSelected}
              onReload={loadData}
              multiStoreOnly={filterMultiStore}
              onMultiStoreOnlyChange={setFilterMultiStore}
            />
          )}

          {page === "scraper" && (
            <ScraperPanel
              status={scraperStatus}
              apiOffline={apiOffline}
              onChanged={refreshStatus}
            />
          )}

          {page === "logs" && <LogsPage />}
        </div>
      </div>
    </div>
  );
}
