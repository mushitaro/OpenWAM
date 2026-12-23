/**
 * vanos-sweep-collector — standalone Cloudflare Worker + D1 for Stage-121
 * live-VANOS-sweep datalogs (E46 M3 CSL, MSS54HP '0401').
 *
 * Deliberately SEPARATE from the tuner deployment and its D1 (owner directive):
 * own Worker, own database (`vanos-sweeps`), own UPLOAD_TOKEN.
 *
 * READ-ONLY since 2026-12-18 (operator, Motion design D5). VANOS records now go into TUNER's
 * sessions and travel by TUNER's SYNC, which only the owner can send. This collector keeps what it
 * already holds and takes nothing new: the upload token was baked into a public bundle, so with
 * POST and DELETE open anyone holding that bundle could add records or erase the ones here.
 * POST and DELETE answer 410 and touch nothing. Nothing is deleted.
 *
 * Routes (all Bearer-token gated, fail-closed):
 *   GET    /sweeps            list recordings (newest first, ?limit=N)
 *   GET    /sweeps/:id        one recording; ?format=csv returns the wide CSV
 *                             that CSL_Simulator/backend/scripts/analyze_vanos_sweep.py reads
 *   POST   /sweeps            410 — no new records
 *   DELETE /sweeps/:id        410 — records are kept
 *   OPTIONS *                 CORS preflight
 */
export interface Env {
  DB: D1Database;
  UPLOAD_TOKEN?: string;
}

// ---------------------------------------------------------------------------
// helpers (self-contained port of the tuner's _shared.ts patterns)
// ---------------------------------------------------------------------------

function corsHeaders(): Record<string, string> {
  // Bearer auth (no cookies), so a wildcard origin is safe. Reads only since
  // 2026-12-18: the methods list no longer offers POST or DELETE to a browser.
  return {
    "access-control-allow-origin": "*",
    "access-control-allow-methods": "GET, OPTIONS",
    "access-control-allow-headers": "authorization, content-type",
  };
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", ...corsHeaders() },
  });
}

function bad(message: string, status = 400): Response {
  return json({ ok: false, error: message }, status);
}

function preflight(): Response {
  return new Response(null, { status: 204, headers: corsHeaders() });
}

/** Length-independent constant-time comparison. */
function constantTimeEqual(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const ab = enc.encode(a);
  const bb = enc.encode(b);
  let diff = ab.length ^ bb.length;
  const n = Math.max(ab.length, bb.length);
  for (let i = 0; i < n; i++) {
    diff |= (ab[i % Math.max(ab.length, 1)] ?? 0) ^ (bb[i % Math.max(bb.length, 1)] ?? 0);
  }
  return diff === 0;
}

/** Fails CLOSED: no configured token -> 503, wrong token -> 401, ok -> null. */
function requireToken(request: Request, env: Env): Response | null {
  if (!env.UPLOAD_TOKEN) {
    return bad("This deployment has no UPLOAD_TOKEN configured.", 503);
  }
  const header = request.headers.get("authorization") ?? "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : header;
  if (!token || !constantTimeEqual(token, env.UPLOAD_TOKEN)) {
    return bad("Unauthorized.", 401);
  }
  return null;
}

async function gunzipToText(bytes: Uint8Array): Promise<string> {
  const ds = new DecompressionStream("gzip");
  const stream = new Blob([bytes as unknown as ArrayBufferView]).stream().pipeThrough(ds);
  return await new Response(stream).text();
}

/** D1 returns BLOBs as ArrayBuffer or number[] depending on path; normalize. */
function blobToBytes(v: unknown): Uint8Array {
  if (v instanceof ArrayBuffer) return new Uint8Array(v);
  if (Array.isArray(v)) return new Uint8Array(v as number[]);
  if (v instanceof Uint8Array) return v;
  return new Uint8Array(0);
}

// ---------------------------------------------------------------------------
// CSV export — the wide format analyze_vanos_sweep.py reads (aliases included)
// ---------------------------------------------------------------------------
const CSV_COLUMNS = [
  "t_ms", "rpm",
  "evan1_ist", "evan1_soll", "avan1_ist", "avan1_soll",
  "la_f_regler1", "la_f_regler2",
  "ml", "rf", "psau_local",
  "tz1", "tz2", "tz3", "tz4", "tz5", "tz6",
  "tabg", "pedal", "wdk1",
  "cmd_intake", "cmd_exhaust",
] as const;

/** Per-column accepted aliases in the uploaded sample objects. */
const SAMPLE_ALIASES: Record<string, string[]> = {
  // NOTE: no bare "t" here. A LiveSample's `t` is SECONDS, and accepting it as
  // milliseconds silently divided every timestamp by 1000 — which made the
  // visit gap and the settle window meaningless without anything looking wrong.
  // Clients convert explicitly (frontend lib/sweep/collector.ts toWireSamples).
  t_ms: ["t_ms", "time_ms", "elapsedMilliseconds"],
  rpm: ["rpm", "n"],
  evan1_ist: ["evan1_ist", "evanIst"],
  evan1_soll: ["evan1_soll", "evanSoll"],
  avan1_ist: ["avan1_ist", "avanIst"],
  avan1_soll: ["avan1_soll", "avanSoll"],
  la_f_regler1: ["la_f_regler1", "stft1", "la1"],
  la_f_regler2: ["la_f_regler2", "stft2", "la2"],
  ml: ["ml"],
  rf: ["rf"],
  psau_local: ["psau_local", "map", "psauLocal"],
  tz1: ["tz1"], tz2: ["tz2"], tz3: ["tz3"], tz4: ["tz4"], tz5: ["tz5"], tz6: ["tz6"],
  tabg: ["tabg", "exhaustTemp"],
  pedal: ["pedal", "pwg", "pwg1"],
  wdk1: ["wdk1", "throttle", "wdk"],
  cmd_intake: ["cmd_intake", "cmdIntake"],
  cmd_exhaust: ["cmd_exhaust", "cmdExhaust"],
};

function sampleValue(sample: Record<string, unknown>, canon: string): unknown {
  for (const k of SAMPLE_ALIASES[canon] ?? [canon]) {
    if (k in sample && sample[k] !== null && sample[k] !== undefined) return sample[k];
  }
  return "";
}

function csvCell(v: unknown): string {
  if (v === null || v === undefined) return "";
  const s = String(v);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

function samplesToCsv(samples: Array<Record<string, unknown>>): string {
  const lines = [CSV_COLUMNS.join(",")];
  for (const s of samples) {
    lines.push(CSV_COLUMNS.map((c) => csvCell(sampleValue(s, c))).join(","));
  }
  return lines.join("\n") + "\n";
}

// ---------------------------------------------------------------------------
// list / fetch
// ---------------------------------------------------------------------------
const LIST_COLS =
  "id, created_at, synced_at, client_time, label, vin, decoder_version, " +
  "achieved_hz, sigma_pct, n_samples, n_settings, rpm_min, rpm_max, app_build";
// The list must never inflate a blob to report its size: length() is computed
// by SQLite over the stored bytes.
const LIST_COLS_SIZED = LIST_COLS + ", length(samples_json_gz) AS samples_bytes";

async function handleList(url: URL, env: Env): Promise<Response> {
  const limit = Math.min(200, Math.max(1, Number(url.searchParams.get("limit") ?? 50) || 50));
  const { results } = await env.DB.prepare(
    `SELECT ${LIST_COLS_SIZED} FROM vanos_sweeps ORDER BY created_at DESC LIMIT ?1`
  ).bind(limit).all();
  return json({ ok: true, sweeps: results });
}

async function handleGet(id: string, url: URL, env: Env): Promise<Response> {
  const row = await env.DB.prepare(
    `SELECT ${LIST_COLS}, meta_json_gz, samples_json_gz FROM vanos_sweeps WHERE id = ?1`
  ).bind(id).first<Record<string, unknown>>();
  if (!row) return bad("Not found.", 404);

  const format = (url.searchParams.get("format") ?? "json").toLowerCase();
  const samplesGz = blobToBytes(row["samples_json_gz"]);

  if (format === "csv") {
    let samples: Array<Record<string, unknown>>;
    try {
      samples = JSON.parse(await gunzipToText(samplesGz));
    } catch {
      return bad("Stored samples blob is corrupt.", 500);
    }
    const csv = samplesToCsv(samples);
    const name = `sweep_${String(row["id"]).replace(/[^A-Za-z0-9_-]/g, "_")}.csv`;
    return new Response(csv, {
      headers: {
        "content-type": "text/csv; charset=utf-8",
        "content-disposition": `attachment; filename="${name}"`,
        ...corsHeaders(),
      },
    });
  }

  // JSON: metadata + samples inline (decoded), meta decoded too
  let samples: unknown = null;
  try {
    samples = JSON.parse(await gunzipToText(samplesGz));
  } catch {
    samples = null;
  }
  let meta: unknown = null;
  const metaGz = blobToBytes(row["meta_json_gz"]);
  if (metaGz.length) {
    try {
      meta = JSON.parse(await gunzipToText(metaGz));
    } catch {
      meta = null;
    }
  }
  const { meta_json_gz: _m, samples_json_gz: _s, ...summary } = row;
  return json({ ok: true, sweep: { ...summary, meta, samples } });
}

// ---------------------------------------------------------------------------
// router
// ---------------------------------------------------------------------------
export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return preflight();

    const denied = requireToken(request, env);
    if (denied) return denied;

    const m = url.pathname.match(/^\/sweeps(?:\/([^/]+))?\/?$/);
    if (!m) return bad("Not found.", 404);
    const id = m[1] ? decodeURIComponent(m[1]) : null;

    // Answered before any database call, so neither can change what is stored.
    if (request.method === "POST" || request.method === "PUT" || request.method === "PATCH") {
      return bad("This collector no longer takes new records (2026-12-18). VANOS records go to TUNER's SYNC.", 410);
    }
    if (request.method === "DELETE") {
      return bad("Records here are kept; this collector deletes nothing (2026-12-18).", 410);
    }

    try {
      if (!id) {
        if (request.method === "GET") return await handleList(url, env);
        return bad("Method not allowed.", 405);
      }
      if (request.method === "GET") return await handleGet(id, url, env);
      return bad("Method not allowed.", 405);
    } catch (err) {
      return bad(`Internal error: ${err instanceof Error ? err.message : String(err)}`, 500);
    }
  },
} satisfies ExportedHandler<Env>;
