import cp from 'node:child_process';
import { syncBuiltinESMExports } from 'node:module';

cp.spawnSync = (_cmd, args, options) => {
  console.log('launch', JSON.stringify([args.slice(1), options.timeout]));
  return { error: { code: 'ETIMEDOUT' }, stdout: '', stderr: '' };
};
syncBuiltinESMExports();
