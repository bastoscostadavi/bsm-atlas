import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

export const completionFixture=JSON.parse(execFileSync(process.env.PYTHON||'python3',
 ['-B',fileURLToPath(new URL('completion_fixture.py',import.meta.url))],
 {cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8',maxBuffer:4*1024**2}));
