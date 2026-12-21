import { deflateSync, constants } from "node:zlib";
import { describe, expect, it } from "vitest";
import { inflateZlib } from "../src/inflate.js";

describe("zlib 伸長（環境の API に依存しない）", () => {
  it("node:zlib の圧縮結果を、同じ bytes に戻す", () => {
    const input = new Uint8Array(70_000);
    for (let i = 0; i < input.length; i++) {
      input[i] = i % 7 === 0 ? (i * 31) & 0xff : 65 + (i % 5);
    }
    const options = [{}, { level: 0 }, { strategy: constants.Z_FIXED }, { strategy: constants.Z_HUFFMAN_ONLY }];
    for (const option of options) {
      const compressed = new Uint8Array(deflateSync(input, option));
      expect([...inflateZlib(compressed)]).toEqual([...input]);
    }
  });

  it("壊れた入力は Error にする", () => {
    expect(() => inflateZlib(new Uint8Array([1, 2, 3]))).toThrow(Error);
    const compressed = new Uint8Array(deflateSync(new Uint8Array([1, 2, 3, 4])));
    compressed[compressed.length - 1]! ^= 0xff;
    expect(() => inflateZlib(compressed)).toThrow(Error);
  });
});
