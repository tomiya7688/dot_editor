import { adler32, inflateZlib } from "./inflate.js";
import { MAX_DIMENSION, MAX_PIXELS } from "./limits.js";

/** PNG の署名（8バイト） */
const SIGNATURE = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

/** 圧縮なしの deflate ブロックの最大長（Rust の MAX_STORED_BLOCK と同じ 65535） */
const MAX_STORED_BLOCK = 65_535;

/** CRC-32 の表（生成多項式 0xEDB88320） */
const CRC_TABLE: Uint32Array = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  return table;
})();

/**
 * {
 *   "責務": "PNG のチャンクの CRC-32 を、種別とデータの連結について求める",
 *   "処理": ["1: 表から1バイトずつ更新し、最後に反転する"],
 *   "引数": {
 *     "parts": "連結する部分（種別とデータ）"
 *   },
 *   "戻り値": "CRC-32 の値（符号なし32bit）",
 *   "エラー": "なし"
 * }
 */
function crc32(parts: Uint8Array[]): number {
  let crc = 0xffffffff;
  for (const part of parts) {
    for (const byte of part) {
      crc = CRC_TABLE[(crc ^ byte) & 0xff]! ^ (crc >>> 8);
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

/**
 * {
 *   "責務": "圧縮なしの deflate ブロックで zlib ストリームを作る（Rust の stored_zlib と同じ形）",
 *   "処理": [
 *     "1: 先頭に zlib のヘッダー（0x78 0x01）を置く",
 *     "2: 65535バイトずつ、圧縮なしのブロックにする（最後のブロックだけ最終フラグを立てる）",
 *     "3: 末尾に Adler-32 を big endian で付ける"
 *   ],
 *   "引数": {
 *     "data": "圧縮前のバイト列"
 *   },
 *   "戻り値": "zlib のバイト列",
 *   "エラー": "なし"
 * }
 */
function storedZlib(data: Uint8Array): Uint8Array {
  const blocks = Math.max(1, Math.ceil(data.length / MAX_STORED_BLOCK));
  const out = new Uint8Array(2 + data.length + blocks * 5 + 4);
  const view = new DataView(out.buffer);
  out[0] = 0x78;
  out[1] = 0x01;
  let at = 2;
  for (let index = 0; index < blocks; index++) {
    const start = index * MAX_STORED_BLOCK;
    const block = data.subarray(start, Math.min(start + MAX_STORED_BLOCK, data.length));
    const length = block.length;
    out[at] = index + 1 === blocks ? 1 : 0;
    view.setUint16(at + 1, length, true);
    view.setUint16(at + 3, ~length & 0xffff, true);
    out.set(block, at + 5);
    at += 5 + length;
  }
  view.setUint32(at, adler32(data));
  return out;
}

/**
 * {
 *   "責務": "PNG のチャンク（長さ・種別・データ・CRC）を末尾に追加する",
 *   "処理": [
 *     "1: データ長を big endian で書く",
 *     "2: 種別とデータを書き、種別とデータの CRC-32 を書く"
 *   ],
 *   "引数": {
 *     "chunks": "追加先のチャンクの配列", "kind": "種別（4文字のASCII）", "data": "データ"
 *   },
 *   "戻り値": "なし",
 *   "エラー": "なし"
 * }
 */
function pushChunk(chunks: Uint8Array[], kind: string, data: Uint8Array): void {
  const head = new Uint8Array(8);
  const view = new DataView(head.buffer);
  view.setUint32(0, data.length);
  for (let i = 0; i < 4; i++) {
    head[4 + i] = kind.charCodeAt(i);
  }
  const type = head.subarray(4, 8);
  const tail = new Uint8Array(4);
  new DataView(tail.buffer).setUint32(0, crc32([type, data]));
  chunks.push(head, data, tail);
}

/**
 * {
 *   "責務": "RGBA の画素から、8bit RGBA の PNG のバイト列を作る（Rust の encode_png と同じ並び）",
 *   "処理": [
 *     "1: 署名と IHDR（幅・高さ・8bit・RGBA・標準の圧縮とフィルタ・インターレースなし）を書く",
 *     "2: 任意の補助チャンク（あれば）を IHDR の直後に置く",
 *     "3: 走査線（先頭にフィルタ0）を圧縮なしの zlib にして IDAT に書き、IEND で閉じる"
 *   ],
 *   "引数": {
 *     "width": "幅（画素）", "height": "高さ（画素）", "rgba": "幅×高さ×4 バイトの画素列（行優先）",
 *     "extra": "補助チャンク（種別とデータ、省略可）"
 *   },
 *   "戻り値": "PNG のバイト列",
 *   "エラー": "なし"
 * }
 */
export function encodePng(
  width: number,
  height: number,
  rgba: Uint8Array,
  extra?: { kind: string; data: Uint8Array },
): Uint8Array {
  const rowBytes = width * 4;
  const scan = new Uint8Array((rowBytes + 1) * height);
  for (let y = 0; y < height; y++) {
    scan.set(rgba.subarray(y * rowBytes, (y + 1) * rowBytes), y * (rowBytes + 1) + 1);
  }
  const header = new Uint8Array(13);
  const headerView = new DataView(header.buffer);
  headerView.setUint32(0, width);
  headerView.setUint32(4, height);
  header.set([8, 6, 0, 0, 0], 8);
  const chunks: Uint8Array[] = [SIGNATURE];
  pushChunk(chunks, "IHDR", header);
  if (extra) {
    pushChunk(chunks, extra.kind, extra.data);
  }
  pushChunk(chunks, "IDAT", storedZlib(scan));
  pushChunk(chunks, "IEND", new Uint8Array(0));
  const total = chunks.reduce((sum, part) => sum + part.length, 0);
  const out = new Uint8Array(total);
  let at = 0;
  for (const part of chunks) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

/**
 * {
 *   "責務": "8bit の RGB / RGBA の PNG（インターレースなし）を RGBA の画素列に読む",
 *   "処理": [
 *     "1: 署名とチャンクの並び・CRC を検査し、IHDR と IDAT を集める",
 *     "2: IHDR の寸法が辺と総画素数の上限（limits.ts）以内かを確かめ、超えれば画素を確保する前に拒否する",
 *     "3: IDAT を zlib で伸長し、走査線のフィルタ（0〜4）を戻す",
 *     "4: RGB は不透明な RGBA にして返す"
 *   ],
 *   "引数": { "data": "PNG ファイルのバイト列" },
 *   "戻り値": "幅・高さ・RGBA の画素列",
 *   "エラー": "壊れた・未対応・寸法が上限超えの PNG は Error（呼び出し側が usage にする）"
 * }
 */
export function decodePng(data: Uint8Array): { width: number; height: number; rgba: Uint8Array } {
  if (data.length < 8 || SIGNATURE.some((byte, i) => data[i] !== byte)) {
    throw new Error("PNG ではありません");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const idat: Uint8Array[] = [];
  let header: Uint8Array | null = null;
  let ended = false;
  let at = 8;
  while (at < data.length && !ended) {
    if (at + 12 > data.length) {
      throw new Error("PNG が壊れています");
    }
    const length = view.getUint32(at);
    const end = at + 8 + length;
    if (end + 4 > data.length) {
      throw new Error("PNG が壊れています");
    }
    const kind = String.fromCharCode(...data.subarray(at + 4, at + 8));
    const body = data.subarray(at + 8, end);
    if (view.getUint32(end) !== crc32([data.subarray(at + 4, at + 8), body])) {
      throw new Error("PNG の CRC が一致しません");
    }
    if (kind === "IHDR") {
      header = body;
    } else if (kind === "IDAT") {
      idat.push(body);
    } else if (kind === "IEND") {
      ended = true;
    }
    at = end + 4;
  }
  if (!header || header.length !== 13 || !ended || idat.length === 0) {
    throw new Error("PNG が壊れています");
  }
  const width = new DataView(header.buffer, header.byteOffset).getUint32(0);
  const height = new DataView(header.buffer, header.byteOffset).getUint32(4);
  const colorType = header[9]!;
  if (header[8] !== 8 || (colorType !== 6 && colorType !== 2) || header[12] !== 0 || width === 0 || height === 0) {
    throw new Error("未対応の PNG です（8bit の RGB / RGBA・インターレースなしのみ）");
  }
  if (width > MAX_DIMENSION || height > MAX_DIMENSION || width * height > MAX_PIXELS) {
    throw new Error("PNG の寸法が上限を超えています");
  }
  const channels = colorType === 6 ? 4 : 3;
  const rowBytes = width * channels;
  const compressed = new Uint8Array(idat.reduce((sum, part) => sum + part.length, 0));
  let fill = 0;
  for (const part of idat) {
    compressed.set(part, fill);
    fill += part.length;
  }
  const raw = inflateZlib(compressed);
  if (raw.length !== (rowBytes + 1) * height) {
    throw new Error("PNG の画素データの長さが合いません");
  }
  const rows = new Uint8Array(rowBytes * height);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (rowBytes + 1)]!;
    for (let i = 0; i < rowBytes; i++) {
      const value = raw[y * (rowBytes + 1) + 1 + i]!;
      const left = i >= channels ? rows[y * rowBytes + i - channels]! : 0;
      const up = y > 0 ? rows[(y - 1) * rowBytes + i]! : 0;
      const upLeft = y > 0 && i >= channels ? rows[(y - 1) * rowBytes + i - channels]! : 0;
      let predicted: number;
      switch (filter) {
        case 0: predicted = 0; break;
        case 1: predicted = left; break;
        case 2: predicted = up; break;
        case 3: predicted = (left + up) >> 1; break;
        case 4: {
          const p = left + up - upLeft;
          const pa = Math.abs(p - left);
          const pb = Math.abs(p - up);
          const pc = Math.abs(p - upLeft);
          predicted = pa <= pb && pa <= pc ? left : pb <= pc ? up : upLeft;
          break;
        }
        default: throw new Error("PNG のフィルタが不正です");
      }
      rows[y * rowBytes + i] = (value + predicted) & 0xff;
    }
  }
  if (channels === 4) {
    return { width, height, rgba: rows };
  }
  const rgba = new Uint8Array(width * height * 4);
  for (let i = 0; i < width * height; i++) {
    rgba.set(rows.subarray(i * 3, i * 3 + 3), i * 4);
    rgba[i * 4 + 3] = 255;
  }
  return { width, height, rgba };
}
