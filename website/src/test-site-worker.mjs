import site from '../worker.js';

// Static responses get _headers; the video handler's generated responses need the test-site tag too.
export default {
  async fetch(request, env) {
    const response = await site.fetch(request, env);
    const headers = new Headers(response.headers);
    headers.set('X-Robots-Tag', 'noindex');
    return new Response(response.body, {status: response.status, statusText: response.statusText, headers});
  }
};
