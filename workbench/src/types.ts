export type SseEvent =
  | { type: "text_delta"; turn_id: string; content: string }
  | { type: "tool_call"; turn_id: string; tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; turn_id: string; tool: string; ok: boolean; summary: string }
  | { type: "file_change"; turn_id: string; path: string; status: "created" | "modified" }
  | { type: "command_output"; turn_id: string; tool: string; stream: "stdout" | "stderr"; data: string }
  | { type: "status"; turn_id: string; stage: "thinking" | "running_tools" | "done" }
  | { type: "error"; turn_id: string; message: string; tool?: string }
  | { type: "done"; turn_id: string; files_changed: string[]; summary: string };

export interface FileEntry {
  name: string;
  type: "dir" | "file";
  path: string;
}

export interface SaveResult {
  ok: boolean;
  triggered: string | null;
  message: string;
}
