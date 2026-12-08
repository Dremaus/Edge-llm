import assert from "node:assert/strict";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import test from "node:test";

import {
  VersusAuthError,
  VersusClient,
  VersusDisabled,
  VersusForbidden,
  VersusRateLimited,
  VersusUnavailable,
  maskPii,
} from "./index.js";

type Mode = "ok" | "header_only" | "401" | "403" | "429" | "503" | "stream" | "stream_error";

async function withServer(mode: Mode, fn: (baseUrl: string) => Promise<void>): Promise<void> {
  const server = createServer((request: IncomingMessage, response: ServerResponse) => {
    const chunks: Buffer[] = [];
    request.on("data", (chunk: Buffer) => chunks.push(chunk));
    request.on("end", () => {
      if (request.headers.authorization !== "Bearer vs_test") {
        response.writeHead(401, { "Content-Type": "application/json" });
        response.end(JSON.stringify({ error: "Brak dostępu" }));
        return;
      }
      if (mode === "401" || mode === "403" || mode === "429" || mode === "503") {
        const status = Number(mode);
        response.writeHead(status, { "Content-Type": "application/json" });
        response.end(JSON.stringify({ error: "błąd" }));
        return;
      }
      if (mode === "stream" || mode === "stream_error") {
        response.writeHead(200, { "Content-Type": "text/event-stream" });
        response.write('data: {"choices":[{"delta":{"content":"Cz"}}]}\n\n');
        if (mode === "stream") {
          response.write('data: {"choices":[{"delta":{"content":"esc"}}]}\n\n');
        } else {
          response.write('data: {"error":"Model padł"}\n\n');
        }
        response.end("data: [DONE]\n\n");
        return;
      }
      response.writeHead(200, {
        "Content-Type": "application/json",
        "X-Versus-Notice": "Szkic%20AI%20%E2%80%94%20sprawd%C5%BA",
      });
      response.end(
        JSON.stringify(
          mode === "header_only"
            ? {
                model: "main",
                choices: [{ message: { role: "assistant", content: "OK" } }],
              }
            : {
                model: "main",
                notice: "Szkic AI — sprawdź",
                profile: { key: "signalsend", notice: "Szkic AI — sprawdź" },
                choices: [{ message: { role: "assistant", content: "OK" } }],
              },
        ),
      );
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  const port = typeof address === "object" && address ? address.port : 0;
  try {
    await fn(`http://127.0.0.1:${port}`);
  } finally {
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
}

const client = (baseUrl: string): VersusClient =>
  new VersusClient({ baseUrl, token: "vs_test", app: "signalsend" });

test("chat zwraca tekst", async () => {
  await withServer("ok", async (baseUrl) => {
    const result = await client(baseUrl).chat([{ role: "user", content: "hej" }]);
    assert.equal(result.text, "OK");
  });
});

test("chat zwraca notice z JSON i profilu", async () => {
  await withServer("ok", async (baseUrl) => {
    const result = await client(baseUrl).chat([{ role: "user", content: "hej" }]);
    assert.equal(result.notice, "Szkic AI — sprawdź");
    assert.equal(result.profile?.key, "signalsend");
    assert.equal(result.profile?.notice, "Szkic AI — sprawdź");
  });
});

test("chat czyta notice z nagłówka, gdy JSON go nie ma", async () => {
  await withServer("header_only", async (baseUrl) => {
    const result = await client(baseUrl).chat([{ role: "user", content: "hej" }]);
    assert.equal(result.notice, "Szkic AI — sprawdź");
    assert.equal(result.profile, undefined);
  });
});

for (const [mode, error] of [
  ["401", VersusAuthError],
  ["403", VersusForbidden],
  ["429", VersusRateLimited],
  ["503", VersusUnavailable],
] as const) {
  test(`kod ${mode} mapuje się na ${error.name}`, async () => {
    await withServer(mode, async (baseUrl) => {
      await assert.rejects(
        client(baseUrl).chat([{ role: "user", content: "hej" }]),
        (thrown: unknown) => thrown instanceof error,
      );
    });
  });
}

test("stream składa fragmenty", async () => {
  await withServer("stream", async (baseUrl) => {
    let text = "";
    for await (const chunk of client(baseUrl).stream([{ role: "user", content: "hej" }])) {
      text += chunk;
    }
    assert.equal(text, "Czesc");
  });
});

test("błąd w strumieniu podnosi VersusError", async () => {
  await withServer("stream_error", async (baseUrl) => {
    await assert.rejects(async () => {
      for await (const _ of client(baseUrl).stream([{ role: "user", content: "hej" }])) {
        // konsumujemy strumień
      }
    }, /Model padł/);
  });
});

test("klient disabled nie woła sieci", async () => {
  const disabled = VersusClient.disabled("signalsend");
  assert.equal(disabled.enabled, false);
  await assert.rejects(disabled.chat([{ role: "user", content: "hej" }]), VersusDisabled);
});

test("maskPii maskuje wszystkie wzorce", () => {
  const text =
    "PESEL 44051401359, NIP 5260250995, REGON 123456785, IBAN PL61109010140000071219812874, tel. +48 501 234 567, e-mail a@b.pl";
  const masked = maskPii(text);
  for (const raw of [
    "44051401359",
    "5260250995",
    "123456785",
    "PL61109010140000071219812874",
    "501 234 567",
    "a@b.pl",
  ]) {
    assert.ok(!masked.includes(raw), `Nie zamaskowano: ${raw}`);
  }
  for (const label of ["[PESEL]", "[NIP]", "[REGON]", "[IBAN]", "[TELEFON]", "[E-MAIL]"]) {
    assert.ok(masked.includes(label), `Brak etykiety: ${label}`);
  }
});
