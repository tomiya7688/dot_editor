/** 長さ符号（257〜285）の基底値（RFC 1951 3.2.5） */
const LENGTH_BASE = [
  3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258,
];

/** 長さ符号の追加ビット数 */
const LENGTH_EXTRA = [
  0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];

/** 距離符号（0〜29）の基底値 */
const DIST_BASE = [
  1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
  8193, 12289, 16385, 24577,
];

/** 距離符号の追加ビット数 */
const DIST_EXTRA = [
  0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13,
];

/** 動的ハフマンの符号長表を読む順（RFC 1951 3.2.7） */
const CODE_LENGTH_ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

/** 正規ハフマン符号の復号表（符号長ごとの個数と、符号順の記号） */
interface Huffman {
  counts: Uint16Array;
  symbols: Uint16Array;
}

/**
 * {
 *   "責務": "符号長の並びから、正規ハフマン符号の復号表を作る（RFC 1951 の並び方）",
 *   "処理": [
 *     "1: 符号長ごとの個数を数え、0長は除く",
 *     "2: 符号が溢れていないかを確かめる（溢れたら不正）",
 *     "3: 符号長の短い順・同じ長さなら記号の小さい順に並べる"
 *   ],
 *   "引数": {
 *     "lengths": "記号ごとの符号長（0は使わない記号）"
 *   },
 *   "戻り値": "復号表",
 *   "エラー": "符号が溢れている場合は Error"
 * }
 */
function buildHuffman(lengths: Uint8Array): Huffman {
  const counts = new Uint16Array(16);
  for (const length of lengths) {
    counts[length] = counts[length]! + 1;
  }
  counts[0] = 0;
  let left = 1;
  for (let length = 1; length < 16; length++) {
    left = (left << 1) - counts[length]!;
    if (left < 0) {
      throw new Error("PNG の圧縮データが不正です（ハフマン符号が溢れています）");
    }
  }
  const offsets = new Uint16Array(16);
  for (let length = 1; length < 15; length++) {
    offsets[length + 1] = offsets[length]! + counts[length]!;
  }
  const symbols = new Uint16Array(lengths.length);
  for (let symbol = 0; symbol < lengths.length; symbol++) {
    const length = lengths[symbol]!;
    if (length !== 0) {
      symbols[offsets[length]!] = symbol;
      offsets[length] = offsets[length]! + 1;
    }
  }
  return { counts, symbols };
}

/** 固定ハフマン符号の表（RFC 1951 3.2.6）。作成は一度だけ行う */
const FIXED_TABLES: { lit: Huffman; dist: Huffman } = (() => {
  const litLengths = new Uint8Array(288);
  litLengths.fill(8, 0, 144);
  litLengths.fill(9, 144, 256);
  litLengths.fill(7, 256, 280);
  litLengths.fill(8, 280, 288);
  return {
    lit: buildHuffman(litLengths),
    dist: buildHuffman(new Uint8Array(30).fill(5)),
  };
})();

/**
 * {
 *   "責務": "Adler-32（zlib のチェックサム）を求める",
 *   "処理": ["1: 2つの和を法 65521 で更新する"],
 *   "引数": {
 *     "data": "対象のバイト列"
 *   },
 *   "戻り値": "Adler-32 の値（符号なし32bit）",
 *   "エラー": "なし"
 * }
 */
export function adler32(data: Uint8Array): number {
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
 *   "責務": "deflate の入力を、ビット単位で LSB から読む",
 *   "処理": [
 *     "1: 必要なビット数だけバイトを足して読む",
 *     "2: 位置を次のバイト境界へ進める（圧縮なしブロック用）",
 *     "3: ハフマン符号を1ビットずつ復号する"
 *   ],
 *   "引数": {
 *     "data": "入力のバイト列", "start": "読み始めるバイト位置"
 *   },
 *   "戻り値": "なし（読み出しメソッドが値を返す）",
 *   "エラー": "入力の終わりを超えて読むと Error"
 * }
 */
class BitReader {
  /** 次に読むバイトの位置 */
  private at: number;
  /** 読み残しのビット（下位から使う） */
  private buf = 0;
  /** buf にある読み残しのビット数（読み終えた後は 0〜7） */
  private cnt = 0;
  private readonly data: Uint8Array;

  constructor(data: Uint8Array, start: number) {
    this.data = data;
    this.at = start;
  }

  /**
   * {
   *   "責務": "指定したビット数を、下位から順に整数として読む",
   *   "処理": ["1: 足りなければ1バイトずつ足す", "2: 下位 need ビットを取り出して進める"],
   *   "引数": { "need": "読むビット数（0〜16）" },
   *   "戻り値": "読んだ値",
   *   "エラー": "入力の終わりを超えると Error"
   * }
   */
  bits(need: number): number {
    while (this.cnt < need) {
      this.buf |= this.readByte() << this.cnt;
      this.cnt += 8;
    }
    const value = this.buf & ((1 << need) - 1);
    this.buf >>>= need;
    this.cnt -= need;
    return value;
  }

  /**
   * {
   *   "責務": "読み残しのビットを捨て、次のバイト境界へ進める",
   *   "処理": ["1: 読み残しのビットを空にする（バイトの途中で読み終えていた分）"],
   *   "引数": {},
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  alignToByte(): void {
    this.buf = 0;
    this.cnt = 0;
  }

  /**
   * {
   *   "責務": "次のバイトを1つ読む（圧縮なしブロックの本体用）",
   *   "処理": ["1: 入力の終わりなら Error", "2: 位置を1つ進めて値を返す"],
   *   "引数": {},
   *   "戻り値": "読んだ1バイト",
   *   "エラー": "入力の終わりを超えると Error（打ち切られた圧縮データ）"
   * }
   */
  readByte(): number {
    if (this.at >= this.data.length) {
      throw new Error("PNG の圧縮データが途中で終わっています");
    }
    return this.data[this.at++]!;
  }

  /**
   * {
   *   "責務": "読み取り位置（バイト単位）を返す",
   *   "処理": ["1: 次に読むバイトの位置を返す"],
   *   "引数": {},
   *   "戻り値": "次に読むバイトの位置",
   *   "エラー": "なし"
   * }
   */
  position(): number {
    return this.at;
  }

  /**
   * {
   *   "責務": "ハフマン符号を1つ復号して記号を得る（RFC 1951 の正規符号の読み方）",
   *   "処理": [
   *     "1: 1ビットずつ符号を伸ばし、符号長ごとの範囲に入ったら記号を返す",
   *     "2: 15ビットまで見つからなければ不正とする"
   *   ],
   *   "引数": {
   *     "table": "復号表"
   *   },
   *   "戻り値": "記号",
   *   "エラー": "該当する符号がない場合は Error"
   * }
   */
  decode(table: Huffman): number {
    let code = 0;
    let first = 0;
    let index = 0;
    for (let length = 1; length < 16; length++) {
      code |= this.bits(1);
      const count = table.counts[length]!;
      if (code - count < first) {
        return table.symbols[index + (code - first)]!;
      }
      index += count;
      first = (first + count) << 1;
      code <<= 1;
    }
    throw new Error("PNG の圧縮データが不正です（未知のハフマン符号）");
  }
}

/**
 * {
 *   "責務": "伸長結果を、必要に応じて広げながら溜める",
 *   "処理": [
 *     "1: 1バイトずつ末尾に足し、容量が足りなければ2倍にする",
 *     "2: 既に出した部分から距離を遡ってコピーする（LZ77 の一致）"
 *   ],
 *   "引数": {},
 *   "戻り値": "なし（bytes() が結果を返す）",
 *   "エラー": "距離が出力の先頭より前を指す場合は Error"
 * }
 */
class Output {
  private buf = new Uint8Array(1 << 16);
  private len = 0;

  /**
   * {
   *   "責務": "1バイトを末尾に足す",
   *   "処理": ["1: 容量が足りなければ広げる", "2: 末尾に書いて長さを進める"],
   *   "引数": { "byte": "足すバイト" },
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  push(byte: number): void {
    if (this.len === this.buf.length) {
      this.grow(this.len + 1);
    }
    this.buf[this.len++] = byte;
  }

  /**
   * {
   *   "責務": "既に出した部分の、距離だけ前から長さ分をコピーして末尾に足す",
   *   "処理": [
   *     "1: 距離が出力の長さを超えていないか確かめる",
   *     "2: 容量を確保し、1バイトずつ（重なるコピーに対応するため）複製する"
   *   ],
   *   "引数": {
   *     "distance": "戻る距離（1以上）", "length": "コピーする長さ"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "距離が不正な場合は Error"
   * }
   */
  copy(distance: number, length: number): void {
    if (distance > this.len) {
      throw new Error("PNG の圧縮データが不正です（距離が範囲外）");
    }
    if (this.len + length > this.buf.length) {
      this.grow(this.len + length);
    }
    for (let i = 0; i < length; i++) {
      this.buf[this.len] = this.buf[this.len - distance]!;
      this.len++;
    }
  }

  /**
   * {
   *   "責務": "容量を、指定の大きさ以上になるまで2倍ずつ広げる",
   *   "処理": ["1: 2倍を繰り返して必要な大きさを得る", "2: 既存の内容を新しい領域へ写す"],
   *   "引数": { "min": "必要な容量" },
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  private grow(min: number): void {
    let size = this.buf.length * 2;
    while (size < min) {
      size *= 2;
    }
    const next = new Uint8Array(size);
    next.set(this.buf.subarray(0, this.len));
    this.buf = next;
  }

  /**
   * {
   *   "責務": "溜めた結果のバイト列を返す",
   *   "処理": ["1: 有効な長さの部分を切り出して返す"],
   *   "引数": {},
   *   "戻り値": "伸長結果（先頭から長さ分）",
   *   "エラー": "なし"
   * }
   */
  bytes(): Uint8Array {
    return this.buf.subarray(0, this.len);
  }
}

/**
 * {
 *   "責務": "圧縮なしのブロック（LEN・NLEN・本体）を出力へ写す（RFC 1951 3.2.4）",
 *   "処理": [
 *     "1: 次のバイト境界へ進める",
 *     "2: LEN と NLEN（LEN の反転）を検査する",
 *     "3: LEN バイトをそのまま出力へ足す"
 *   ],
 *   "引数": {
 *     "reader": "入力の読み取り位置", "out": "出力"
 *   },
 *   "戻り値": "なし",
 *   "エラー": "LEN と NLEN が一致しない・入力が足りない場合は Error"
 * }
 */
function storedBlock(reader: BitReader, out: Output): void {
  reader.alignToByte();
  const lowLength = reader.readByte();
  const highLength = reader.readByte();
  const length = lowLength | (highLength << 8);
  const lowInverse = reader.readByte();
  const highInverse = reader.readByte();
  const inverse = lowInverse | (highInverse << 8);
  if (length !== (~inverse & 0xffff)) {
    throw new Error("PNG の圧縮データが不正です（圧縮なしブロックの長さ）");
  }
  for (let i = 0; i < length; i++) {
    out.push(reader.readByte());
  }
}

/**
 * {
 *   "責務": "ハフマン符号で書かれたブロックの記号を読み、出力へ展開する（RFC 1951 3.2.5）",
 *   "処理": [
 *     "1: 記号が 256 未満ならそのバイトを出す",
 *     "2: 256 なら終わり",
 *     "3: 長さ・距離の符号を基底値と追加ビットで戻し、出力から複製する"
 *   ],
 *   "引数": {
 *     "reader": "入力の読み取り位置", "out": "出力", "lit": "長さ・リテラルの表", "dist": "距離の表"
 *   },
 *   "戻り値": "なし",
 *   "エラー": "不正な符号・距離の場合は Error"
 * }
 */
function codedBlock(reader: BitReader, out: Output, lit: Huffman, dist: Huffman): void {
  for (;;) {
    const symbol = reader.decode(lit);
    if (symbol < 256) {
      out.push(symbol);
      continue;
    }
    if (symbol === 256) {
      return;
    }
    const lengthCode = symbol - 257;
    if (lengthCode >= LENGTH_BASE.length) {
      throw new Error("PNG の圧縮データが不正です（長さの符号）");
    }
    const length = LENGTH_BASE[lengthCode]! + reader.bits(LENGTH_EXTRA[lengthCode]!);
    const distCode = reader.decode(dist);
    if (distCode >= DIST_BASE.length) {
      throw new Error("PNG の圧縮データが不正です（距離の符号）");
    }
    const distance = DIST_BASE[distCode]! + reader.bits(DIST_EXTRA[distCode]!);
    out.copy(distance, length);
  }
}

/**
 * {
 *   "責務": "動的ハフマンのブロックの符号表を、入力から読む（RFC 1951 3.2.7）",
 *   "処理": [
 *     "1: 記号数（HLIT・HDIST・HCLEN）を読み、範囲を検査する",
 *     "2: 符号長表の符号長を読み、符号長の復号表を作る",
 *     "3: 符号長を、繰り返しの記号（16・17・18）を展開しながら読む",
 *     "4: 終わりの記号（256）の長さが 0 でないか確かめ、2つの表を作る"
 *   ],
 *   "引数": {
 *     "reader": "入力の読み取り位置"
 *   },
 *   "戻り値": "長さ・リテラルの表と距離の表",
 *   "エラー": "記号数・符号長・繰り返しが不正な場合は Error"
 * }
 */
function dynamicTables(reader: BitReader): { lit: Huffman; dist: Huffman } {
  const litCount = reader.bits(5) + 257;
  const distCount = reader.bits(5) + 1;
  const codeLengthCount = reader.bits(4) + 4;
  if (litCount > 286 || distCount > 30) {
    throw new Error("PNG の圧縮データが不正です（符号の個数）");
  }
  const codeLengths = new Uint8Array(19);
  for (let i = 0; i < codeLengthCount; i++) {
    codeLengths[CODE_LENGTH_ORDER[i]!] = reader.bits(3);
  }
  const codeTable = buildHuffman(codeLengths);
  const total = litCount + distCount;
  const lengths = new Uint8Array(total);
  let at = 0;
  while (at < total) {
    const symbol = reader.decode(codeTable);
    if (symbol < 16) {
      lengths[at++] = symbol;
      continue;
    }
    let value = 0;
    let repeat: number;
    if (symbol === 16) {
      if (at === 0) {
        throw new Error("PNG の圧縮データが不正です（符号長の繰り返し）");
      }
      value = lengths[at - 1]!;
      repeat = 3 + reader.bits(2);
    } else if (symbol === 17) {
      repeat = 3 + reader.bits(3);
    } else {
      repeat = 11 + reader.bits(7);
    }
    if (at + repeat > total) {
      throw new Error("PNG の圧縮データが不正です（符号長が溢れています）");
    }
    lengths.fill(value, at, at + repeat);
    at += repeat;
  }
  if (lengths[256] === 0) {
    throw new Error("PNG の圧縮データが不正です（終わりの符号がありません）");
  }
  return {
    lit: buildHuffman(lengths.subarray(0, litCount)),
    dist: buildHuffman(lengths.subarray(litCount)),
  };
}

/**
 * {
 *   "責務": "deflate のブロックを最後のブロックまで順に伸長する（RFC 1951）",
 *   "処理": [
 *     "1: ブロックの最後の印とブロック種別（0〜2）を読む",
 *     "2: 種別に応じて、圧縮なし・固定符号・動的符号のブロックを展開する",
 *     "3: 最後のブロックまで繰り返す"
 *   ],
 *   "引数": {
 *     "reader": "入力の読み取り位置", "out": "出力"
 *   },
 *   "戻り値": "なし",
 *   "エラー": "種別 3 や不正なブロックは Error"
 * }
 */
function inflateBlocks(reader: BitReader, out: Output): void {
  let last = 0;
  do {
    last = reader.bits(1);
    const type = reader.bits(2);
    if (type === 0) {
      storedBlock(reader, out);
    } else if (type === 1) {
      codedBlock(reader, out, FIXED_TABLES.lit, FIXED_TABLES.dist);
    } else if (type === 2) {
      const tables = dynamicTables(reader);
      codedBlock(reader, out, tables.lit, tables.dist);
    } else {
      throw new Error("PNG の圧縮データが不正です（ブロック種別）");
    }
  } while (last === 0);
}

/**
 * {
 *   "責務": "zlib の形（2バイトのヘッダー・deflate・Adler-32）の圧縮データを伸長する（node:zlib の inflateSync と同じ結果）",
 *   "処理": [
 *     "1: ヘッダーの形式（圧縮方式 8・辞書なし・検査和）を確かめる",
 *     "2: deflate のブロックを伸長する",
 *     "3: 末尾の Adler-32 を、伸長結果と比べる"
 *   ],
 *   "引数": {
 *     "data": "zlib の圧縮データ（PNG の IDAT を連結したもの）"
 *   },
 *   "戻り値": "伸長したバイト列",
 *   "エラー": "ヘッダー・データ・検査和が不正な場合は Error。環境の API には依存しない（ブラウザでも動く）"
 * }
 */
export function inflateZlib(data: Uint8Array): Uint8Array {
  if (data.length < 2) {
    throw new Error("PNG の圧縮データが短すぎます");
  }
  const cmf = data[0]!;
  const flg = data[1]!;
  if ((cmf & 0x0f) !== 8 || cmf >> 4 > 7 || ((cmf << 8) | flg) % 31 !== 0) {
    throw new Error("PNG の圧縮データのヘッダーが不正です");
  }
  if (flg & 0x20) {
    throw new Error("辞書付きの圧縮データは未対応です");
  }
  const reader = new BitReader(data, 2);
  const out = new Output();
  inflateBlocks(reader, out);
  reader.alignToByte();
  const result = out.bytes();
  const at = reader.position();
  if (at + 4 > data.length) {
    throw new Error("PNG の圧縮データのチェックサムがありません");
  }
  const expected =
    ((data[at]! << 24) | (data[at + 1]! << 16) | (data[at + 2]! << 8) | data[at + 3]!) >>> 0;
  if (expected !== adler32(result)) {
    throw new Error("PNG の圧縮データのチェックサムが一致しません");
  }
  return result;
}
