import http from 'node:http';
import https from 'node:https';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(fileURLToPath(new URL('./', import.meta.url)));
const port = Number(process.env.PORT || 5173);
const backendBase = process.env.BACKEND_URL ? new URL(process.env.BACKEND_URL) : null;
const types = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.json': 'application/json; charset=utf-8'
};

function proxyToBackend(req, res, incomingUrl) {
  const target = new URL(incomingUrl.pathname + incomingUrl.search, backendBase);
  const transport = target.protocol === 'https:' ? https : http;
  const proxy = transport.request(target, {
    method: req.method,
    headers: { ...req.headers, host: target.host }
  }, (upstream) => {
    res.writeHead(upstream.statusCode || 502, upstream.headers);
    upstream.pipe(res);
  });
  proxy.on('error', () => {
    if (!res.headersSent) res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ error: { code: 'BACKEND_UNAVAILABLE', message: 'Backend недоступен.' } }));
  });
  req.pipe(proxy);
}

const server = http.createServer(async (req, res) => {
  try {
    const incoming = new URL(req.url, 'http://localhost');
    if (incoming.pathname.startsWith('/api/') && backendBase) {
      proxyToBackend(req, res, incoming);
      return;
    }

    const pathname = decodeURIComponent(incoming.pathname);
    const file = path.resolve(root, `.${pathname === '/' ? '/index.html' : pathname}`);
    if (!file.startsWith(`${root}${path.sep}`) && file !== root) {
      res.writeHead(403);
      res.end();
      return;
    }
    const data = await readFile(file);
    res.writeHead(200, {
      'Content-Type': types[path.extname(file)] || 'application/octet-stream',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'strict-origin-when-cross-origin'
    });
    res.end(data);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Страница не найдена');
  }
});

server.listen(port, '127.0.0.1', () => {
  console.log(`Frontend: http://localhost:${port}`);
  if (backendBase) console.log(`API proxy: ${backendBase.origin}`);
});
