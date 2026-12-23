import { useEffect, useState } from "react";
import { listFiles } from "../api";
import type { FileEntry } from "../types";

interface FileTreeProps {
  root?: string;
  onSelect: (path: string) => void;
  selectedPath?: string | null;
}

export function FileTree({ root = "app", onSelect, selectedPath = null }: FileTreeProps) {
  const [refreshKey, setRefreshKey] = useState(0);
  return (
    <div className="tree">
      <div className="tree__toolbar">
        <span className="tree__label">文件</span>
        <button className="tree__refresh" onClick={() => setRefreshKey((k) => k + 1)}>
          刷新
        </button>
      </div>
      <ul className="tree__root">
        <TreeDir
          key={refreshKey}
          path={root}
          onSelect={onSelect}
          selectedPath={selectedPath}
          defaultOpen
        />
      </ul>
    </div>
  );
}

function TreeDir({
  path,
  onSelect,
  selectedPath,
  defaultOpen = false,
}: {
  path: string;
  onSelect: (p: string) => void;
  selectedPath: string | null;
  defaultOpen?: boolean;
}) {
  const [entries, setEntries] = useState<FileEntry[] | null>(null);
  const [open, setOpen] = useState(defaultOpen);

  useEffect(() => {
    listFiles(path)
      .then(setEntries)
      .catch(() => setEntries([]));
  }, [path]);

  const sorted = entries
    ? [...entries].sort((a, b) => {
        if (a.type !== b.type) return a.type === "dir" ? -1 : 1;
        return a.name.localeCompare(b.name);
      })
    : null;

  return (
    <li>
      <button className="tree__row" onClick={() => setOpen((o) => !o)}>
        <span className="tree__caret">{open ? "▾" : "▸"}</span>
        <IconFolder />
        <span className="tree__name tree__name--dir">{path.split("/").pop()}</span>
      </button>
      {open && sorted && (
        <ul className="tree__nested">
          {sorted.map((e) =>
            e.type === "dir" ? (
              <TreeDir key={e.path} path={e.path} onSelect={onSelect} selectedPath={selectedPath} />
            ) : (
              <li key={e.path}>
                <button
                  className={`tree__row tree__row--file${
                    selectedPath === e.path ? " tree__row--selected" : ""
                  }`}
                  onClick={() => onSelect(e.path)}
                >
                  <span className="tree__caret" />
                  <IconFile />
                  <span className="tree__name">{e.name}</span>
                </button>
              </li>
            ),
          )}
        </ul>
      )}
    </li>
  );
}

function IconFolder() {
  return (
    <svg
      className="tree__icon tree__icon--dir"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      width="15"
      height="15"
      aria-hidden="true"
    >
      <path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z" />
    </svg>
  );
}

function IconFile() {
  return (
    <svg
      className="tree__icon tree__icon--file"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      width="14"
      height="14"
      aria-hidden="true"
    >
      <path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z" />
      <path d="M14 2v4a2 2 0 0 0 2 2h4" />
    </svg>
  );
}
