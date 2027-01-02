import { useState } from "react";
import {
  FileVideo,
  Folder,
  FolderOpen,
  Image as ImageIcon,
  Monitor,
  X,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/shared/ui/button";
import { ContinueButton } from "@/shared/components/continue-button";
import { Checkbox } from "@/shared/ui/checkbox";
import { Input } from "@/shared/ui/input";
import { FolderBrowser } from "@/shared/components/folder-browser";
import { ScanPanel } from "@/shared/components/scan-panel";
import { baseName, dirName } from "@/shared/lib/format";
import { AndroidIcon } from "@/features/select/android-icon";
import { PhoneDialog } from "@/features/select/phone-dialog";
import { scanAndRoute } from "@/features/select/scan";
import { useApp } from "@/shared/lib/store";
import { cn } from "@/shared/lib/utils";

const KINDS = [
  { value: "both", label: "Both" },
  { value: "image", label: "Photos only" },
  { value: "video", label: "Videos only" },
] as const;

const VIDEO_FILE = /\.(mp4|mov|mkv|avi|wmv|m4v|webm|ts|mts|m2ts|flv)$/i;

function Row({
  icon: Icon,
  name,
  meta,
  onRemove,
}: {
  icon: LucideIcon;
  name: string;
  meta: string;
  onRemove: () => void;
}) {
  return (
    <li className="flex items-center gap-3 rounded-xl border bg-card px-4 py-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-data/15 text-data">
        <Icon className="size-5" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium">{name}</div>
        <div className="truncate text-sm text-muted-foreground" title={meta}>
          {meta}
        </div>
      </div>
      <Button
        variant="ghost"
        size="icon"
        aria-label={"Remove " + name}
        onClick={onRemove}
      >
        <X />
      </Button>
    </li>
  );
}

export function Select() {
  const { folders, files, recursive, scanKind, patch } = useApp();
  const [paste, setPaste] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [browse, setBrowse] = useState(false);
  const [phone, setPhone] = useState(false);
  const count = folders.length + files.length;
  const empty = count === 0;

  const addFolders = (ps: string[]) =>
    patch({ folders: [...new Set([...folders, ...ps])] });
  const addFiles = (ps: string[]) =>
    patch({ files: [...new Set([...files, ...ps])] });

  const next = async () => {
    setBusy(true);
    setMsg("");
    const err = await scanAndRoute();
    setBusy(false);
    setMsg(err);
  };

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="display text-center text-4xl font-extrabold tracking-tight sm:text-5xl">
        Add your photos and videos
      </h1>
      <p className="mx-auto mt-3 mb-6 max-w-xl text-center text-muted-foreground">
        Pick folders or single files. Nothing is changed yet.
      </p>

      <div
        className={cn(
          "rounded-2xl border bg-card px-6 text-center",
          empty ? "py-12" : "py-5",
        )}
      >
        {empty && (
          <>
            <FolderOpen className="mx-auto size-10 text-data" />
            <p className="mt-3 text-muted-foreground">Nothing added yet</p>
          </>
        )}
        <Button
          size="lg"
          variant={empty ? "default" : "outline"}
          className={cn("h-12 rounded-xl px-8 text-base", empty && "mt-5")}
          onClick={() => setBrowse(true)}
        >
          <Monitor />
          {empty ? "Browse your computer" : "Add more"}
        </Button>
        <Button
          size="lg"
          className={cn(
            "ml-3 h-12 rounded-xl bg-data px-6 text-base text-white hover:bg-data/85",
            empty && "mt-5",
          )}
          onClick={() => setPhone(true)}
        >
          <AndroidIcon className="size-5 text-white" />
          Move from Android
        </Button>
        <div className="mt-4">
          {showPaste ? (
            <Input
              autoFocus
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  const v = paste.trim().replace(/^"|"$/g, "");
                  if (v) addFolders([v]);
                  setPaste("");
                }
              }}
              placeholder="Paste a folder path and press Enter"
              className="mx-auto max-w-md"
            />
          ) : (
            <button
              type="button"
              className="text-sm text-muted-foreground underline hover:text-foreground"
              onClick={() => setShowPaste(true)}
            >
              Paste a folder path instead
            </button>
          )}
        </div>
      </div>

      {count > 0 && (
        <ul className="mt-6 space-y-2">
          {folders.map((p) => (
            <Row
              key={"d" + p}
              icon={Folder}
              name={baseName(p)}
              meta={p}
              onRemove={() =>
                patch({ folders: folders.filter((x) => x !== p) })
              }
            />
          ))}
          {files.map((p) => (
            <Row
              key={"f" + p}
              icon={VIDEO_FILE.test(p) ? FileVideo : ImageIcon}
              name={baseName(p)}
              meta={dirName(p)}
              onRemove={() => patch({ files: files.filter((x) => x !== p) })}
            />
          ))}
        </ul>
      )}

      <fieldset className="mt-6 flex flex-wrap items-center justify-center gap-2">
        <legend className="sr-only">What to look for</legend>
        <span aria-hidden className="text-sm text-muted-foreground">Look for</span>
        {KINDS.map((k) => (
          <label
            key={k.value}
            className={cn(
              "cursor-pointer rounded-full border px-4 py-1.5 text-sm has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
              scanKind === k.value ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-accent",
            )}
          >
            <input
              type="radio"
              name="scan-kind"
              className="sr-only"
              checked={scanKind === k.value}
              onChange={() => patch({ scanKind: k.value })}
            />
            {k.label}
          </label>
        ))}
      </fieldset>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        {folders.length > 0 ? (
          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={recursive}
              onCheckedChange={(v) => patch({ recursive: v === true })}
            />
            Include folders inside folders
          </label>
        ) : (
          <span className="text-sm text-muted-foreground">
            {count ? "" : "Add something to continue."}
          </span>
        )}
        <ContinueButton disabled={empty || busy} onClick={next} />
      </div>
      <ScanPanel />
      {msg && <p className="mt-3 text-center text-sm text-muted-foreground">{msg}</p>}

      {phone && (
        <PhoneDialog
          onClose={() => setPhone(false)}
          onCompress={(folder) => {
            setPhone(false);
            patch({ folders: [...new Set([...folders, folder])], recursive: true });
            void next();
          }}
        />
      )}

      {browse && (
        <FolderBrowser
          title="Add photos, videos or folders"
          onClose={() => setBrowse(false)}
          onPick={(p) => {
            addFolders([p]);
            setBrowse(false);
          }}
          onPickFiles={(ps) => {
            addFiles(ps);
            setBrowse(false);
          }}
        />
      )}
    </div>
  );
}
