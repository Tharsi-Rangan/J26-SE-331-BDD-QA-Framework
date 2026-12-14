import { isAbsolute, resolve } from 'node:path';

export const USAGE = 'Usage: reqloop --run <run folder> | reqloop --demo';

export interface CliArgs {
  runDir?: string;
  demo: boolean;
  help: boolean;
}

export function parseArgs(argv: string[]): CliArgs {
  const args: CliArgs = { demo: false, help: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--demo') args.demo = true;
    else if (a === '--help' || a === '-h') args.help = true;
    else if (a === '--run') {
      const v = argv[++i];
      if (!v || v.startsWith('--')) throw new Error('--run needs a folder');
      args.runDir = v;
    } else if (a !== '--') throw new Error(`unknown option: ${a}`);
  }
  return args;
}

/**
 * A relative --run folder is relative to where the user typed the command. `pnpm tui` runs this app
 * inside packages/tui, so use INIT_CWD (set by pnpm and npm to the user's folder) before process.cwd().
 */
export function resolveRunDir(
  runDir: string,
  env: NodeJS.ProcessEnv = process.env,
  cwd = process.cwd(),
): string {
  return isAbsolute(runDir) ? runDir : resolve(env.INIT_CWD || cwd, runDir);
}
