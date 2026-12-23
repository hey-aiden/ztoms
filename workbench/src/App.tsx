import { useState } from "react";
import { readFile } from "./api";
import { AssetUpload } from "./components/AssetUpload";
import { ChatPanel } from "./components/ChatPanel";
import { EditorPane } from "./components/EditorPane";
import { FileTree } from "./components/FileTree";
import { PreviewPane } from "./components/PreviewPane";

type RightTab = "preview" | "code" | "assets";

export default function App() {
  const [tab, setTab] = useState<RightTab>("preview");
  const [chatOpen, setChatOpen] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [content, setContent] = useState("");

  async function handleSelect(path: string) {
    setSelected(path);
    setContent(await readFile(path));
    setTab("code");
  }

  return (
    <div className="app">
      <header className="app__header">
        <div className="app__brand">
          <button
            className="app__collapse"
            onClick={() => setChatOpen((o) => !o)}
            aria-label={chatOpen ? "收起聊天" : "展开聊天"}
            title={chatOpen ? "收起聊天" : "展开聊天"}
          >
            {chatOpen ? "⟨" : "⟩"}
          </button>
          <span className="app__logo">A</span>
          <span className="app__title">AI 建站工作台</span>
        </div>
        <a className="btn btn--ghost" href="/api/export" download="site.zip">
          导出代码
        </a>
      </header>
      <div className="app__body">
        <aside className={`app__chat${chatOpen ? "" : " app__chat--collapsed"}`}>
          <ChatPanel />
        </aside>
        <main className="app__stage">
          <div className="tabs" role="tablist">
            <button
              role="tab"
              aria-selected={tab === "preview"}
              className={`tabs__tab${tab === "preview" ? " tabs__tab--active" : ""}`}
              onClick={() => setTab("preview")}
            >
              预览
            </button>
            <button
              role="tab"
              aria-selected={tab === "code"}
              className={`tabs__tab${tab === "code" ? " tabs__tab--active" : ""}`}
              onClick={() => setTab("code")}
            >
              代码
            </button>
            <button
              role="tab"
              aria-selected={tab === "assets"}
              className={`tabs__tab${tab === "assets" ? " tabs__tab--active" : ""}`}
              onClick={() => setTab("assets")}
            >
              素材
            </button>
          </div>
          <div className="stage__content">
            {tab === "preview" && <PreviewPane />}
            {tab === "code" && (
              <div className="code">
                <div className="code__tree">
                  <FileTree onSelect={handleSelect} selectedPath={selected} />
                </div>
                <div className="code__editor">
                  {selected ? (
                    <EditorPane path={selected} content={content} onChange={setContent} />
                  ) : (
                    <div className="editor__empty">从左侧文件列表选择文件，开始编辑代码</div>
                  )}
                </div>
              </div>
            )}
            {tab === "assets" && <AssetUpload />}
          </div>
        </main>
      </div>
    </div>
  );
}
