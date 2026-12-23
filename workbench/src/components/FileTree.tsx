import { useEffect, useState } from "react";
import { listFiles } from "../api";
import type { FileEntry } from "../types";

interface FileTreeProps {
  root?: string;
  onSelect: (path: string) => void;
}

export function FileTree({ root = "app", onSelect }: FileTreeProps) {
  const [refreshKey, setRefreshKey] = useState(0);
  return (
    <div>
      <button onClick={() => setRefreshKey((k) => k + 1)}>刷新</button>
      <TreeDir key={refreshKey} path={root} onSelect={onSelect} />
    </div>
  );
}

function TreeDir({ path, onSelect }: { path: string; onSelect: (p: string) => void }) {
  const [entries, setEntries] = useState<FileEntry[] | null>(null);
  const [open, setOpen] = useState(true);

  useEffect(() => {
    listFiles(path)
      .then(setEntries)
      .catch(() => setEntries([]));
  }, [path]);

  return (
    <ul>
      <li>
        <button onClick={() => setOpen((o) => !o)}>
          {open ? "▾" : "▸"} {path.split("/").pop()}
        </button>
      </li>
      {open &&
        entries?.map((e) =>
          e.type === "dir" ? (
            <TreeDir key={e.path} path={e.path} onSelect={onSelect} />
          ) : (
            <li key={e.path}>
              <button onClick={() => onSelect(e.path)}>{e.name}</button>
            </li>
          ),
        )}
    </ul>
  );
}
