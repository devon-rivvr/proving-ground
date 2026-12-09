#!/usr/bin/env node
// What a task's hidden specs use from the code under test, and which of it the fix adds or
// changes: the "interface" a task statement can state so that an agent is not left to guess
// file paths, names and signatures (proving_ground.taskpack.interface).
//
// Runs in a node test image with the tree at the merge commit mounted at /repo and the tree
// before the fix (the agent's starting tree) at /before, and the image's dependencies linked
// into /repo as for a test run. TESTS_PREFIX (default tests/) is the tests folder, and
// FIX_FILES (space-separated) the files the fix changes. Arguments: the spec files, relative
// to the repository. Prints JSON to stdout:
//   { "modules": [ { "path", "status": "new" | "existing", "names": [
//       { "name", "kind", "status": "new" | "changed" | "unchanged", "signature",
//         "members": [ { "name", "status", "signature" } ] } ] } ],
//     "types": [ { "path", "name", "status", "declaration" } ],
//     "files": [ { "path", "named_as" } ],
//     "source_text_reads": [ { "spec", "line", "text" } ] }
// "types" are the declarations of the types those signatures name that the fix adds or
// changes, followed up to three levels, so the shape of a new return value is stated too.
// "files" are the files the fix adds that the specs name in a string (a migration a spec reads
// by its file name, say) rather than import: their paths are part of the interface too.
// A name's members are the properties the specs use on it (`service.method(...)`) that the
// repository's own code declares: services in this kind of code are often objects of
// functions, or instances of a class. Members a library type brings (a schema's `parse`)
// are not the fix's interface and are left out. Imports of test files are left out: the
// tests folder is restored when an attempt is graded, so an agent never writes those.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, relative, resolve } from 'node:path'

const require = createRequire('/opt/deps/package.json')
const ts = require('typescript')

const REPO = '/repo'
const BEFORE = '/before'
const TESTS_PREFIX = process.env.TESTS_PREFIX || 'tests/'
const specs = process.argv.slice(2).map((s) => join(REPO, s))
const EXTENSIONS = ['.ts', '.tsx', '.mts', '.js', '.mjs', '.jsx', '/index.ts', '/index.tsx', '/index.js']

function readConfig(root) {
  const path = ts.findConfigFile(root, existsSync, 'tsconfig.json')
  if (!path) return { options: { allowJs: true, jsx: ts.JsxEmit.Preserve }, paths: {} }
  const parsed = ts.parseJsonConfigFileContent(ts.readConfigFile(path, ts.sys.readFile).config, ts.sys, dirname(path))
  return { options: parsed.options, paths: parsed.options.paths || {}, base: parsed.options.baseUrl || dirname(path) }
}

const config = readConfig(REPO)

// Resolve an import to a file in the repository, by the config's path aliases or relatively.
function resolveImport(specifier, fromFile) {
  const candidates = []
  if (specifier.startsWith('.')) candidates.push(resolve(dirname(fromFile), specifier))
  for (const [alias, targets] of Object.entries(config.paths)) {
    const prefix = alias.replace(/\*$/, '')
    if (alias.endsWith('*') ? specifier.startsWith(prefix) : specifier === alias) {
      for (const target of targets) {
        candidates.push(resolve(config.base || REPO, target.replace(/\*$/, '') + specifier.slice(prefix.length)))
      }
    }
  }
  for (const base of candidates) {
    if (existsSync(base) && !base.endsWith('/') && /\.[cm]?[jt]sx?$/.test(base)) return base
    for (const ext of EXTENSIONS) if (existsSync(base + ext)) return base + ext
  }
  return null
}

const program = ts.createProgram(specs, config.options)
const checker = program.getTypeChecker()
const print = (type) => checker.typeToString(type, undefined, ts.TypeFormatFlags.NoTruncation)

// The exported declarations of a file, by name, as text with bodies left out: what changes
// when a signature changes, and not when only an implementation does.
function exportedShapes(path) {
  if (!path || !existsSync(path)) return null
  const source = ts.createSourceFile(path, readFileSync(path, 'utf8'), ts.ScriptTarget.Latest, true)
  const shapes = new Map()
  const classes = new Map() // every class in the file, exported or not: an export may be an instance
  for (const statement of source.statements) {
    if (ts.isClassDeclaration(statement) && statement.name) classes.set(statement.name.text, statement)
  }
  const exported = (node) => (ts.getCombinedModifierFlags(node) & ts.ModifierFlags.Export) !== 0
  const shape = (declaration) => {
    let node = declaration
    const strip = (n) => {
      if (ts.isFunctionLike(n) && n.body) {
        const header = n.getText().slice(0, n.body.getStart() - n.getStart())
        return header.trim()
      }
      return n.getText()
    }
    let init = ts.isVariableDeclaration(node) ? node.initializer : undefined
    while (init && (ts.isAsExpression(init) || ts.isSatisfiesExpression(init) || ts.isParenthesizedExpression(init))) {
      init = init.expression
    }
    if (init && ts.isObjectLiteralExpression(init)) {
      const members = new Map()
      for (const p of init.properties) {
        if (!p.name) continue
        const value = ts.isPropertyAssignment(p) ? p.initializer : p
        members.set(p.name.getText(), strip(value).replace(/\s+/g, ' '))
      }
      return { text: node.type ? node.type.getText() : '', members }
    }
    if (init && ts.isNewExpression(init) && ts.isIdentifier(init.expression) && classes.has(init.expression.text)) {
      node = classes.get(init.expression.text)
    }
    if (ts.isClassDeclaration(node)) {
      const members = new Map()
      for (const m of node.members) if (m.name) members.set(m.name.getText(), strip(m).replace(/\s+/g, ' '))
      const header = node.getText().slice(0, node.members.pos - node.getStart()).replace(/\s+/g, ' ')
      return { text: header, members }
    }
    return { text: strip(node).replace(/\s+/g, ' '), members: new Map() }
  }
  for (const statement of source.statements) {
    if (ts.isVariableStatement(statement) && exported(statement)) {
      for (const d of statement.declarationList.declarations) shapes.set(d.name.getText(), shape(d))
    } else if (
      (ts.isFunctionDeclaration(statement) || ts.isClassDeclaration(statement) || ts.isInterfaceDeclaration(statement) ||
        ts.isTypeAliasDeclaration(statement) || ts.isEnumDeclaration(statement)) &&
      statement.name && exported(statement)
    ) {
      shapes.set(statement.name.getText(), shape(statement))
    } else if (ts.isExportDeclaration(statement) && statement.exportClause && ts.isNamedExports(statement.exportClause)) {
      for (const e of statement.exportClause.elements) shapes.set(e.name.getText(), { text: e.getText(), members: new Map() })
    }
  }
  return shapes
}

const modules = new Map() // repository path -> { path, status, names: Map }
const sourceTextReads = []
const specStrings = new Set() // string literals in the specs, for files they name

for (const specPath of specs) {
  const spec = program.getSourceFile(specPath)
  if (!spec) continue
  const imported = new Map() // local identifier -> { file, name }
  for (const statement of spec.statements) {
    if (!ts.isImportDeclaration(statement) || !statement.importClause) continue
    const file = resolveImport(statement.moduleSpecifier.text, specPath)
    if (!file || !file.startsWith(REPO + '/') || file.includes('/node_modules/')) continue
    const repoPath = relative(REPO, file)
    if (repoPath.startsWith(TESTS_PREFIX)) continue // a test helper: restored at grading, never the agent's to write
    const clause = statement.importClause
    if (clause.name) imported.set(clause.name.text, { file, repoPath, name: 'default', node: clause.name })
    const bindings = clause.namedBindings
    if (bindings && ts.isNamedImports(bindings)) {
      for (const e of bindings.elements) {
        imported.set(e.name.text, { file, repoPath, name: (e.propertyName || e.name).text, node: e.name })
      }
    } else if (bindings && ts.isNamespaceImport(bindings)) {
      imported.set(bindings.name.text, { file, repoPath, name: '*', node: bindings.name })
    }
  }
  const usedMembers = new Map() // local identifier -> Set of property names used
  const visit = (node) => {
    if ((ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) && node.text.length >= 8) {
      specStrings.add(node.text)
    }
    if (ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression) && imported.has(node.expression.text)) {
      const set = usedMembers.get(node.expression.text) || new Set()
      set.add(node.name.text)
      usedMembers.set(node.expression.text, set)
    }
    if (ts.isCallExpression(node) && /readFile(Sync)?$/.test(node.expression.getText())) {
      const args = node.arguments.map((a) => a.getText()).join(', ')
      if (/['"`]src\b|['"`]\.?\/?src\//.test(args)) {
        const { line } = spec.getLineAndCharacterOfPosition(node.getStart())
        sourceTextReads.push({ spec: relative(REPO, specPath), line: line + 1, text: node.getText().slice(0, 200) })
      }
    }
    ts.forEachChild(node, visit)
  }
  visit(spec)

  for (const [local, { file, repoPath, name, node }] of imported) {
    const beforeFile = join(BEFORE, repoPath)
    const after = exportedShapes(file)
    const before = existsSync(beforeFile) ? exportedShapes(beforeFile) : null
    const module = modules.get(repoPath) || { path: repoPath, status: before ? 'existing' : 'new', names: new Map() }
    modules.set(repoPath, module)
    if (name === '*') continue
    const entry = module.names.get(name) || { name, members: new Map() }
    const symbol = checker.getSymbolAtLocation(node)
    const target = symbol && symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol
    const declaration = target?.declarations?.[0]
    entry.kind = declaration ? ts.SyntaxKind[declaration.kind] : 'unknown'
    const afterShape = after?.get(name)
    const beforeShape = before?.get(name)
    entry.status = !beforeShape ? 'new' : beforeShape.text !== afterShape?.text ? 'changed' : 'unchanged'
    if (target && declaration) {
      const isType = ts.isInterfaceDeclaration(declaration) || ts.isTypeAliasDeclaration(declaration) || ts.isEnumDeclaration(declaration)
      entry.signature = isType ? declaration.getText() : print(checker.getTypeOfSymbolAtLocation(target, declaration))
      for (const member of usedMembers.get(local) || []) {
        if (entry.members.has(member)) continue
        const type = checker.getTypeOfSymbolAtLocation(target, declaration)
        const property = type.getProperty(member)
        const declaredIn = property?.declarations?.[0]?.getSourceFile().fileName || ''
        if (!declaredIn.startsWith(REPO + '/') || declaredIn.includes('/node_modules/')) continue // a library type's
        const memberStatus = !beforeShape ? 'new' : !beforeShape.members.has(member) ? 'new'
          : beforeShape.members.get(member) !== afterShape?.members.get(member) ? 'changed' : 'unchanged'
        entry.members.set(member, {
          name: member,
          status: memberStatus,
          signature: property ? print(checker.getTypeOfSymbolAtLocation(property, declaration)) : null,
        })
      }
    }
    module.names.set(name, entry)
  }
}

// The types the stated signatures name, declared in the fix's files, new or changed.
const fixFiles = (process.env.FIX_FILES || '').split(/\s+/).filter(Boolean)
const typeDeclarations = new Map() // name -> { path, name, status, declaration }
for (const path of fixFiles) {
  const after = join(REPO, path)
  if (!/\.[cm]?tsx?$/.test(path) || !existsSync(after)) continue
  const source = ts.createSourceFile(after, readFileSync(after, 'utf8'), ts.ScriptTarget.Latest, true)
  const before = exportedShapes(join(BEFORE, path))
  for (const statement of source.statements) {
    if ((ts.isInterfaceDeclaration(statement) || ts.isTypeAliasDeclaration(statement) || ts.isEnumDeclaration(statement)) && statement.name) {
      const name = statement.name.text
      const text = statement.getText()
      const beforeShape = before?.get(name)
      const status = !beforeShape ? 'new' : beforeShape.text !== text.replace(/\s+/g, ' ') ? 'changed' : 'unchanged'
      if (status !== 'unchanged') typeDeclarations.set(name, { path, name, status, declaration: text })
    }
  }
}
const types = new Map()
const named = (text) => [...(text || '').matchAll(/\b[A-Z][A-Za-z0-9_]*\b/g)].map((m) => m[0])
let frontier = [...modules.values()].flatMap((m) => [...m.names.values()]).flatMap((n) => [
  ...(n.status !== 'unchanged' ? named(n.signature) : []),
  ...[...n.members.values()].filter((m) => m.status !== 'unchanged').flatMap((m) => named(m.signature)),
])
for (let depth = 0; depth < 3 && frontier.length; depth++) {
  const next = []
  for (const name of frontier) {
    const found = typeDeclarations.get(name)
    if (found && !types.has(name)) {
      types.set(name, found)
      next.push(...named(found.declaration))
    }
  }
  frontier = next
}

// Files the fix adds that a spec names in a string: by its path, its name, or a distinctive end.
const files = []
for (const path of fixFiles) {
  if (existsSync(join(BEFORE, path)) || !existsSync(join(REPO, path))) continue
  const name = path.split('/').pop()
  const named = [...specStrings].find((s) => s === path || s === name || (s.length >= 12 && path.endsWith(s)))
  if (named) files.push({ path, named_as: named })
}

const out = {
  modules: [...modules.values()].map((m) => ({
    ...m,
    names: [...m.names.values()].map((n) => ({ ...n, members: [...n.members.values()] })),
  })),
  types: [...types.values()],
  files,
  source_text_reads: sourceTextReads,
}
process.stdout.write(JSON.stringify(out, null, 2) + '\n')
