import { useState, type ReactNode } from "react";
import { Moon, Sun } from "lucide-react";
import { Button } from "@/shared/ui/button";
import { ConfirmDialog } from "@/shared/components/confirm-dialog";
import { useApp, type Step } from "@/shared/lib/store";
import { useTheme } from "@/shared/hooks/use-theme";
import { cn } from "@/shared/lib/utils";
import logo from "@/shared/assets/logo.png";

const STEPS: { id: Step; label: string }[] = [
  { id: "select", label: "Select" },
  { id: "report", label: "Report" },
  { id: "options", label: "Options" },
  { id: "progress", label: "Compress" },
  { id: "results", label: "Done" },
];

export function Shell({ children }: { children: ReactNode }) {
  const { step, folders, files, patch } = useApp();
  const [askHome, setAskHome] = useState(false);
  const { theme, toggle } = useTheme();
  const current = STEPS.findIndex((s) => s.id === step);

  // The title is a way back to the start, except on the start page itself and while a run is going.
  const canGoHome = step !== "welcome" && step !== "progress";
  // Only ask when chosen files would be thrown away.
  const needsConfirm =
    (folders.length > 0 || files.length > 0) && step !== "results";

  const goHome = () => {
    setAskHome(false);
    useApp.getState().reset();
    patch({ step: "welcome" });
  };

  const brand = (
    <>
      <img src={logo} alt="" className="size-11 rounded-xl object-contain" />
      Convenient Compressor
    </>
  );

  return (
    <div className="mx-auto min-h-screen max-w-5xl px-5 pb-16">
      <header className="flex items-center gap-1 pt-10 pb-5">
        {canGoHome ? (
          <button
            type="button"
            title="Back to the start"
            onClick={() => (needsConfirm ? setAskHome(true) : goHome())}
            className="display flex flex-1 items-center gap-3 rounded-xl text-left text-2xl font-bold tracking-tight transition-opacity hover:opacity-70 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none sm:text-3xl"
          >
            {brand}
          </button>
        ) : (
          <div className="display flex flex-1 items-center gap-3 text-2xl font-bold tracking-tight sm:text-3xl">
            {brand}
          </div>
        )}
        <Button
          variant="ghost"
          size="sm"
          className="size-9 px-0"
          title={theme === "dark" ? "Light mode" : "Dark mode"}
          aria-label={
            theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
          }
          onClick={toggle}
        >
          {theme === "dark" ? <Sun /> : <Moon />}
        </Button>
      </header>

      {current >= 0 && (
        <ol className="mb-8 flex text-sm">
          {STEPS.map((s, i) => (
            <li
              key={s.id}
              className={cn(
                "flex-1 border-b-2 pb-2.5 font-medium text-muted-foreground",
                i < current && "border-primary text-primary",
                i === current && "border-primary font-bold text-foreground",
                i > current && "border-border",
              )}
            >
              {i < current ? "\u2713 " : ""}
              {s.label}
            </li>
          ))}
        </ol>
      )}

      <main key={step} className="page-in">
        {children}
      </main>

      {askHome && (
        <ConfirmDialog
          title="Go back to the start?"
          body="The files you picked will be cleared. Your format and quality choices are kept."
          confirmLabel="Go to the start"
          cancelLabel="Stay here"
          onConfirm={goHome}
          onCancel={() => setAskHome(false)}
        />
      )}
    </div>
  );
}
