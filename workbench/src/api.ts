import type { FileEntry, SaveResult, SseEvent } from "./types";

const BASE = import.meta.env.BASE_URL; // "/ztoms/" (set via vite.config base)

export function parseSseLine(line: string): SseEvent | null {
  if (!line.startsWith("data:")) return null;
  const payload = line.slice(5).trim();
  if (!payload) return null;
  try {
    return JSON.parse(payload) as SseEvent;
  } catch {
    return null;
  }
}

export async function sendChat(
  message: string,
  onEvent: (e: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch(`${BASE}api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
    signal,
  });
  if (!resp.ok || !resp.body) throw new Error(`chat failed: ${resp.status}`);

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      for (const line of chunk.split("\n")) {
        const ev = parseSseLine(line);
        if (ev) onEvent(ev);
      }
    }
  }
}

export async function listFiles(path: string): Promise<FileEntry[]> {
  const resp = await fetch(`${BASE}api/files?path=${encodeURIComponent(path)}`);
  if (!resp.ok) throw new Error(`list failed: ${resp.status}`);
  const data = await resp.json();
  return data.entries ?? [];
}

export async function readFile(path: string): Promise<string> {
  const resp = await fetch(`${BASE}api/files?path=${encodeURIComponent(path)}`);
  if (!resp.ok) throw new Error(`read failed: ${resp.status}`);
  const data = await resp.json();
  return data.content;
}

export async function saveFile(path: string, content: string): Promise<SaveResult> {
  const resp = await fetch(`${BASE}api/files`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path, content }),
  });
  return await resp.json();
}

export async function uploadAsset(file: File): Promise<{ path: string }> {
  const form = new FormData();
  form.append("file", file);
  const resp = await fetch(`${BASE}api/assets`, { method: "POST", body: form });
  return await resp.json();
}

export async function getSession(): Promise<{
  messages: { role: string; content: string }[];
  assets: string[];
  max_user_messages: number;
}> {
  const resp = await fetch(`${BASE}api/session`);
  if (!resp.ok) throw new Error(`session failed: ${resp.status}`);
  return await resp.json();
}
