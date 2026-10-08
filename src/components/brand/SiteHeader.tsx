import Link from "next/link";
import { InstitutoFederalMark } from "./InstitutoFederalMark";
import { ThemeToggle } from "./ThemeToggle";

const LINK_CLASS =
  "rounded-md px-2.5 py-1.5 text-sm font-medium text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-800 dark:hover:text-neutral-100";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b border-neutral-200 bg-white px-4 py-4 sm:px-6 dark:border-neutral-800 dark:bg-neutral-950">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3">
        <Link href="/" className="flex items-center gap-3">
          <InstitutoFederalMark size={32} />
          <span className="text-sm font-semibold tracking-tight text-neutral-900 dark:text-neutral-100">
            Portarias IFSul
          </span>
        </Link>
        <nav className="flex items-center gap-1">
          <Link href="/" className={LINK_CLASS}>
            Portarias
          </Link>
          <Link href="/outros-atos" className={LINK_CLASS}>
            Outros atos
          </Link>
        </nav>
        <ThemeToggle />
      </div>
    </header>
  );
}
