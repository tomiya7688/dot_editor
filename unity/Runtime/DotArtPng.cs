using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HyperDot
{
    // {
    //   責務: [DotArtMeta: 完成絵形式（dtEd）に書く、ドット1つの大きさと作者表記]
    //   フィールド: [Scale: ドット1つの見た目の大きさ（1から1024、既定1）, Author: 作者表記（任意、UTF-8で256バイト以下、nullなら省く）]
    // }
    public sealed class DotArtMeta
    {
        public int Scale = 1;
        public string Author;
    }

    // {
    //   責務: [DotArtInfo: 読んだdtEdの中身]
    //   フィールド: [FormatVersion: 形式の版（現在は1）, Scale: 拡大率の目安, Palette: 使った色（読んだ順）, Author: 作者表記（無ければnull）]
    // }
    public sealed class DotArtInfo
    {
        public long FormatVersion;
        public int Scale;
        public List<Rgba> Palette;
        public string Author;
    }

    // {
    //   責務: [DotArtFile: dtEd付きPNGを読んだ結果。dtEdが無ければInfoはnull]
    //   フィールド: [Width/Height: IHDRの寸法, Info: dtEdの中身（無ければnull）]
    // }
    public sealed class DotArtFile
    {
        public int Width;
        public int Height;
        public DotArtInfo Info;
    }

    // {
    //   責務: [DotArtException: 完成絵形式の書出し・読込の失敗を、Rust版と同じ種別名で表す]
    //   フィールド: [Kind: 種別名（not_png・corrupt・invalid_header・invalid_json・unknown_version・resolution_mismatch・invalid_field）]
    // }
    public sealed class DotArtException : Exception
    {
        public string Kind { get; }

        // {
        //   責務: [DotArtException: 種別名と説明から例外を作る]
        //   引数: [kind: 種別名, detail: 説明（どの項目かなど）]
        // }
        public DotArtException(string kind, string detail)
            : base(kind + (string.IsNullOrEmpty(detail) ? "" : ": " + detail))
        {
            Kind = kind;
        }
    }

    // {
    //   責務: [DotArtPng: 完成絵形式（補助チャンクdtEdにドット絵の情報を持つPNG）の書出しと読込を、C#だけで行う。Rust版dot_art_pngと同じ規則]
    //   補足: [dtEdはUTF-8のJSON（キーは昇順・空白なし）。読込は全チャンクのCRCと並びを検査し、画素は復号しない]
    // }
    public static class DotArtPng
    {
        public const string ChunkType = "dtEd";
        public const long FormatVersion = 1;
        public const int MaxPaletteColors = 65536;
        public const int MaxScale = 1024;
        public const int MaxAuthorBytes = 256;
        public const int MaxChunkBytes = 2 * 1024 * 1024;

        static readonly byte[] Signature = { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A };

        // {
        //   責務: [Encode: 画素列からdtEd付きのPNGを作る]
        //   処理: [
        //     1: スケール・作者表記・色数の上限を検査する
        //     2: 色を(R,G,B,A)の昇順・重複なしにし、キーを昇順にしたJSONを作る
        //     3: IHDRの直後にdtEdを置いてPNGにする
        //   ]
        //   引数: [pixels: 行優先の画素列, width/height: 寸法, meta: スケールと作者表記（nullなら既定値）]
        //   戻り値: [PNGのバイト列]
        //   エラー: [DotArtException（範囲外の値・色数超過）, ArgumentException（寸法が上限外・画素数が合わない）]
        // }
        public static byte[] Encode(Rgba[] pixels, int width, int height, DotArtMeta meta)
        {
            if (width < 1 || height < 1 || width > Project.MaxDimension || height > Project.MaxDimension
                || (long)width * height > Project.MaxPixels)
                throw new ArgumentException("resolution dimensions are outside the limit");
            if (meta == null) meta = new DotArtMeta();
            if (meta.Scale < 1 || meta.Scale > MaxScale) throw Fail("invalid_field", "scale");
            if (meta.Author != null && Encoding.UTF8.GetByteCount(meta.Author) > MaxAuthorBytes) throw Fail("invalid_field", "author");
            var palette = SortedPalette(pixels);
            if (palette.Count > MaxPaletteColors) throw Fail("invalid_field", "palette");

            var sb = new StringBuilder();
            sb.Append('{');
            if (meta.Author != null) sb.Append("\"author\":").Append(MiniJson.Serialize(meta.Author)).Append(',');
            sb.Append("\"format_version\":").Append(I(FormatVersion));
            sb.Append(",\"height\":").Append(I(height));
            sb.Append(",\"palette\":[");
            for (int i = 0; i < palette.Count; i++)
            {
                if (i > 0) sb.Append(',');
                var c = palette[i];
                sb.Append('[').Append(I(c.R)).Append(',').Append(I(c.G)).Append(',').Append(I(c.B)).Append(',').Append(I(c.A)).Append(']');
            }
            sb.Append("],\"scale\":").Append(I(meta.Scale));
            sb.Append(",\"width\":").Append(I(width)).Append('}');
            var body = Encoding.UTF8.GetBytes(sb.ToString());
            if (body.Length > MaxChunkBytes) throw Fail("invalid_field", "size");
            return PngWriter.Encode(pixels, width, height, ChunkType, body);
        }

        // {
        //   責務: [CountColors: 画素列に含まれる異なる色の数を数える（dtEdの色数上限の判定用）]
        //   引数: [pixels: 行優先の画素列]
        //   戻り値: [異なる色の数]
        // }
        public static int CountColors(Rgba[] pixels) => new HashSet<Rgba>(pixels).Count;

        // {
        //   責務: [Read: PNGのバイト列を読み、寸法とdtEdの中身を返す。dtEdが無ければInfoはnull]
        //   処理: [
        //     1: 署名とチャンクの長さ・CRC・並び（IHDRが先頭、IENDが最後）を検査する
        //     2: dtEdがあれば、IHDRが8ビットRGBAであることと、JSONの各項目を検査する
        //   ]
        //   引数: [bytes: PNGのバイト列]
        //   戻り値: [寸法とdtEdの中身]
        //   エラー: [DotArtException（種別名つき。壊れた入力でも例外以外で落ちない）]
        // }
        public static DotArtFile Read(byte[] bytes)
        {
            if (bytes == null || bytes.Length < Signature.Length) throw Fail("not_png", null);
            for (int i = 0; i < Signature.Length; i++)
                if (bytes[i] != Signature[i]) throw Fail("not_png", null);

            int position = Signature.Length;
            byte[] header = null;
            byte[] dotArt = null;
            bool hasIdat = false;
            bool ended = false;
            while (position < bytes.Length)
            {
                if (ended) throw Fail("corrupt", null);
                uint length = BeU32(bytes, position);
                if (length > int.MaxValue) throw Fail("corrupt", null);
                long dataEnd = position + 8L + length;
                if (dataEnd + 4 > bytes.Length) throw Fail("corrupt", null);
                uint stored = BeU32(bytes, (int)dataEnd);
                string kind = Encoding.ASCII.GetString(bytes, position + 4, 4);
                // 種別と本体のCRC（長さ欄は含めない）
                if (stored != PngWriter.Crc32(bytes, position + 4, 4 + (int)length)) throw Fail("corrupt", null);
                var data = new byte[length];
                Array.Copy(bytes, position + 8, data, 0, (int)length);
                if (header == null && kind != "IHDR") throw Fail("corrupt", null);
                switch (kind)
                {
                    case "IHDR":
                        if (header != null) throw Fail("corrupt", null);
                        if (data.Length != 13) throw Fail("invalid_header", null);
                        header = data;
                        break;
                    case "IDAT":
                        hasIdat = true;
                        break;
                    case "IEND":
                        ended = true;
                        break;
                    case ChunkType:
                        if (dotArt != null) throw Fail("corrupt", null);
                        dotArt = data;
                        break;
                }
                position = (int)dataEnd + 4;
            }
            if (header == null || !ended || !hasIdat) throw Fail("corrupt", null);
            uint w = BeU32(header, 0), h = BeU32(header, 4);
            if (w > int.MaxValue || h > int.MaxValue) throw Fail("invalid_header", null);
            var file = new DotArtFile { Width = (int)w, Height = (int)h };
            if (dotArt != null)
            {
                // dtEdがあるときは8ビットRGBA（色の種類6・圧縮・フィルタ・インターレースは0）に限る
                if (header[8] != 8 || header[9] != 6 || header[10] != 0 || header[11] != 0 || header[12] != 0)
                    throw Fail("invalid_header", null);
                file.Info = ParseInfo(dotArt, file.Width, file.Height);
            }
            return file;
        }

        // {
        //   責務: [ParseInfo: dtEdのJSONを検査して中身にする]
        //   処理: [
        //     1: UTF-8とJSONの形を確かめる
        //     2: 形式の版・寸法（IHDRと一致）・スケール・色・作者表記を検査する
        //   ]
        //   引数: [data: dtEdの本体, width/height: IHDRの寸法]
        //   戻り値: [検査済みの中身]
        //   エラー: [DotArtException（invalid_json・unknown_version・resolution_mismatch・invalid_field）]
        // }
        static DotArtInfo ParseInfo(byte[] data, int width, int height)
        {
            if (data.Length > MaxChunkBytes) throw Fail("invalid_field", "size");
            Dictionary<string, object> obj;
            try
            {
                var text = new UTF8Encoding(false, true).GetString(data);
                obj = MiniJson.Parse(text) as Dictionary<string, object>;
            }
            catch (Exception e) when (e is FormatException || e is DecoderFallbackException)
            {
                throw Fail("invalid_json", null);
            }
            if (obj == null) throw Fail("invalid_json", null);

            long formatVersion = Integer(obj, "format_version");
            if (formatVersion != FormatVersion) throw Fail("unknown_version", formatVersion.ToString(CultureInfo.InvariantCulture));
            if (Integer(obj, "width") != width || Integer(obj, "height") != height) throw Fail("resolution_mismatch", null);
            if (width > Project.MaxDimension || height > Project.MaxDimension || (long)width * height > Project.MaxPixels)
                throw Fail("invalid_field", "width");
            long scale = Integer(obj, "scale");
            if (scale < 1 || scale > MaxScale) throw Fail("invalid_field", "scale");

            var entries = obj.TryGetValue("palette", out var pv) ? pv as List<object> : null;
            if (entries == null || entries.Count > MaxPaletteColors || entries.Count > (long)width * height)
                throw Fail("invalid_field", "palette");
            var palette = new List<Rgba>(entries.Count);
            foreach (var entry in entries)
            {
                var parts = entry as List<object>;
                if (parts == null || parts.Count != 4) throw Fail("invalid_field", "palette");
                var c = new byte[4];
                for (int i = 0; i < 4; i++)
                {
                    if (!(parts[i] is long v) || v < 0 || v > 255) throw Fail("invalid_field", "palette");
                    c[i] = (byte)v;
                }
                palette.Add(new Rgba(c[0], c[1], c[2], c[3]));
            }

            string author = null;
            if (obj.TryGetValue("author", out var av) && av != null)
            {
                author = av as string;
                if (author == null || Encoding.UTF8.GetByteCount(author) > MaxAuthorBytes) throw Fail("invalid_field", "author");
            }
            return new DotArtInfo { FormatVersion = formatVersion, Scale = (int)scale, Palette = palette, Author = author };
        }

        // {
        //   責務: [Integer: JSONの項目を0以上の整数として取り出す]
        //   引数: [obj: JSONの辞書, name: 項目名]
        //   戻り値: [整数の値]
        //   エラー: [DotArtException（invalid_field・項目が無い・整数でない・負）]
        // }
        static long Integer(Dictionary<string, object> obj, string name)
        {
            if (obj.TryGetValue(name, out var v) && v is long l && l >= 0) return l;
            throw Fail("invalid_field", name);
        }

        // {
        //   責務: [SortedPalette: 画素の色を重複なし・(R,G,B,A)の昇順にする]
        //   引数: [pixels: 行優先の画素列]
        //   戻り値: [並べた色の一覧]
        // }
        static List<Rgba> SortedPalette(Rgba[] pixels)
        {
            var list = new List<Rgba>(new HashSet<Rgba>(pixels));
            list.Sort(CompareColors);
            return list;
        }

        // {
        //   責務: [CompareColors: 2色を(R,G,B,A)の順に比べる]
        //   引数: [a/b: 比べる色]
        //   戻り値: [負・0・正]
        // }
        static int CompareColors(Rgba a, Rgba b)
        {
            int c = a.R.CompareTo(b.R);
            if (c != 0) return c;
            c = a.G.CompareTo(b.G);
            if (c != 0) return c;
            c = a.B.CompareTo(b.B);
            return c != 0 ? c : a.A.CompareTo(b.A);
        }

        // {
        //   責務: [BeU32: 指定位置から4バイトのビッグエンディアン整数を読む]
        //   引数: [bytes: 対象, at: 位置]
        //   戻り値: [読んだ値]
        //   エラー: [DotArtException（範囲外は壊れたPNG）]
        // }
        static uint BeU32(byte[] bytes, long at)
        {
            if (at < 0 || at + 4 > bytes.Length) throw Fail("corrupt", null);
            int i = (int)at;
            return ((uint)bytes[i] << 24) | ((uint)bytes[i + 1] << 16) | ((uint)bytes[i + 2] << 8) | bytes[i + 3];
        }

        static string I(long v) => v.ToString(CultureInfo.InvariantCulture);

        static DotArtException Fail(string kind, string detail) => new DotArtException(kind, detail);
    }
}
