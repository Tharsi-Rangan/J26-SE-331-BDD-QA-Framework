#!/usr/bin/env node
// reqloop TUI entry point.
//   reqloop --run <run folder>   show a run folder (live: reloads every second)
//   reqloop --demo               play a pretend run of the golden example
import React from 'react';
import { render } from 'ink';
import { existsSync, statSync } from 'node:fs';
import { App } from './app.js';
import { createDemoRun } from './demo.js';
import { USAGE, parseArgs, resolveRunDir, type CliArgs } from './args.js';

async function main(): Promise<number> {
  let args: CliArgs;
  try {
    args = parseArgs(process.argv.slice(2));
  } catch (err) {
    console.error(`reqloop: ${(err as Error).message}\n${USAGE}`);
    return 2;
  }
  if (args.help || (!args.demo && !args.runDir)) {
    console.log(USAGE);
    return args.help ? 0 : 2;
  }
  let runDir: string;
  let stop = () => {};
  if (args.demo) {
    const demo = createDemoRun();
    runDir = demo.runDir;
    stop = demo.start();
  } else {
    runDir = resolveRunDir(args.runDir!);
    if (!existsSync(runDir) || !statSync(runDir).isDirectory()) {
      console.error(`reqloop: run folder not found: ${runDir}`);
      return 2;
    }
  }
  // Full-screen mode (like htop or vim): the app draws on its own screen, so old frames never pile
  // up in the scrollback, and the normal terminal comes back unchanged when it quits.
  const fullScreen = process.stdout.isTTY === true;
  const leaveFullScreen = () => {
    if (fullScreen) process.stdout.write('\x1b[?1049l');
  };
  if (fullScreen) process.stdout.write('\x1b[?1049h\x1b[H');
  process.on('exit', leaveFullScreen);
  try {
    const app = render(<App runDir={runDir} />);
    await app.waitUntilExit();
  } finally {
    stop();
    leaveFullScreen();
    process.off('exit', leaveFullScreen);
  }
  if (args.demo) console.log(`Demo run folder: ${runDir}`);
  return 0;
}

main().then(
  (code) => process.exit(code),
  (err) => {
    console.error(err);
    process.exit(1);
  },
);
