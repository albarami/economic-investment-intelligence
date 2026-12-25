import { createServer } from 'node:http';

const port = Number(process.env.EII_ANSWER_PORT);
const server = createServer((_request, response) => {
  response.writeHead(200);
  response.end('stand-in');
});

server.listen(port, '127.0.0.1', () => {
  if (process.env.EII_ANSWER_STAND_IN_PRINT === '1') {
    console.log(`  Local:   http://127.0.0.1:${port}/`);
  }
  setTimeout(
    () =>
      server.close(() => {
        process.exitCode = 1;
      }),
    2_000,
  );
});
