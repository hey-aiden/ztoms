import { afterEach, describe, expect, it, vi } from "vitest";
import { parseSseLine, saveFile, sendChat, uploadAsset } from "./api";

describe("parseSseLine", () => {
  it("parses a data line into an event object", () => {
    const ev = parseSseLine('data: {"type": "text_delta", "turn_id": "t1", "content": "hi"}');
    expect(ev).toEqual({ type: "text_delta", turn_id: "t1", content: "hi" });
  });

  it("returns null for empty or non-data lines", () => {
    expect(parseSseLine("")).toBeNull();
    expect(parseSseLine(": keepalive")).toBeNull();
  });
});

describe("sendChat", () => {
  it("streams SSE events from the response body", async () => {
    const events: unknown[] = [];
    const stream = new ReadableStream({
      start(controller) {
        const enc = new TextEncoder();
        controller.enqueue(enc.encode('data: {"type": "text_delta", "turn_id": "t1", "content": "hi"}\n\n'));
        controller.enqueue(enc.encode('data: {"type": "done", "turn_id": "t1", "files_changed": [], "summary": "hi"}\n\n'));
        controller.close();
      },
    });
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, body: stream });
    vi.stubGlobal("fetch", fetchMock);

    await sendChat("hello", (e) => events.push(e));

    expect(events.map((e) => (e as { type: string }).type)).toEqual(["text_delta", "done"]);
  });
});

describe("saveFile", () => {
  it("PUTs {path, content} to /api/files", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true, triggered: null, message: "ok" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await saveFile("app/frontend/src/App.tsx", "hello");

    expect(fetchMock).toHaveBeenCalledWith("/ztoms/api/files", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: "app/frontend/src/App.tsx", content: "hello" }),
    });
  });
});

describe("uploadAsset", () => {
  it("POSTs FormData to /api/assets", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ path: "/assets/x.png" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const file = new File(["x"], "x.png", { type: "image/png" });
    await uploadAsset(file);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/ztoms/api/assets");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get("file")).toBe(file);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});
