using System;
using System.IO;
using System.IO.Compression;

namespace HyperDot
{
    // {
    //   責務: [PngWriter: 外部ライブラリなしで、RGBA 8ビットのPNGを書き出す]
    // }
    public static class PngWriter
    {
        static uint[] table;

        // {
        //   責務: [Crc32: PNGのチャンクで使うCRC-32を計算する]
        //   引数: [data: 対象, offset: 開始位置, count: 長さ]
        //   戻り値: [CRC-32]
        // }
        public static uint Crc32(byte[] data, int offset, int count)
        {
            if (table == null)
            {
                var t = new uint[256];
                for (uint n = 0; n < 256; n++)
                {
                    uint c = n;
                    for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                    t[n] = c;
                }
                table = t;
            }
            uint crc = 0xFFFFFFFFu;
            for (int i = offset; i < offset + count; i++) crc = table[(crc ^ data[i]) & 0xFF] ^ (crc >> 8);
            return crc ^ 0xFFFFFFFFu;
        }

        static void Be(Stream s, uint v)
        {
            s.WriteByte((byte)(v >> 24)); s.WriteByte((byte)(v >> 16)); s.WriteByte((byte)(v >> 8)); s.WriteByte((byte)v);
        }

        static void Chunk(Stream s, string type, byte[] body)
        {
            var buf = new byte[4 + body.Length];
            for (int i = 0; i < 4; i++) buf[i] = (byte)type[i];
            Array.Copy(body, 0, buf, 4, body.Length);
            Be(s, (uint)body.Length);
            s.Write(buf, 0, buf.Length);
            Be(s, Crc32(buf, 0, buf.Length));
        }

        static uint Adler32(byte[] d)
        {
            uint a = 1, b = 0;
            foreach (var x in d) { a = (a + x) % 65521; b = (b + a) % 65521; }
            return (b << 16) | a;
        }

        // {
        //   責務: [Encode: 行優先のRGBA画素列をPNG（RGBA 8ビット・フィルタ0）のバイト列にする]
        //   引数: [pixels: 行優先の画素列, width/height: 寸法]
        //   戻り値: [PNGのバイト列]
        //   エラー: [ArgumentException（寸法と画素数が合わない）]
        // }
        public static byte[] Encode(Rgba[] pixels, int width, int height)
        {
            return Encode(pixels, width, height, null, null);
        }

        // {
        //   責務: [Encode: RGBA 8ビットのPNGを書き、IHDRの直後に任意の補助チャンクを1つ置く（完成絵形式のdtEd用）]
        //   処理: [
        //     1: 寸法と画素数を検査する
        //     2: IHDR・（指定があれば）補助チャンク・IDAT・IENDの順に書く
        //   ]
        //   引数: [pixels: 行優先の画素列, width/height: 寸法, extraType: 補助チャンクの種別4文字（nullなら無し）, extraBody: 補助チャンクの本体]
        //   戻り値: [PNGのバイト列]
        //   エラー: [ArgumentException（寸法と画素数が合わない・種別が4文字でない）]
        // }
        public static byte[] Encode(Rgba[] pixels, int width, int height, string extraType, byte[] extraBody)
        {
            if (width < 1 || height < 1 || pixels.Length != width * height) throw new ArgumentException("pixel count does not match size");
            if (extraType != null && (extraType.Length != 4 || extraBody == null)) throw new ArgumentException("chunk type must be 4 characters and body must be given");
            var raw = new byte[(width * 4 + 1) * height];
            int p = 0;
            for (int y = 0; y < height; y++)
            {
                raw[p++] = 0;
                for (int x = 0; x < width; x++)
                {
                    var c = pixels[y * width + x];
                    raw[p++] = c.R; raw[p++] = c.G; raw[p++] = c.B; raw[p++] = c.A;
                }
            }
            byte[] z;
            using (var ms = new MemoryStream())
            {
                ms.WriteByte(0x78); ms.WriteByte(0x9C);
                using (var ds = new DeflateStream(ms, CompressionLevel.Optimal, true)) ds.Write(raw, 0, raw.Length);
                Be(ms, Adler32(raw));
                z = ms.ToArray();
            }
            using (var o = new MemoryStream())
            {
                o.Write(new byte[] { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A }, 0, 8);
                var ihdr = new byte[13];
                ihdr[0] = (byte)(width >> 24); ihdr[1] = (byte)(width >> 16); ihdr[2] = (byte)(width >> 8); ihdr[3] = (byte)width;
                ihdr[4] = (byte)(height >> 24); ihdr[5] = (byte)(height >> 16); ihdr[6] = (byte)(height >> 8); ihdr[7] = (byte)height;
                ihdr[8] = 8; ihdr[9] = 6;
                Chunk(o, "IHDR", ihdr);
                // 補助チャンクはIHDRの直後に置く（dtEdの位置の規則）
                if (extraType != null) Chunk(o, extraType, extraBody);
                Chunk(o, "IDAT", z);
                Chunk(o, "IEND", new byte[0]);
                return o.ToArray();
            }
        }
    }
}
