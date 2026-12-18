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
console.log("ok");
