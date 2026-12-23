export type SseEvent =
  | { type: "text_delta"; turn_id: string; content: string }
  | { type: "tool_call"; tool: string; args: Record<string, unknown> }
  | { type: "tool_result"; tool: string; ok: boolean; summary: string }
  | { type: "file_change"; path: string; status: "created" | "modified" }
  | { type: "command_output"; tool: string; stream: "stdout" | "stderr"; data: string }
  | { type: "status"; stage: "thinking" | "running_tools" | "done" }
  | { type: "error"; message: string; tool?: string }
  | { type: "done"; files_changed: string[]; summary: string };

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
