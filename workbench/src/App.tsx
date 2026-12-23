import { useState } from "react";
import { readFile } from "./api";
import { AssetUpload } from "./components/AssetUpload";
import { ChatPanel } from "./components/ChatPanel";
import { EditorPane } from "./components/EditorPane";
import { FileTree } from "./components/FileTree";
import { PreviewPane } from "./components/PreviewPane";

export default function App() {
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState("");

  async function handleSelect(path: string) {
    setSelected(path);
    setContent(await readFile(path));
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "280px 1fr 1fr", gap: "12px", padding: "12px" }}>
      <section>
        <h2>文件</h2>
        <FileTree onSelect={handleSelect} />
      </section>
      <section>
        <h2>编辑</h2>
        {selected ? (
          <EditorPane path={selected} content={content} onChange={setContent} />
        ) : (
          <p>选择左侧文件开始编辑</p>
        )}
        <h2>素材</h2>
        <AssetUpload />
      </section>
      <section>
        <h2>聊天</h2>
        <ChatPanel />
        <h2>预览</h2>
        <PreviewPane />
      </section>
    </div>
  );
}
