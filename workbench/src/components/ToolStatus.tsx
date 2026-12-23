import type { SseEvent } from "../types";

export function ToolStatus({ events }: { events: SseEvent[] }) {
  const status = new Map<string, string>();
  for (const ev of events) {
    if (ev.type === "tool_call") status.set(ev.tool, "running");
    else if (ev.type === "tool_result") status.set(ev.tool, ev.ok ? "ok" : "error");
    else if (ev.type === "error") status.set(ev.tool ?? "turn", "error");
  }
  if (status.size === 0) return null;
  return (
    <div data-testid="tool-status">
      {[...status.entries()].map(([tool, s]) => (
        <span key={tool} data-testid={`tool-${tool}`}>
          {tool}: {s === "running" ? "执行中" : s === "ok" ? "成功" : "失败"}
        </span>
      ))}
    </div>
  );
}
