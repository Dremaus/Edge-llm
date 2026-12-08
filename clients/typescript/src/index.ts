/**
 * Klient Versus dla aplikacji Dremaus (TypeScript, zero zaleĹĽnoĹ›ci runtime).
 *
 * Token Versus zostaje na serwerze aplikacji. Klient domyĹ›lnie jest wyĹ‚Ä…czony:
 * aplikacja tworzy go dopiero po wĹ‚Ä…czeniu funkcji przez uĹĽytkownika i sprawdza
 * `client.enabled` przed pokazaniem UI.
 */

export type Role = "system" | "user" | "assistant";
export interface ChatMessage {
  role: Role;
  content: string;
}

export interface ChatOptions {
  model?: string;
  save?: boolean;
  sources?: Array<{ id: string; text: string; title?: string }>;
  maxTokens?: number;
}

export interface ChatResult {
  text: string;
  model: string;
  notice?: string;
  profile?: { key: string; notice: string };
  structured?: {
    answer: string;
    citations: string[];
    confidence: "low" | "medium" | "high";
    notices: string[];
  };
  raw: unknown;
}

export interface ExtractResult {
  name: string;
  text: string;
  chars: number;
}

export class VersusError extends Error {
  readonly status: number;
  readonly code?: string;
  constructor(message: string, status = 0, code?: string) {
    super(message);
    this.name = "VersusError";
    this.status = status;
    this.code = code;
  }
}

export class VersusDisabled extends VersusError {
  constructor(message = "Funkcja Versus jest wyĹ‚Ä…czona") {
    super(message, 0, "disabled");
    this.name = "VersusDisabled";
  }
}

export class VersusAuthError extends VersusError {
  constructor(message: string) {
    super(message, 401, "auth");
    this.name = "VersusAuthError";
  }
}

export class VersusForbidden extends VersusError {
  constructor(message: string) {
    super(message, 403, "forbidden");
    this.name = "VersusForbidden";
  }
}

export class VersusRateLimited extends VersusError {
  constructor(message: string) {
    super(message, 429, "rate_limited");
    this.name = "VersusRateLimited";
  }
}

export class VersusUnavailable extends VersusError {
  constructor(message: string, status = 0) {
    super(message, status, "unavailable");
    this.name = "VersusUnavailable";
  }
}

// --- maskowanie PII (spĂłjne z app/security/redact.py) ---------------------
const PII = {
  pesel: "[PESEL]",
  nip: "[NIP]",
  regon: "[REGON]",
  iban: "[IBAN]",
  phone: "[TELEFON]",
  email: "[E-MAIL]",
} as const;

const IBAN_RE = /\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}[ ]?[A-Z0-9]{1,4}\b/g;
const PESEL_RE = /(?<!\d)\d{11}(?!\d)/g;
const NIP_RE = /(?<!\d)\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}(?!\d)/g;
const REGON_RE = /(?<!\d)(?:\d{9}|\d{14})(?!\d)/g;
const EMAIL_RE = /(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+/g;
const PHONE_RE =
  /(?<!\d)(?:\+?48[ -]?)?(?:\d{3}[ -]\d{3}[ -]\d{3}|\d{2}[ -]\d{3}[ -]\d{2}[ -]\d{2})(?!\d)|(?<!\d)\+48\d{9}(?!\d)|(?<!\d)0048\d{9}(?!\d)/g;

const digits = (value: string): string => value.replace(/\D/g, "");

export function isValidPesel(value: string): boolean {
  const d = digits(value);
  if (d.length !== 11) return false;
  const weights = [1, 3, 7, 9, 1, 3, 7, 9, 1, 3];
  let total = 0;
  for (let i = 0; i < 10; i += 1) total += Number(d[i]) * weights[i]!;
  const control = (10 - (total % 10)) % 10;
  const month = Number(d.slice(2, 4));
  const day = Number(d.slice(4, 6));
  return control === Number(d[10]) && month % 20 >= 1 && month % 20 <= 12 && day >= 1 && day <= 31;
}

export function isValidNip(value: string): boolean {
  const d = digits(value);
  if (d.length !== 10) return false;
  const weights = [6, 5, 7, 2, 3, 4, 5, 6, 7];
  let total = 0;
  for (let i = 0; i < 9; i += 1) total += Number(d[i]) * weights[i]!;
  return total % 11 !== 10 && total % 11 === Number(d[9]);
}

export function isValidRegon(value: string): boolean {
  const d = digits(value);
  if (d.length === 9) {
    const weights = [8, 9, 2, 3, 4, 5, 6, 7];
    let total = 0;
    for (let i = 0; i < 8; i += 1) total += Number(d[i]) * weights[i]!;
    return total % 11 % 10 === Number(d[8]);
  }
  if (d.length === 14) {
    const w9 = [8, 9, 2, 3, 4, 5, 6, 7];
    let first = 0;
    for (let i = 0; i < 8; i += 1) first += Number(d[i]) * w9[i]!;
    if (first % 11 % 10 !== Number(d[8])) return false;
    const w14 = [2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8];
    let total = 0;
    for (let i = 0; i < 13; i += 1) total += Number(d[i]) * w14[i]!;
    return total % 11 % 10 === Number(d[13]);
  }
  return false;
}

export function isValidIban(value: string): boolean {
  const compact = value.replace(/ /g, "").toUpperCase();
  if (compact.length < 15 || compact.length > 34) return false;
  if (!/^[A-Z]{2}\d{2}/.test(compact)) return false;
  const tail = compact.slice(4) + compact.slice(0, 4);
  let remainder = 0;
  for (const ch of tail) {
    const chunk = /[A-Z]/.test(ch) ? String(ch.charCodeAt(0) - 55) : ch;
    for (const digit of chunk) remainder = (remainder * 10 + Number(digit)) % 97;
  }
  return remainder === 1;
}

export function maskPii(text: string): string {
  if (!text) return text;
  let result = text.replace(IBAN_RE, (match) => (isValidIban(match) ? PII.iban : match));
  result = result.replace(PESEL_RE, (match) => (isValidPesel(match) ? PII.pesel : match));
  result = result.replace(NIP_RE, (match) => (isValidNip(match) ? PII.nip : match));
  result = result.replace(REGON_RE, (match) => (isValidRegon(match) ? PII.regon : match));
  result = result.replace(PHONE_RE, PII.phone);
  return result.replace(EMAIL_RE, PII.email);
}

export interface VersusClientOptions {
  baseUrl: string;
  token?: string;
  enabled?: boolean;
  app?: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export class VersusClient {
  readonly baseUrl: string;
  readonly enabled: boolean;
  readonly app: string;
  private readonly token: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(options: VersusClientOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.token = (options.token ?? "").trim();
    this.app = options.app ?? "app";
    this.enabled = options.enabled !== false && this.token.length > 0;
    this.timeoutMs = options.timeoutMs ?? 30_000;
    this.fetchImpl = options.fetchImpl ?? fetch;
  }

  static disabled(app = "app", baseUrl = ""): VersusClient {
    return new VersusClient({ baseUrl, enabled: false, app });
  }

  private require(): void {
    if (!this.enabled) throw new VersusDisabled();
  }

  private async request(path: string, init: RequestInit): Promise<Response> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      return await this.fetchImpl(`${this.baseUrl}${path}`, {
        ...init,
        signal: controller.signal,
        headers: {
          Authorization: `Bearer ${this.token}`,
          "User-Agent": "versus-ts-client/0.1",
          ...(init.headers ?? {}),
        },
      });
    } catch (error) {
      throw new VersusUnavailable(`Versus niedostÄ™pny: ${(error as Error).message}`);
    } finally {
      clearTimeout(timer);
    }
  }

  private async fail(response: Response): Promise<never> {
    let message = response.statusText;
    let code: string | undefined;
    try {
      const body = (await response.json()) as { error?: string; code?: string };
      message = body.error ?? message;
      code = body.code;
    } catch {
      // odpowiedĹş bez JSON
    }
    if (response.status === 401) throw new VersusAuthError(message);
    if (response.status === 403) throw new VersusForbidden(message);
    if (response.status === 429) throw new VersusRateLimited(message);
    if (response.status === 502 || response.status === 503 || response.status === 504) {
      throw new VersusUnavailable(message, response.status);
    }
    throw new VersusError(message, response.status, code);
  }

  async chat(messages: ChatMessage[], options: ChatOptions = {}): Promise<ChatResult> {
    this.require();
    const payload: Record<string, unknown> = {
      model: options.model ?? "auto",
      save: options.save ?? false,
      stream: false,
      messages,
    };
    if (options.sources) payload.sources = options.sources;
    if (options.maxTokens !== undefined) payload.max_tokens = options.maxTokens;
    const response = await this.request("/v1/chat/completions", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) await this.fail(response);
    const raw = (await response.json()) as {
      model?: string;
      choices?: Array<{ message?: { content?: string } }>;
      structured?: ChatResult["structured"];
      notice?: string;
      profile?: { key?: string; notice?: string };
    };
    const headerNotice = response.headers.get("X-Versus-Notice");
    let notice = raw.notice ?? raw.profile?.notice ?? "";
    if (!notice && headerNotice) {
      try {
        notice = decodeURIComponent(headerNotice);
      } catch {
        notice = headerNotice;
      }
    }
    const profile =
      raw.profile && raw.profile.key
        ? { key: raw.profile.key, notice: raw.profile.notice ?? "" }
        : undefined;
    const text = raw.choices?.[0]?.message?.content ?? "";
    return {
      text,
      model: raw.model ?? options.model ?? "auto",
      ...(notice ? { notice } : {}),
      ...(profile ? { profile } : {}),
      structured: raw.structured,
      raw,
    };
  }

  async *stream(messages: ChatMessage[], options: ChatOptions = {}): AsyncGenerator<string> {
    this.require();
    const payload: Record<string, unknown> = {
      model: options.model ?? "auto",
      save: false,
      stream: true,
      messages,
    };
    if (options.maxTokens !== undefined) payload.max_tokens = options.maxTokens;
    const response = await this.request("/v1/chat/completions", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) await this.fail(response);
    if (!response.body) throw new VersusUnavailable("Brak strumienia w odpowiedzi");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index = buffer.indexOf("\n");
      while (index >= 0) {
        const line = buffer.slice(0, index).trim();
        buffer = buffer.slice(index + 1);
        if (line.startsWith("data:")) {
          const data = line.slice(5).trim();
          if (data === "[DONE]") return;
          try {
            const event = JSON.parse(data) as {
              error?: string;
              choices?: Array<{ delta?: { content?: string } }>;
            };
            if (event.error) throw new VersusError(event.error, 502);
            const delta = event.choices?.[0]?.delta?.content;
            if (typeof delta === "string") yield delta;
          } catch (error) {
            if (error instanceof VersusError) throw error;
          }
        }
        index = buffer.indexOf("\n");
      }
    }
  }

  async extract(name: string, data: Uint8Array): Promise<ExtractResult> {
    this.require();
    const query = new URLSearchParams({ name }).toString();
    const response = await this.request(`/v1/extract?${query}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: data,
    });
    if (!response.ok) await this.fail(response);
    return (await response.json()) as ExtractResult;
  }
}
