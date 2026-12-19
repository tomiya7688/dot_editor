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
 *   "責務": "zlib のチェックサム（Adler-32）を求める",
 *   "処理": ["1: 2つの和を法 65521 で更新する"],
 *   "引数": {
 *     "data": "対象のバイト列"
 *   },
 *   "戻り値": "Adler-32 の値",
 *   "エラー": "なし"
 * }
 */
function adler32(data: Uint8Array): number {
  let low = 1;
  let high = 0;
  for (const byte of data) {
    low = (low + byte) % 65521;
    high = (high + low) % 65521;
  }
  return ((high << 16) | low) >>> 0;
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
