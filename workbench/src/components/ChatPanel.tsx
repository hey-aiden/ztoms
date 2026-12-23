import { useRef, useState, type FormEvent } from "react";
import { sendChat } from "../api";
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
  const nextId = useRef(1);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setMessages((m) => [...m, { id: nextId.current++, role: "user", text }]);
    setLoading(true);
    let reply = "";
    let files: string[] = [];
    setLive({ text: "", tools: [] });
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
    setLive({ text: "", tools: [] });
    setLoading(false);
  }

  return (
    <div>
      <ul>
        {messages.map((m) => (
          <li key={m.id}>
            <strong>{m.role === "user" ? "你" : "AI"}:</strong> {m.text}
            {m.files_changed && m.files_changed.length > 0 && (
              <div>本轮改动: {m.files_changed.join(", ")}</div>
            )}
          </li>
        ))}
      </ul>
      {live.text && (
        <div data-testid="live">
          <strong>AI:</strong> {live.text}
        </div>
      )}
      <ToolStatus events={live.tools} />
      <form onSubmit={handleSubmit}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="描述你想生成的站点"
          aria-label="消息"
        />
        <button type="submit" disabled={loading}>
          发送
        </button>
      </form>
    </div>
  );
}
