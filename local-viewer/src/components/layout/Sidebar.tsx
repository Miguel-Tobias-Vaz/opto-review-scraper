import { useState } from "react";
import {
  LayoutDashboard,
  Package,
  Play,
  ScrollText,
  ChevronsRight,
  type LucideIcon,
} from "lucide-react";

export type PageId = "dashboard" | "produtos" | "scraper" | "logs";

const NAV: { id: PageId; title: string; icon: LucideIcon }[] = [
  { id: "dashboard", title: "Dashboard", icon: LayoutDashboard },
  { id: "produtos", title: "Produtos", icon: Package },
  { id: "scraper", title: "Scraper", icon: Play },
  { id: "logs", title: "Logs", icon: ScrollText },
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
      } border-gray-200 dark:border-neutral-800 bg-white dark:bg-black p-2 shadow-sm`}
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
                  ? "bg-neutral-100 dark:bg-neutral-900 text-neutral-900 dark:text-white shadow-sm border-l-2 border-white"
                  : "text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-neutral-900 hover:text-gray-900 dark:hover:text-gray-200"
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
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-white opacity-75" />
                  <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-white" />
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
    <div className="mb-5 border-b border-neutral-200 dark:border-neutral-800 pb-4">
      <div className={`flex items-center gap-3 ${open ? "px-2 py-1" : "justify-center py-1"}`}>
        <Logo />
        {open && (
          <div className="min-w-0">
            <p className="text-[15px] font-semibold tracking-tight text-black dark:text-white">
              OPTO
            </p>
            <p className="text-[11px] font-medium tracking-[0.14em] uppercase text-neutral-500 dark:text-neutral-400">
              Review
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function Logo() {
  return (
    <img
      src="/logo-opto-bw.png"
      alt="OPTO"
      className="size-9 shrink-0 rounded-lg object-cover ring-1 ring-neutral-200 dark:ring-neutral-700"
    />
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
      className="absolute bottom-0 left-0 right-0 border-t border-gray-200 dark:border-neutral-800 transition-colors hover:bg-gray-50 dark:hover:bg-neutral-900"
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
