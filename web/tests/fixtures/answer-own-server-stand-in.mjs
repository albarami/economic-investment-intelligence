import { createServer } from 'node:http';
import { setTimeout as pause } from 'node:timers/promises';

const port = Number(process.env.EII_ANSWER_PORT);
const print = process.env.EII_ANSWER_STAND_IN_PRINT;
// The same rule as the page server: NO_COLOR wins, else FORCE_COLOR colours a pipe.
const coloured = !process.env.NO_COLOR && Boolean(process.env.FORCE_COLOR);
const server = createServer((_request, response) => {
  response.writeHead(200);
  response.end('stand-in');
});

server.listen(port, '127.0.0.1', async () => {
  if (print === '1') {
    console.log(`  Local:   http://127.0.0.1:${port}/`);
  }
  if (print === 'split') {
    const [first, rest] = coloured
      ? ['  \u001B[1mLocal\u001B', '[22m']
      : ['  Loc', 'al'];
    process.stdout.write(first);
    await pause(200);
    process.stdout.write(`${rest}:   http://127.0.0.1:${port}/\n`);
  }
  await pause(2_000);
  server.close(() => {
    console.error('ANSWER_STAND_IN_TIMED_END');
    process.exitCode = 1;
  });
});
