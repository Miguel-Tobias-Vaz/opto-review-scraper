import { useState } from "react";
import {
  LayoutDashboard,
  Package,
  Play,
  ChevronsRight,
  type LucideIcon,
} from "lucide-react";

export type PageId = "dashboard" | "produtos" | "scraper";

const NAV: { id: PageId; title: string; icon: LucideIcon }[] = [
  { id: "dashboard", title: "Dashboard", icon: LayoutDashboard },
  { id: "produtos", title: "Produtos", icon: Package },
  { id: "scraper", title: "Scraper", icon: Play },
];

interface SidebarProps {
  page: PageId;
  onNavigate: (page: PageId) => void;
  scraperRunning: boolean;
}

export function Sidebar({ page, onNavigate, scraperRunning }: SidebarProps) {
  const [open, setOpen] = useState(true);

  return (
    <nav
      className={`sticky top-0 h-screen shrink-0 border-r transition-all duration-300 ease-in-out ${
        open ? "w-64" : "w-16"
      } border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-2 shadow-sm`}
    >
      <TitleSection open={open} />

      <div className="space-y-1 mb-8">
        {NAV.map(({ id, title, icon: Icon }) => {
          const isSelected = page === id;
          const showPulse = id === "scraper" && scraperRunning;
          return (
            <button
              key={id}
              onClick={() => onNavigate(id)}
              className={`relative flex h-11 w-full items-center rounded-md transition-all duration-200 ${
                isSelected
                  ? "bg-accent-50 dark:bg-accent-900/50 text-accent-700 dark:text-accent-300 shadow-sm border-l-2 border-accent-500"
                  : "text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800 hover:text-gray-900 dark:hover:text-gray-200"
              }`}
            >
              <div className="grid h-full w-12 place-content-center">
                <Icon className="h-4 w-4" />
              </div>
              {open && <span className="text-sm font-medium">{title}</span>}
              {showPulse && (
                <span
                  className={`absolute ${open ? "right-3" : "right-1 top-1"} flex h-2.5 w-2.5`}
                  title="Scraper rodando"
                >
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent-400 opacity-75" />
                  <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-accent-500" />
                </span>
              )}
            </button>
          );
        })}
      </div>

      <ToggleClose open={open} setOpen={setOpen} />
    </nav>
  );
}

function TitleSection({ open }: { open: boolean }) {
  return (
    <div className="mb-6 border-b border-gray-200 dark:border-gray-800 pb-4">
      <div className="flex items-center justify-between rounded-md p-2">
        <div className="flex items-center gap-3">
          <Logo />
          {open && (
            <div>
              <span className="block text-sm font-semibold text-gray-900 dark:text-gray-100">
                OPTO <span className="text-accent-500">Review</span>
              </span>
              <span className="block text-xs text-gray-500 dark:text-gray-400">
                Painel local
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Logo() {
  return (
    <div className="grid size-10 shrink-0 place-content-center overflow-hidden rounded-lg bg-black shadow-sm ring-1 ring-gray-200 dark:ring-gray-700">
      <img
        src="/logo-opto.png"
        alt="OPTO"
        className="h-10 w-10 object-cover"
      />
    </div>
  );
}

function ToggleClose({
  open,
  setOpen,
}: {
  open: boolean;
  setOpen: (v: boolean) => void;
}) {
  return (
    <button
      onClick={() => setOpen(!open)}
      className="absolute bottom-0 left-0 right-0 border-t border-gray-200 dark:border-gray-800 transition-colors hover:bg-gray-50 dark:hover:bg-gray-800"
    >
      <div className="flex items-center p-3">
        <div className="grid size-10 place-content-center">
          <ChevronsRight
            className={`h-4 w-4 transition-transform duration-300 text-gray-500 dark:text-gray-400 ${
              open ? "rotate-180" : ""
            }`}
          />
        </div>
        {open && (
          <span className="text-sm font-medium text-gray-600 dark:text-gray-300">
            Recolher
          </span>
        )}
      </div>
    </button>
  );
}
