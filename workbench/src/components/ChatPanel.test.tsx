import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getSession, sendChat } from "../api";
import type { SseEvent } from "../types";
import { ChatPanel } from "./ChatPanel";
import { ToolStatus } from "./ToolStatus";

vi.mock("../api", () => ({
  sendChat: vi.fn(),
  getSession: vi.fn().mockResolvedValue({ messages: [], assets: [], max_user_messages: 2 }),
}));

const sendChatMock = vi.mocked(sendChat);
const getSessionMock = vi.mocked(getSession);

describe("ChatPanel", () => {
  beforeEach(() => {
    sendChatMock.mockReset();
    getSessionMock.mockResolvedValue({ messages: [], assets: [], max_user_messages: 2 });
  });

  it("appends user input and streamed reply", async () => {
    sendChatMock.mockImplementation(async (_msg, onEvent) => {
      onEvent({ type: "text_delta", turn_id: "t", content: "你好" });
      onEvent({ type: "done", turn_id: "t", files_changed: ["app/frontend/src/App.tsx"], summary: "你好" });
    });

    render(<ChatPanel />);
    fireEvent.change(screen.getByPlaceholderText("描述你想生成的站点"), { target: { value: "make a site" } });
    fireEvent.click(screen.getByRole("button", { name: "发送" }));

    expect(await screen.findByText("make a site")).toBeInTheDocument();
    expect(await screen.findByText("你好")).toBeInTheDocument();
  });

  it("shows limit message when user count reaches max", async () => {
    getSessionMock.mockResolvedValue({
      messages: [
        { role: "user", content: "a" },
        { role: "assistant", content: "b" },
        { role: "user", content: "c" },
        { role: "assistant", content: "d" },
      ],
      assets: [],
      max_user_messages: 2,
    });

    render(<ChatPanel />);
    expect(await screen.findByTestId("chat-limit")).toBeInTheDocument();
    expect(screen.queryByPlaceholderText("描述你想生成的站点")).not.toBeInTheDocument();
  });
});

describe("ToolStatus", () => {
  it("shows running then ok", () => {
    const toolCall: SseEvent = { type: "tool_call", turn_id: "t", tool: "build_frontend", args: {} };
    const { rerender } = render(<ToolStatus events={[toolCall]} />);
    expect(screen.getByText(/执行中/)).toBeInTheDocument();

    rerender(
      <ToolStatus
        events={[
          toolCall,
          { type: "tool_result", turn_id: "t", tool: "build_frontend", ok: true, summary: "built" },
        ]}
      />,
    );
    expect(screen.getByText(/成功/)).toBeInTheDocument();
  });
});
