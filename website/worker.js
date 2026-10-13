// Only the site's video files reach this code (see run_worker_first in wrangler.toml); every other path is served
// straight from the static files. Cloudflare's static assets answer a byte-range request with the whole file, and
// iPhone/iPad Safari will not play a video without 206 Partial Content responses, so ranges are answered here.

const VIDEO_HEADERS = {
  "Accept-Ranges": "bytes",
  "Cache-Control": "public, max-age=31536000, immutable",
  "X-Content-Type-Options": "nosniff",
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
};

function withVideoHeaders(response, extra = {}) {
  const headers = new Headers(response.headers);
  for (const [name, value] of Object.entries({ ...VIDEO_HEADERS, ...extra })) headers.set(name, value);
  return headers;
}

export default {
  async fetch(request, env) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    const url = new URL(request.url);
    const asset = await env.ASSETS.fetch(new Request(url, { method: "GET" }));
    if (asset.status !== 200) return asset;
    const range = request.headers.get("Range");
    if (!range) {
      return new Response(request.method === "HEAD" ? null : asset.body, { status: 200, headers: withVideoHeaders(asset) });
    }
    const body = await asset.arrayBuffer();
    const size = body.byteLength;
    const match = /^bytes=(\d*)-(\d*)$/.exec(range.trim());
    let start = -1;
    let end = -1;
    if (match && (match[1] !== "" || match[2] !== "")) {
      if (match[1] === "") {
        start = Math.max(0, size - Number(match[2]));
        end = size - 1;
      } else {
        start = Number(match[1]);
        end = match[2] === "" ? size - 1 : Math.min(Number(match[2]), size - 1);
      }
    }
    if (start < 0 || start >= size || start > end) {
      return new Response(null, { status: 416, headers: withVideoHeaders(asset, { "Content-Range": `bytes */${size}` }) });
    }
    const headers = withVideoHeaders(asset, {
      "Content-Range": `bytes ${start}-${end}/${size}`,
      "Content-Length": String(end - start + 1),
    });
    return new Response(request.method === "HEAD" ? null : body.slice(start, end + 1), { status: 206, headers });
  },
};
