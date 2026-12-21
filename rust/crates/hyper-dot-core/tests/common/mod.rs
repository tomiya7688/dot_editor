//! 統合テストで共有する補助関数。
//!
//! 各テストファイルから `mod common;` で読み込む。本体コード（src/）の実装は使わず、
//! テストの期待値を独立した手段で求めるための関数だけを置く。

use std::sync::OnceLock;

/// {
///   責務: [crc32: 検査用にCRC32を独立した実装（表引き）で求める]
///   処理: [
///     1: 初回だけ256項目の表を作る
///     2: 表で畳み込み、最後に反転して返す
///   ]
///   引数: [
///     bytes: CRCの対象
///   ]
///   戻り値: [CRC32値]
///   副作用: [初回呼び出し時に静的な表を一度だけ作る]
/// }
pub fn crc32(bytes: &[u8]) -> u32 {
    // 表は全テストで共有するため、静的領域に一度だけ作る
    static TABLE: OnceLock<[u32; 256]> = OnceLock::new();
    let table = TABLE.get_or_init(|| {
        let mut table = [0u32; 256];
        for (index, slot) in table.iter_mut().enumerate() {
            let mut value = index as u32;
            for _ in 0..8 {
                value = if value & 1 == 1 {
                    0xEDB8_8320 ^ (value >> 1)
                } else {
                    value >> 1
                };
            }
            *slot = value;
        }
        table
    });
    let mut value = 0xFFFF_FFFFu32;
    for byte in bytes {
        // 下位8ビットを表の添字にして1バイト分を畳み込む
        let index = ((value ^ u32::from(*byte)) & 0xFF) as usize;
        value = table[index] ^ (value >> 8);
    }
    !value
}
