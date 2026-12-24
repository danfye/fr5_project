// HTTP and WebSocket client of the backend.
// The token comes from location.hash (#token=…), stays in memory, goes out as the
// X-FR5-Token header on every POST and as the first WS message {"type":"auth"}.

const SENT_LIMIT = 50;

function readToken() {
  const hash = (location.hash || "").replace(/^#/, "");
  const params = new URLSearchParams(hash);
  return params.get("token") || "";
}

const token = readToken();

/** The last 50 up-messages (test hook); the auth token itself is never kept here. */
export const sent = [];

export function hasToken() {
  return token.length > 0;
}

export class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

async function parse(response) {
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const reason = body && body.error ? body.error : `请求失败（HTTP ${response.status}）`;
    throw new ApiError(reason, response.status, body);
  }
  return body;
}

export async function get(path) {
  let response;
  try {
    response = await fetch(path, { cache: "no-store" });
  } catch {
    throw new ApiError("软件内部连接失败，请重启软件", 0, null);
  }
  return parse(response);
}

export async function post(path, body = {}) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-FR5-Token": token },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError("软件内部连接失败，请重启软件", 0, null);
  }
  return parse(response);
}

/**
 * Control WebSocket with auth-first and reconnect.
 * handlers: {message(type, payload, raw), open(), close(info), control(bool), rejected(reason)}
 */
export class Link {
  constructor(handlers) {
    this.handlers = handlers;
    this.ws = null;
    this.connected = false;
    this.control = false;
    this.rejected = false;
    this.retry = 0;
    this.timer = null;
    this.stopped = false;
  }

  start() {
    this.stopped = false;
    this.open();
  }

  open() {
    clearTimeout(this.timer);
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    let ws;
    try {
      ws = new WebSocket(`${scheme}://${location.host}/ws`);
    } catch {
      this.schedule();
      return;
    }
    this.ws = ws;
    ws.addEventListener("open", () => {
      this.connected = true;
      this.retry = 0;
      // Beside another window this one only watches: without the token it is a read-only viewer.
      this.raw({ type: "auth", token: this.rejected ? "" : token });
      this.handlers.open?.();
    });
    ws.addEventListener("message", (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      this.dispatch(msg);
    });
    ws.addEventListener("close", (event) => {
      const wasConnected = this.connected;
      this.connected = false;
      this.control = false;
      if (this.ws === ws) this.ws = null;
      this.handlers.close?.({ code: event.code, wasConnected, rejected: this.rejected });
      this.schedule();
    });
    ws.addEventListener("error", () => {
      /* close follows */
    });
  }

  schedule() {
    if (this.stopped) return;
    const delay = Math.min(5000, 400 * 2 ** this.retry);
    this.retry = Math.min(this.retry + 1, 6);
    this.timer = setTimeout(() => this.open(), delay);
  }

  dispatch(msg) {
    const type = msg.type;
    // Accept the flat form {"type", ...fields} and the wrapped form {"type", "data": {...}}.
    let payload = msg.data ?? msg.payload ?? msg.snapshot;
    if (payload === undefined) {
      payload = { ...msg };
      delete payload.type;
    }
    if (type === "hello") {
      this.control = !!payload.control;
      this.handlers.control?.(this.control);
    } else if (type === "rejected") {
      this.rejected = true;
      this.control = false;
      this.handlers.rejected?.(payload.reason || "已有一个控制连接（另一个窗口）");
    }
    this.handlers.message?.(type, payload, msg);
  }

  raw(obj) {
    const record = obj.type === "auth" ? { type: "auth", token: obj.token ? "<redacted>" : "" } : { ...obj };
    sent.push(record);
    if (sent.length > SENT_LIMIT) sent.splice(0, sent.length - SENT_LIMIT);
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(obj));
      return true;
    }
    return false;
  }

  /** Up-messages other than auth (hold, beat). */
  send(obj) {
    return this.raw(obj);
  }
}
