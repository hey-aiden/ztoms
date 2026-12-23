import type { SseEvent } from "../types";

const LABEL = { running: "执行中", ok: "成功", error: "失败" } as const;

export function ToolStatus({ events }: { events: SseEvent[] }) {
  const status = new Map<string, string>();
  for (const ev of events) {
    if (ev.type === "tool_call") status.set(ev.tool, "running");
    else if (ev.type === "tool_result") status.set(ev.tool, ev.ok ? "ok" : "error");
    else if (ev.type === "error") status.set(ev.tool ?? "turn", "error");
  }
  if (status.size === 0) return null;
  return (
    <div className="tool-status" data-testid="tool-status">
      {[...status.entries()].map(([tool, s]) => (
        <span key={tool} className={`badge badge--${s}`} data-testid={`tool-${tool}`}>
          <span className="badge__dot" />
          {tool}: {LABEL[s as keyof typeof LABEL]}
        </span>
      ))}
    </div>
  );
}
