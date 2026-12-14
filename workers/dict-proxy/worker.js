/*
 * dict-proxy - optional caching proxy for the Free Dictionary API.
 *
 * The app's built-in library answers every bank word offline; this proxy only
 * ever serves the words the library does not know. It exists to fix three
 * things the browser cannot fix by itself: the API's unstable CORS from some
 * networks, repeated lookups of the same word, and upstream rate limiting.
 *
 * Design rules (see workers/README.md):
 * - read-heavy, write-light: KV is written only on a cache miss, never per
 *   request - the free tier allows 1,000 KV writes per day.
 * - a known miss (upstream 404) is cached too, so an unknown word costs one
 *   upstream request ever, not one per learner.
 * - a rate-limited answer (429) is NOT cached, so the word can be retried.
 * - a failed upstream call is not cached and returns 502; the frontend treats
 *   every failure as "no entry" and stays silent.
 *
 * The frontend needs one change to use it: point DEF_API in index.html at
 * this worker's URL. Nothing else in the app may depend on it.
 */

const UPSTREAM = "https://api.dictionaryapi.dev/api/v2/entries/en/";
/* 7 days. Definitions are reference data; stale entries self-heal after a week. */
const TTL_SECONDS = 7 * 24 * 60 * 60;
/* definitionWord() in the app allows a-z, apostrophe and hyphen; mirror it. */
const WORD_RE = /^[a-z'-]{1,40}$/;

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET",
  "Access-Control-Max-Age": "86400"
};

function jsonResponse(body, status) {
  const headers = Object.assign({ "Content-Type": "application/json" }, CORS_HEADERS);
  return new Response(body === null ? "null" : JSON.stringify(body), { status: status, headers: headers });
}

const TTS_CANDIDATES = [
  {
    url: (word) => `https://translate.google.com/translate_tts?ie=UTF-8&q=${encodeURIComponent(word)}&tl=en&client=tw-ob`,
    contentType: (response) => response.headers.get("content-type") || ""
  },
  {
    url: (word) => `https://dict.youdao.com/dictvoice?audio=${encodeURIComponent(word)}&type=2`,
    contentType: (response) => response.headers.get("content-type") || ""
  }
];

async function ttsResponse(word) {
  for (const candidate of TTS_CANDIDATES) {
    try {
      const response = await fetch(candidate.url(word), {
        signal: AbortSignal.timeout(8000),
        headers: { "User-Agent": "Mozilla/5.0 EnglishLifeSimulator/1.0" }
      });
      if (!response.ok) { continue; }
      const contentType = candidate.contentType(response);
      if (!/audio|mpeg|mp3|octet-stream/i.test(contentType)) { continue; }
      const body = await response.arrayBuffer();
      if (body.byteLength < 1000) { continue; }
      return new Response(body, {
        status: 200,
        headers: Object.assign({
          "Content-Type": contentType.split(";")[0] || "audio/mpeg",
          "Cache-Control": "public, max-age=604800"
        }, CORS_HEADERS)
      });
    } catch (error) {
      /* Try the next upstream; a TTS failure is never fatal to the page. */
    }
  }
  return jsonResponse({ error: "tts unavailable" }, 502);
}

function cacheKey(word) {
  return "w:" + word;
}

async function lookup(word, env) {
  /* 1. KV first - a stored miss counts as an answer, not as an absence. */
  if (env.DEFINITIONS) {
    let cached = null;
    try {
      cached = await env.DEFINITIONS.get(cacheKey(word), "json");
    } catch (error) {
      /* A broken cache read must never fail the request; fall through. */
    }
    if (cached && typeof cached === "object" && typeof cached.status === "number") {
      return jsonResponse(cached.body, cached.status);
    }
  }

  /* 2. Upstream. */
  let response;
  try {
    response = await fetch(UPSTREAM + encodeURIComponent(word));
  } catch (error) {
    return jsonResponse({ error: "upstream unreachable" }, 502);
  }

  if (response.status === 429) {
    /* Rate limited: pass it through untouched so the frontend keeps retrying. */
    return jsonResponse({ error: "rate limited" }, 429);
  }

  let body = null;
  try {
    body = await response.text();
  } catch (error) {
    return jsonResponse({ error: "upstream unreadable" }, 502);
  }

  const status = response.status;
  const parsed = status === 200 ? JSON.parse(body) : null;

  /* 3. Cache only settled answers: 200 with data, or a 404 miss. */
  if (env.DEFINITIONS && (status === 200 || status === 404)) {
    try {
      await env.DEFINITIONS.put(cacheKey(word), JSON.stringify({ status: status, body: parsed }), {
        expirationTtl: TTL_SECONDS
      });
    } catch (error) {
      /* Losing a cache write is fine; the next learner pays for it instead. */
    }
  }

  return jsonResponse(parsed, status);
}

export default {
  fetch: function (request, env) {
    if (request.method !== "GET") {
      return jsonResponse({ error: "GET only" }, 405);
    }
    const url = new URL(request.url);
    if (url.pathname.startsWith("/tts/")) {
      let text = "";
      try {
        text = decodeURIComponent(url.pathname.slice("/tts/".length)).trim().toLowerCase();
      } catch (error) {
        return jsonResponse({ error: "bad url" }, 400);
      }
      if (!/^[a-z][a-z' -]{0,119}$/.test(text) || text.includes("  ")) {
        return jsonResponse({ error: "bad text" }, 400);
      }
      return ttsResponse(text);
    }

    let word = "";
    try {
      word = decodeURIComponent(url.pathname.replace(/^\/+|\/+$/g, "")).toLowerCase();
    } catch (error) {
      return jsonResponse({ error: "bad url" }, 400);
    }
    if (!WORD_RE.test(word)) {
      return jsonResponse({ error: "bad word" }, 400);
    }
    return lookup(word, env);
  }
};
