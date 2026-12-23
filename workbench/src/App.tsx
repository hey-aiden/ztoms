import { useState } from "react";
import { readFile } from "./api";
import { AssetUpload } from "./components/AssetUpload";
import { ChatPanel } from "./components/ChatPanel";
import { EditorPane } from "./components/EditorPane";
import { FileTree } from "./components/FileTree";
import { PreviewPane } from "./components/PreviewPane";

type RightView = "preview" | "code";

export default function App() {
  const [view, setView] = useState<RightView>("preview");
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState("");

  async function handleSelect(path: string) {
    setSelected(path);
    setContent(await readFile(path));
    setView("code");
  }

  return (
    <div className="app">
      <header className="app__header">
        <div className="app__brand">
          <span className="app__logo">A</span>
          <span className="app__title">AI 建站工作台</span>
        </div>
        <div className="app__tabs" role="tablist">
          <button
            className={`tab${view === "preview" ? " tab--active" : ""}`}
            onClick={() => setView("preview")}
          >
            预览
          </button>
          <button
            className={`tab${view === "code" ? " tab--active" : ""}`}
            onClick={() => setView("code")}
          >
            代码
          </button>
        </div>
      </header>
      <div className="app__body">
        <aside className="app__chat">
          <ChatPanel />
          <AssetUpload />
        </aside>
        <main className="app__stage">
          {view === "preview" ? (
            <PreviewPane />
          ) : (
            <div className="code">
              <div className="code__tree">
                <FileTree onSelect={handleSelect} />
              </div>
              <div className="code__editor">
                {selected ? (
                  <EditorPane path={selected} content={content} onChange={setContent} />
                ) : (
                  <div className="editor__empty">选择左侧文件开始编辑</div>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
