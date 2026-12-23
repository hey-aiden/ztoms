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
    <div className="tree">
      <div className="tree__toolbar">
        <span className="tree__label">文件</span>
        <button className="tree__refresh" onClick={() => setRefreshKey((k) => k + 1)}>
          刷新
        </button>
      </div>
      <ul>
        <TreeDir key={refreshKey} path={root} onSelect={onSelect} />
      </ul>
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
    <li>
      <button className="tree__row" onClick={() => setOpen((o) => !o)}>
        <span className="tree__caret">{open ? "▾" : "▸"}</span>
        <span className="tree__dir">{path.split("/").pop()}</span>
      </button>
      {open && (
        <ul className="tree__nested">
          {entries?.map((e) =>
            e.type === "dir" ? (
              <TreeDir key={e.path} path={e.path} onSelect={onSelect} />
            ) : (
              <li key={e.path}>
                <button className="tree__row tree__row--file" onClick={() => onSelect(e.path)}>
                  {e.name}
                </button>
              </li>
            ),
          )}
        </ul>
      )}
    </li>
  );
}
