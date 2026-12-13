//! 依存なしのDEFLATE（RFC 1951）展開器。固定・可変ハフマンとストアドブロックを扱う。
//!
//! 入力は信頼しない。配列の参照は全て境界を検査し、出力は呼び出し側が渡す上限で止める。

/// {
///   責務: [InflateError: DEFLATE展開の失敗を分類する]
///   フィールド: [
///     Invalid: 不正なブロック種別・ハフマン符号・距離・長さの不整合
///     Truncated: 入力が途中で終わった
///     TooLong: 出力が渡された上限を超えた
///   ]
/// }
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) enum InflateError {
    Invalid,
    Truncated,
    TooLong,
}

const MAX_BITS: usize = 15;
const LENGTH_BASE: [u16; 29] = [
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131,
    163, 195, 227, 258,
];
const LENGTH_EXTRA: [u8; 29] = [
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];
const DIST_BASE: [u16; 30] = [
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
    2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
];
const DIST_EXTRA: [u8; 30] = [
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13,
    13,
];
const CODE_LENGTH_ORDER: [usize; 19] = [
    16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15,
];

/// {
///   責務: [BitReader: バイト列をLSBから1ビットずつ読む]
///   フィールド: [
///     data: 入力
///     pos: 次に読むバイト位置
///     buf: 未使用のビット
///     count: bufの有効ビット数
///   ]
/// }
struct BitReader<'a> {
    data: &'a [u8],
    pos: usize,
    buf: u32,
    count: u32,
}

impl<'a> BitReader<'a> {
    /// {
    ///   責務: [bits: 指定ビット数（16以下）を読む]
    ///   処理: [
    ///     1: 足りない分だけバイトを補充する（入力末尾ならTruncated）
    ///     2: 下位から値を取り出す
    ///   ]
    ///   引数: [
    ///     self: 読み取り位置
    ///     need: 読むビット数
    ///   ]
    ///   戻り値: [値または入力不足]
    /// }
    fn bits(&mut self, need: u32) -> Result<u32, InflateError> {
        while self.count < need {
            let byte = *self.data.get(self.pos).ok_or(InflateError::Truncated)?;
            self.pos += 1;
            self.buf |= u32::from(byte) << self.count;
            self.count += 8;
        }
        let value = self.buf & ((1u32 << need) - 1);
        self.buf >>= need;
        self.count -= need;
        Ok(value)
    }

    /// {
    ///   責務: [align: 部分的に読んだバイトの残りを捨てて境界に揃える]
    ///   処理: [
    ///     1: 補充は必要分だけなので、残りビットは1バイト未満である
    ///     2: 残りを全て捨てる
    ///   ]
    ///   引数: [
    ///     self: 読み取り位置
    ///   ]
    ///   戻り値: [なし]
    /// }
    fn align(&mut self) {
        self.buf = 0;
        self.count = 0;
    }
}

/// {
///   責務: [Huffman: 正準ハフマン符号の復号表]
///   フィールド: [
///     count: 符号長ごとの符号数
///     symbols: 符号順に並べた記号
///   ]
/// }
struct Huffman {
    count: [u16; MAX_BITS + 1],
    symbols: Vec<u16>,
}

impl Huffman {
    /// {
    ///   責務: [new: 符号長の並びから復号表を作る]
    ///   処理: [
    ///     1: 符号長ごとの個数を数える
    ///     2: 過剰に割り当てた符号をInvalidにする
    ///     3: 不完全な符号は符号数1以下のときだけ許す
    ///     4: 長さ・記号の順に記号を並べる
    ///   ]
    ///   引数: [
    ///     lengths: 記号ごとの符号長（0は未使用）
    ///   ]
    ///   戻り値: [復号表または不正]
    /// }
    fn new(lengths: &[u8]) -> Result<Self, InflateError> {
        let mut count = [0u16; MAX_BITS + 1];
        for length in lengths {
            let slot = count
                .get_mut(usize::from(*length))
                .ok_or(InflateError::Invalid)?;
            *slot += 1;
        }
        let used: usize = count.iter().skip(1).map(|c| usize::from(*c)).sum();
        let mut left: i32 = 1;
        for slot in count.iter().skip(1) {
            left <<= 1;
            left -= i32::from(*slot);
            if left < 0 {
                return Err(InflateError::Invalid);
            }
        }
        if left > 0 && used > 1 {
            return Err(InflateError::Invalid);
        }
        let mut offsets = [0usize; MAX_BITS + 2];
        for length in 1..=MAX_BITS {
            offsets[length + 1] = offsets[length] + usize::from(count[length]);
        }
        let mut symbols = vec![0u16; used];
        for (symbol, length) in lengths.iter().enumerate() {
            let length = usize::from(*length);
            if length != 0 {
                let slot = symbols
                    .get_mut(offsets[length])
                    .ok_or(InflateError::Invalid)?;
                *slot = u16::try_from(symbol).map_err(|_| InflateError::Invalid)?;
                offsets[length] += 1;
            }
        }
        count[0] = 0;
        Ok(Self { count, symbols })
    }

    /// {
    ///   責務: [decode: 次の記号を1つ復号する]
    ///   処理: [
    ///     1: 1ビットずつ符号を伸ばし、その長さの範囲に入るか調べる
    ///     2: 15ビットまで一致しなければInvalid
    ///   ]
    ///   引数: [
    ///     self: 復号表
    ///     reader: ビット入力
    ///   ]
    ///   戻り値: [記号または失敗]
    /// }
    fn decode(&self, reader: &mut BitReader) -> Result<u16, InflateError> {
        let mut code: i32 = 0;
        let mut first: i32 = 0;
        let mut index: i32 = 0;
        for length in 1..=MAX_BITS {
            code |= reader.bits(1)? as i32;
            let count = i32::from(self.count[length]);
            if code - count < first {
                let at =
                    usize::try_from(index + (code - first)).map_err(|_| InflateError::Invalid)?;
                return self.symbols.get(at).copied().ok_or(InflateError::Invalid);
            }
            index += count;
            first += count;
            first <<= 1;
            code <<= 1;
        }
        Err(InflateError::Invalid)
    }
}

/// {
///   責務: [inflate: 生のDEFLATE列を展開する]
///   処理: [
///     1: ブロックごとにヘッダ3ビットを読む
///     2: ストアド・固定・可変ハフマンを展開する
///     3: 最終ブロックで止め、読み進めたバイト数を返す
///   ]
///   引数: [
///     data: DEFLATE列（zlibヘッダなし）
///     max_output: 出力の最大バイト数
///   ]
///   戻り値: [出力と消費バイト数、または失敗]
/// }
pub(super) fn inflate(data: &[u8], max_output: usize) -> Result<(Vec<u8>, usize), InflateError> {
    let mut reader = BitReader {
        data,
        pos: 0,
        buf: 0,
        count: 0,
    };
    let mut out: Vec<u8> = Vec::new();
    loop {
        let last = reader.bits(1)? == 1;
        match reader.bits(2)? {
            0 => stored_block(&mut reader, &mut out, max_output)?,
            1 => {
                let (literal, distance) = fixed_tables()?;
                codes_block(&mut reader, &mut out, max_output, &literal, &distance)?;
            }
            2 => {
                let (literal, distance) = dynamic_tables(&mut reader)?;
                codes_block(&mut reader, &mut out, max_output, &literal, &distance)?;
            }
            _ => return Err(InflateError::Invalid),
        }
        if last {
            break;
        }
    }
    reader.align();
    Ok((out, reader.pos))
}

/// {
///   責務: [stored_block: ストアドブロックを出力へ写す]
///   処理: [
///     1: バイト境界へ揃え、LENとNLENの補数関係を確認する
///     2: 出力上限と入力長を検査して写す
///   ]
///   引数: [
///     reader: ビット入力
///     out: 出力
///     max_output: 出力の上限
///   ]
///   戻り値: [成功または失敗]
/// }
fn stored_block(
    reader: &mut BitReader,
    out: &mut Vec<u8>,
    max_output: usize,
) -> Result<(), InflateError> {
    reader.align();
    let header = reader
        .data
        .get(reader.pos..reader.pos.checked_add(4).ok_or(InflateError::Invalid)?)
        .ok_or(InflateError::Truncated)?;
    let len = u16::from_le_bytes([header[0], header[1]]);
    let nlen = u16::from_le_bytes([header[2], header[3]]);
    if len != !nlen {
        return Err(InflateError::Invalid);
    }
    reader.pos += 4;
    let len = usize::from(len);
    let end = reader.pos.checked_add(len).ok_or(InflateError::Invalid)?;
    let body = reader
        .data
        .get(reader.pos..end)
        .ok_or(InflateError::Truncated)?;
    if out.len() + len > max_output {
        return Err(InflateError::TooLong);
    }
    out.extend_from_slice(body);
    reader.pos = end;
    Ok(())
}

/// {
///   責務: [fixed_tables: 固定ハフマンの復号表を作る]
///   処理: [
///     1: 記号0〜287の符号長を8・9・7・8で定める
///     2: 距離は5ビットの32記号とする（30・31は使用時にInvalid）
///   ]
///   引数: []
///   戻り値: [(リテラル/長さ表, 距離表)]
/// }
fn fixed_tables() -> Result<(Huffman, Huffman), InflateError> {
    let mut lengths = [8u8; 288];
    lengths[144..256].fill(9);
    lengths[256..280].fill(7);
    Ok((Huffman::new(&lengths)?, Huffman::new(&[5u8; 32])?))
}

/// {
///   責務: [dynamic_tables: 可変ハフマンブロックの表を読む]
///   処理: [
///     1: HLIT・HDIST・HCLENを読み、範囲を検査する
///     2: 符号長の符号を読み、繰り返し符号を展開する
///     3: 終端記号256の符号が無ければInvalidにする
///   ]
///   引数: [
///     reader: ビット入力
///   ]
///   戻り値: [(リテラル/長さ表, 距離表)]
/// }
fn dynamic_tables(reader: &mut BitReader) -> Result<(Huffman, Huffman), InflateError> {
    let literal_count = reader.bits(5)? as usize + 257;
    let distance_count = reader.bits(5)? as usize + 1;
    let code_count = reader.bits(4)? as usize + 4;
    if literal_count > 286 || distance_count > 30 {
        return Err(InflateError::Invalid);
    }
    let mut code_lengths = [0u8; 19];
    for position in CODE_LENGTH_ORDER.iter().take(code_count) {
        code_lengths[*position] = reader.bits(3)? as u8;
    }
    let length_code = Huffman::new(&code_lengths)?;
    let total = literal_count + distance_count;
    let mut lengths = vec![0u8; total];
    let mut at = 0usize;
    while at < total {
        let symbol = length_code.decode(reader)?;
        if symbol < 16 {
            lengths[at] = symbol as u8;
            at += 1;
            continue;
        }
        let (value, repeat) = match symbol {
            16 => {
                let previous = if at == 0 {
                    return Err(InflateError::Invalid);
                } else {
                    lengths[at - 1]
                };
                (previous, 3 + reader.bits(2)? as usize)
            }
            17 => (0, 3 + reader.bits(3)? as usize),
            _ => (0, 11 + reader.bits(7)? as usize),
        };
        let end = at.checked_add(repeat).ok_or(InflateError::Invalid)?;
        let target = lengths.get_mut(at..end).ok_or(InflateError::Invalid)?;
        target.fill(value);
        at = end;
    }
    if lengths[256] == 0 {
        return Err(InflateError::Invalid);
    }
    let literal = Huffman::new(&lengths[..literal_count])?;
    let distance = Huffman::new(&lengths[literal_count..])?;
    Ok((literal, distance))
}

/// {
///   責務: [codes_block: ハフマン符号のブロック本体を展開する]
///   処理: [
///     1: 記号を復号し、リテラルは出力へ追加する
///     2: 長さ記号は距離を読み、窓内の過去の出力を写す
///     3: 終端記号で戻る
///   ]
///   引数: [
///     reader: ビット入力
///     out: 出力
///     max_output: 出力の上限
///     literal: リテラル/長さ表
///     distance: 距離表
///   ]
///   戻り値: [成功または失敗]
/// }
fn codes_block(
    reader: &mut BitReader,
    out: &mut Vec<u8>,
    max_output: usize,
    literal: &Huffman,
    distance: &Huffman,
) -> Result<(), InflateError> {
    loop {
        let symbol = usize::from(literal.decode(reader)?);
        if symbol < 256 {
            if out.len() >= max_output {
                return Err(InflateError::TooLong);
            }
            out.push(symbol as u8);
            continue;
        }
        if symbol == 256 {
            return Ok(());
        }
        let index = symbol - 257;
        let base = *LENGTH_BASE.get(index).ok_or(InflateError::Invalid)?;
        let extra = *LENGTH_EXTRA.get(index).ok_or(InflateError::Invalid)?;
        let length = usize::from(base) + reader.bits(u32::from(extra))? as usize;
        let dist_symbol = usize::from(distance.decode(reader)?);
        let dist_base = *DIST_BASE.get(dist_symbol).ok_or(InflateError::Invalid)?;
        let dist_extra = *DIST_EXTRA.get(dist_symbol).ok_or(InflateError::Invalid)?;
        let back = usize::from(dist_base) + reader.bits(u32::from(dist_extra))? as usize;
        if back > out.len() {
            return Err(InflateError::Invalid);
        }
        if out.len() + length > max_output {
            return Err(InflateError::TooLong);
        }
        let start = out.len() - back;
        for offset in 0..length {
            let byte = out[start + offset];
            out.push(byte);
        }
    }
}
