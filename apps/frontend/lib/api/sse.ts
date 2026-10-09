/**
 * sse.ts — incremental parser for a `text/event-stream` body (design.md D1/D9).
 *
 * Fed DECODED text in arbitrary slices (a frame may arrive split across any number
 * of reads); dispatches one message per blank-line-terminated frame. Comment lines
 * (`: ping`, the server heartbeat) are dropped here: they only matter to the idle
 * timer, which the reader resets on every byte before parsing. An unterminated frame
 * stays buffered until its blank line arrives.
 *
 * Pure: no fetch, no timers. Spec: chat-query
 * §el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json
 */

export interface SseMessage {
  event: string;
  data: string;
  id?: string;
}

export interface SseParser {
  push(text: string): void;
}

function parseFrame(block: string): SseMessage | null {
  let event = "message";
  let id: string | undefined;
  const data: string[] = [];
  for (const rawLine of block.split("\n")) {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (line === "" || line.startsWith(":")) continue;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") event = value;
    else if (field === "data") data.push(value);
    else if (field === "id") id = value;
  }
  if (data.length === 0) return null;
  return id === undefined ? { event, data: data.join("\n") } : { event, data: data.join("\n"), id };
}

export function createSseParser(onMessage: (message: SseMessage) => void): SseParser {
  let buffer = "";
  return {
    push(text: string) {
      // Normalized on the WHOLE buffer: a CRLF split across two pushes still folds.
      buffer = (buffer + text).replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const message = parseFrame(block);
        if (message) onMessage(message);
        boundary = buffer.indexOf("\n\n");
      }
    },
  };
}
