import http from 'node:http';
import { waitForResponse } from './response-deadline.mjs';

function ask(origin, input) {
  return waitForResponse((resolve, reject) => {
    const url = new URL(input.path, origin);
    const payload =
      input.body === undefined ? null : Buffer.from(input.body, 'utf8');
    const headers = { host: url.host };
    if (input.originHeader !== null)
      headers.origin = input.originHeader ?? origin;
    if (payload) {
      headers['content-type'] = 'application/json';
      headers['content-length'] = String(payload.length);
    }
    const request = http.request(
      {
        hostname: '127.0.0.1',
        port: url.port,
        path: `${url.pathname}${url.search}`,
        method: input.method,
        headers,
      },
      (response) => {
        const chunks = [];
        response.on('data', (chunk) => chunks.push(chunk));
        response.on('end', () => {
          resolve({
            status: response.statusCode,
            body: Buffer.concat(chunks).toString('utf8'),
          });
        });
      },
    );
    request.on('error', reject);
    if (payload) request.write(payload);
    request.end();
    return () => request.destroy();
  });
}

export { ask };
