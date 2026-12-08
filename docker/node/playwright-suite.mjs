#!/usr/bin/env node
// Runs a Playwright suite so that a spec file that fails to load costs only its own tests.
//
// Playwright loads every spec file before it runs any, and one file that throws while
// loading (an import of a module that does not exist yet, say) makes it run nothing at all.
// A task's hidden specs often import files the fix creates, so before the fix, and in an
// agent's attempt that never creates them, the whole suite would report no results.
//
// So this lists the tests first, takes out the spec files that failed to load, and runs the
// rest, writing JUnit to /out/junit.xml. Tests in a file that did not load have no result,
// which the harness reads as not passing. The files left out, and why, go to
// /out/unloadable.json.
//
// Usage: playwright-suite <playwright test options> [spec files], such as
// `playwright-suite --project=unit --workers=4`. Spec files, if given, are run instead of the
// whole suite (the test image appends SUITE_ARGS to the command).
import { spawnSync } from 'node:child_process'
import { readdirSync, writeFileSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'

const options = process.argv.slice(2).filter((a) => a.startsWith('-'))
const only = process.argv.slice(2).filter((a) => !a.startsWith('-')).map((f) => resolve(f))
const SPEC = /\.(spec|test)\.[cm]?[jt]sx?$/
const MAX_ROUNDS = 5

// Playwright takes spec files as filters on their path relative to the working directory.
const arg = (path) => relative(process.cwd(), path)

function playwright(args, env = {}) {
  return spawnSync('npx', ['playwright', 'test', ...args], {
    encoding: 'utf8',
    maxBuffer: 1 << 30,
    env: { ...process.env, ...env },
  })
}

// The JSON report follows whatever the config prints to stdout first (a dotenv banner, say).
function report(stdout) {
  const start = stdout.search(/^\{$/m)
  if (start < 0) return null
  try {
    return JSON.parse(stdout.slice(start))
  } catch {
    return null
  }
}

function specFiles(dir) {
  const found = []
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name.startsWith('.')) continue
    const path = join(dir, entry.name)
    if (entry.isDirectory()) found.push(...specFiles(path))
    else if (SPEC.test(entry.name)) found.push(path)
  }
  return found
}

const unloadable = new Map() // file -> message
let files = only.length ? only : null
for (let round = 0; round < MAX_ROUNDS; round++) {
  const listed = report(playwright([...options, '--list', '--reporter=json', ...(files || []).map(arg)]).stdout)
  if (!listed) break // the config itself failed: the run below fails the same way and reports nothing
  const broken = (listed.errors || []).filter((e) => e.location?.file && !unloadable.has(e.location.file))
  if (!broken.length) break
  for (const error of broken) unloadable.set(error.location.file, (error.message || '').split('\n')[0])
  if (!files) {
    const dirs = [...new Set((listed.config?.projects || []).map((p) => p.testDir).filter(Boolean))]
    files = dirs.flatMap(specFiles)
  }
  files = files.filter((f) => !unloadable.has(f))
}

writeFileSync('/out/unloadable.json', JSON.stringify(Object.fromEntries(unloadable), null, 2) + '\n')
if (files && !files.length) {
  // Every file asked for failed to load: there is nothing to run, and no test passed.
  writeFileSync('/out/junit.xml', '<testsuites tests="0"></testsuites>\n')
  process.exit(1)
}
const run = spawnSync('npx', ['playwright', 'test', ...options, '--reporter=junit', ...(files || []).map(arg)], {
  stdio: 'inherit',
  env: { ...process.env, PLAYWRIGHT_JUNIT_OUTPUT_NAME: '/out/junit.xml' },
})
process.exit(run.status ?? 1)
