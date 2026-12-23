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
  const [saving, setSaving] = useState(false);

  async function handleSave() {
    setSaving(true);
    const result = await saveFile(path, content);
    setSaving(false);
    setMessage(
      result.ok
        ? result.triggered
          ? `已保存，触发 ${result.triggered}`
          : "已保存"
        : `保存失败: ${result.message}`,
    );
  }

  return (
    <div>
      <div>
        <span>{path}</span>
        <button onClick={handleSave} disabled={saving}>
          保存
        </button>
        {message && <div data-testid="save-message">{message}</div>}
      </div>
      <Editor
        height="400px"
        defaultLanguage={languageFor(path)}
        value={content}
        onChange={(v) => onChange(v ?? "")}
      />
    </div>
  );
}
