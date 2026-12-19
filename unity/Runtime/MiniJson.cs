using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace HyperDot
{
    // {
    //   責務: [MiniJson: 外部ライブラリなしで動く最小のJSON解析・書出。Unity標準にSystem.Text.Jsonが無いため自前で持つ]
    //   補足: [解析結果は Dictionary<string,object> / List<object> / string / long / double / bool / null]
    // }
    public static class MiniJson
    {
        // {
        //   責務: [Parse: JSON文字列を解析する]
        //   エラー: [FormatException（不正なJSON・末尾の余分な文字・深すぎる入れ子）]
        // }
        public static object Parse(string json)
        {
            if (json == null) throw new FormatException("json is null");
            var r = new Reader(json);
            r.SkipWs();
            object v = r.Value(0);
            r.SkipWs();
            if (!r.End) throw new FormatException("unexpected trailing characters");
            return v;
        }

        // {
        //   責務: [Serialize: 解析結果と同じ型の値をJSON文字列へ書き出す。非ASCIIはそのまま出す]
        // }
        public static string Serialize(object value)
        {
            var sb = new StringBuilder();
            Write(sb, value);
            return sb.ToString();
        }

        static void Write(StringBuilder sb, object v)
        {
            switch (v)
            {
                case null: sb.Append("null"); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case string s: WriteString(sb, s); break;
                case int i: sb.Append(i.ToString(CultureInfo.InvariantCulture)); break;
                case long l: sb.Append(l.ToString(CultureInfo.InvariantCulture)); break;
                case double d: sb.Append(d.ToString("R", CultureInfo.InvariantCulture)); break;
                case IDictionary<string, object> map:
                    sb.Append('{');
                    bool first = true;
                    foreach (var kv in map)
                    {
                        if (!first) sb.Append(", ");
                        first = false;
                        WriteString(sb, kv.Key);
                        sb.Append(": ");
                        Write(sb, kv.Value);
                    }
                    sb.Append('}');
                    break;
                case System.Collections.IEnumerable seq:
                    sb.Append('[');
                    bool f = true;
                    foreach (var item in seq)
                    {
                        if (!f) sb.Append(", ");
                        f = false;
                        Write(sb, item);
                    }
                    sb.Append(']');
                    break;
                default: throw new ArgumentException("unsupported json type: " + v.GetType());
            }
        }

        static void WriteString(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4"));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
        }

        sealed class Reader
        {
            const int MaxDepth = 64;
            readonly string s;
            int p;
            public Reader(string text) { s = text; }
            public bool End => p >= s.Length;

            public void SkipWs()
            {
                while (p < s.Length && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n' || s[p] == '\r')) p++;
            }

            Exception Err(string m) => new FormatException(m + " at " + p);

            public object Value(int depth)
            {
                if (depth > MaxDepth) throw Err("nesting too deep");
                if (End) throw Err("unexpected end");
                char c = s[p];
                if (c == '{') return Obj(depth);
                if (c == '[') return Arr(depth);
                if (c == '"') return Str();
                if (Lit("true")) return true;
                if (Lit("false")) return false;
                if (Lit("null")) return null;
                return Num();
            }

            bool Lit(string w)
            {
                if (string.CompareOrdinal(s, p, w, 0, w.Length) != 0) return false;
                p += w.Length;
                return true;
            }

            object Obj(int depth)
            {
                p++;
                var d = new Dictionary<string, object>();
                SkipWs();
                if (!End && s[p] == '}') { p++; return d; }
                while (true)
                {
                    SkipWs();
                    if (End || s[p] != '"') throw Err("object key expected");
                    string k = Str();
                    SkipWs();
                    if (End || s[p] != ':') throw Err("':' expected");
                    p++;
                    SkipWs();
                    d[k] = Value(depth + 1);
                    SkipWs();
                    if (End) throw Err("unexpected end");
                    if (s[p] == ',') { p++; continue; }
                    if (s[p] == '}') { p++; return d; }
                    throw Err("',' or '}' expected");
                }
            }

            object Arr(int depth)
            {
                p++;
                var l = new List<object>();
                SkipWs();
                if (!End && s[p] == ']') { p++; return l; }
                while (true)
                {
                    SkipWs();
                    l.Add(Value(depth + 1));
                    SkipWs();
                    if (End) throw Err("unexpected end");
                    if (s[p] == ',') { p++; continue; }
                    if (s[p] == ']') { p++; return l; }
                    throw Err("',' or ']' expected");
                }
            }

            string Str()
            {
                p++;
                var sb = new StringBuilder();
                while (true)
                {
                    if (End) throw Err("unterminated string");
                    char c = s[p++];
                    if (c == '"') return sb.ToString();
                    if (c < 0x20) throw Err("control character in string");
                    if (c != '\\') { sb.Append(c); continue; }
                    if (End) throw Err("unterminated escape");
                    char e = s[p++];
                    switch (e)
                    {
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u':
                            if (p + 4 > s.Length) throw Err("bad \\u escape");
                            if (!int.TryParse(s.Substring(p, 4), NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out int cp))
                                throw Err("bad \\u escape");
                            sb.Append((char)cp);
                            p += 4;
                            break;
                        default: throw Err("bad escape");
                    }
                }
            }

            object Num()
            {
                int st = p;
                if (p < s.Length && s[p] == '-') p++;
                while (p < s.Length && (char.IsDigit(s[p]) || s[p] == '.' || s[p] == 'e' || s[p] == 'E' || s[p] == '+' || s[p] == '-')) p++;
                string t = s.Substring(st, p - st);
                if (t.Length == 0 || t == "-") throw Err("value expected");
                if (long.TryParse(t, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long l)) return l;
                if (double.TryParse(t, NumberStyles.Float, CultureInfo.InvariantCulture, out double d)) return d;
                throw Err("bad number");
            }
        }
    }
}
