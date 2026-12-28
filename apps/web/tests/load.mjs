// Load the app's pure TypeScript modules in Node tests without a build step: transpile each to a
// data: URL, rewriting relative imports to modules already loaded this way.
import { readFile } from "node:fs/promises";
import ts from "typescript";

const urls = new Map();
const DEPENDENCIES = {
  sagaView: ["scoring"],
  movementDraft: ["deploymentDraft", "terrainDraft"],
  diceDraft: ["movementDraft"],
};

export async function moduleUrl(name) {
  if (urls.has(name)) return urls.get(name);
  let source = await readFile(new URL(`../src/ui/${name}.ts`, import.meta.url), "utf8");
  for (const dependency of DEPENDENCIES[name] ?? []) {
    source = source.replaceAll(`"./${dependency}"`, `"${await moduleUrl(dependency)}"`);
  }
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  });
  const url = `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`;
  urls.set(name, url);
  return url;
}

export async function load(name) {
  return import(await moduleUrl(name));
}
