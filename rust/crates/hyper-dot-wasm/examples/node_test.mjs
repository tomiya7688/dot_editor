// 最小のNodeテスト。事前に examples/build_node.sh でpkg/を作る。
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { Project } = require("../pkg/hyper_dot_wasm.js");

const p = new Project(4, 3);
assert.equal(p.width(), 4);
assert.equal(p.height(), 3);
assert.equal(p.paint(1, 1, 255, 0, 0, 255), true);
const rgba = p.renderRgba();
assert.equal(rgba.length, 4 * 3 * 4);
const i = (1 * 4 + 1) * 4;
assert.deepEqual([...rgba.slice(i, i + 4)], [255, 0, 0, 255]);
assert.equal(p.undo(), true);
assert.equal(p.redo(), true);

const q = Project.fromJson(p.toJson());
assert.deepEqual([...q.renderRgba()], [...rgba]);
assert.deepEqual([...p.toPng().slice(0, 4)], [0x89, 0x50, 0x4e, 0x47]);
assert.throws(() => new Project(0, 1));
assert.throws(() => Project.fromJson("{"));

// レイヤー・塗りつぶし・解像度変更
const r = new Project(2, 2);
assert.equal(r.layerNames().length, 1);
r.addLayer("top");
r.selectLayer("top");
assert.ok(r.fill(0, 0, 1, 2, 3, 255) > 0);
assert.deepEqual([...r.renderRgba().slice(0, 4)], [1, 2, 3, 255]);
assert.equal(r.setLayerVisible("top", false), true);
assert.deepEqual([...r.renderRgba().slice(0, 4)], [0, 0, 0, 0]);
r.removeLayer("top");
assert.equal(r.layerNames().length, 1);
assert.throws(() => r.selectLayer("none"));
assert.equal(r.setResolution(4, 4), true);
assert.equal(r.width(), 4);
assert.throws(() => r.setResolution(0, 4));

// 型定義(.d.ts)が公開した操作を全て含むこと
import { readFileSync } from "node:fs";
const dts = readFileSync(new URL("../pkg/hyper_dot_wasm.d.ts", import.meta.url), "utf8");
for (const name of ["addLayer", "selectLayer", "removeLayer", "setLayerVisible", "layerNames",
  "fill", "setResolution", "renderRgba", "toPng", "toJson", "fromJson", "undo", "redo"]) {
  assert.ok(dts.includes(name), `d.ts is missing ${name}`);
}
console.log("ok");
