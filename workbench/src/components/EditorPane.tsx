import { useState } from "react";
import Editor from "@monaco-editor/react";
import { saveFile } from "../api";

interface EditorPaneProps {
  path: string;
  content: string;
  onChange: (content: string) => void;
}

function languageFor(path: string): string {
  if (/\.tsx?$/.test(path)) return "typescript";
  if (/\.jsx?$/.test(path)) return "javascript";
  if (path.endsWith(".json")) return "json";
  if (path.endsWith(".css")) return "css";
  if (path.endsWith(".html")) return "html";
  if (path.endsWith(".sql")) return "sql";
  if (path.endsWith(".md")) return "markdown";
  return "plaintext";
}

export function EditorPane({ path, content, onChange }: EditorPaneProps) {
  const [message, setMessage] = useState<string | null>(null);
  const [ok, setOk] = useState(true);
  const [saving, setSaving] = useState(false);

  async function handleSave() {
    setSaving(true);
    const result = await saveFile(path, content);
    setSaving(false);
    setOk(result.ok);
    setMessage(
      result.ok
        ? result.triggered
          ? `已保存，触发 ${result.triggered}`
          : "已保存"
        : `保存失败: ${result.message}`,
    );
  }

  return (
    <>
      <div className="editor__bar">
        <span className="editor__path">{path}</span>
        {message && (
          <span className={`editor__msg ${ok ? "editor__msg--ok" : "editor__msg--err"}`} data-testid="save-message">
            {message}
          </span>
        )}
        <button className="btn btn--primary" onClick={handleSave} disabled={saving}>
          保存
        </button>
      </div>
      <div className="editor__canvas">
        <Editor
          height="100%"
          defaultLanguage={languageFor(path)}
          value={content}
          onChange={(v) => onChange(v ?? "")}
        />
      </div>
    </>
  );
}
