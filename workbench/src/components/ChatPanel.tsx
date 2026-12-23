import { useEffect, useRef, useState, type FormEvent } from "react";
import { getSession, sendChat } from "../api";
import type { SseEvent } from "../types";
import { ToolStatus } from "./ToolStatus";

interface Message {
  id: number;
  role: "user" | "assistant";
  text: string;
  files_changed?: string[];
}

export function ChatPanel() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [live, setLive] = useState<{ text: string; tools: SseEvent[] }>({ text: "", tools: [] });
  const [userCount, setUserCount] = useState(0);
  const [maxInputs, setMaxInputs] = useState(2);
  const nextId = useRef(1);

  const limitReached = userCount >= maxInputs;

  useEffect(() => {
    getSession()
      .then((s) => {
        const loaded = s.messages.map((m, i) => ({
          id: i + 1,
          role: m.role as "user" | "assistant",
          text: m.content,
        }));
        setMessages(loaded);
        nextId.current = loaded.length + 1;
        setUserCount(s.messages.filter((m) => m.role === "user").length);
        setMaxInputs(s.max_user_messages ?? 2);
      })
      .catch(() => {});
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading || limitReached) return;
    setInput("");
    setMessages((m) => [...m, { id: nextId.current++, role: "user", text }]);
    setLoading(true);
    setUserCount((c) => c + 1);
    let reply = "";
    let files: string[] = [];
    setLive({ text: "", tools: [] });
    try {
      await sendChat(text, (ev) => {
        if (ev.type === "text_delta") {
          reply += ev.content;
          setLive((s) => ({ ...s, text: s.text + ev.content }));
        } else if (ev.type === "done") {
          files = ev.files_changed;
          reply = ev.summary || reply;
          setLive((s) => ({ ...s, text: ev.summary || s.text }));
        } else if (
          ev.type === "tool_call" ||
          ev.type === "tool_result" ||
          ev.type === "command_output" ||
          ev.type === "error"
        ) {
          setLive((s) => ({ ...s, tools: [...s.tools, ev] }));
        }
      });
      setMessages((m) => [...m, { id: nextId.current++, role: "assistant", text: reply, files_changed: files }]);
    } catch {
      // 后端 429 或网络错误：避免卡在 loading
    } finally {
      setLive({ text: "", tools: [] });
      setLoading(false);
    }
  }

  return (
    <div className="chat">
      <div className="chat__messages">
        {messages.length === 0 && !live.text && (
          <div className="chat__empty">
            <h3>让 AI 帮你建站</h3>
            <p>描述你想要的站点，我会生成前后端、建表并配好预览。</p>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`message message--${m.role}`}>
            <div className="message__label">{m.role === "user" ? "你" : "AI"}</div>
            <div className="message__bubble">{m.text}</div>
            {m.files_changed && m.files_changed.length > 0 && (
              <div className="message__files">
                <strong>本轮改动</strong>：{m.files_changed.join(", ")}
              </div>
            )}
          </div>
        ))}
        {live.text && (
          <div className="message message--assistant" data-testid="live">
            <div className="message__label">AI</div>
            <div className="message__bubble">{live.text}</div>
          </div>
        )}
        <ToolStatus events={live.tools} />
      </div>
      <div className="chat__composer">
        {limitReached ? (
          <div className="chat__limit" data-testid="chat-limit">
            已达到演示次数上限（{maxInputs} 次）
          </div>
        ) : (
          <form className="chat__form" onSubmit={handleSubmit}>
            <input
              className="chat__input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="描述你想生成的站点"
              aria-label="消息"
              disabled={loading}
            />
            <button className="btn btn--primary" type="submit" disabled={loading}>
              发送
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
