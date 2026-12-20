/* Hyper Dot C ABI（手書きヘッダ）。実装は hyper-dot-ffi crate。 */
#ifndef HYPER_DOT_H
#define HYPER_DOT_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define HD_OK 0
#define HD_ERR_NULL (-1)
#define HD_ERR_ARG (-2)
#define HD_ERR_OP (-3)

typedef struct HdDoc HdDoc; /* 作品の不透明ハンドル */

typedef struct HdBuffer {
    uint8_t *ptr; /* 失敗時は NULL */
    size_t len;
} HdBuffer;

/* 直近のエラー文（スレッドごと）。無ければ NULL。 */
const char *hd_last_error(void);

/* 作成・解放。失敗時 NULL。 */
HdDoc *hd_doc_new(uint32_t width, uint32_t height);
void hd_doc_free(HdDoc *doc);
uint32_t hd_doc_width(const HdDoc *doc);
uint32_t hd_doc_height(const HdDoc *doc);

/* 編集。戻り値: 1=変更あり, 0=変更なし, 負=エラー。 */
int32_t hd_doc_paint(HdDoc *doc, uint32_t x, uint32_t y,
                     uint8_t r, uint8_t g, uint8_t b, uint8_t a);
int32_t hd_doc_erase(HdDoc *doc, uint32_t x, uint32_t y);
int32_t hd_doc_undo(HdDoc *doc);
int32_t hd_doc_redo(HdDoc *doc);

/* レイヤー（name は NUL 終端 UTF-8）。remove の name は NULL で選択中。戻り値 1=成功, 負=エラー。 */
uint32_t hd_doc_layer_count(const HdDoc *doc);
int32_t hd_doc_add_layer(HdDoc *doc, const char *name);
int32_t hd_doc_remove_layer(HdDoc *doc, const char *name);
int32_t hd_doc_select_layer(HdDoc *doc, const char *name);
int32_t hd_doc_set_layer_visible(HdDoc *doc, const char *name, int32_t visible);

/* 選択中レイヤーの塗りつぶしと、論理解像度の変更。戻り値は編集と同じ。 */
int32_t hd_doc_fill(HdDoc *doc, uint32_t x, uint32_t y,
                    uint8_t r, uint8_t g, uint8_t b, uint8_t a);
int32_t hd_doc_set_resolution(HdDoc *doc, uint32_t width, uint32_t height);

/* 上限（辺8192・総画素33,177,600）つきの解像度変更、2倍、半分。戻り値は編集と同じ。 */
int32_t hd_doc_resize(HdDoc *doc, uint32_t width, uint32_t height);
int32_t hd_doc_upscale(HdDoc *doc);
int32_t hd_doc_halve(HdDoc *doc);

/* 画像（PNG/WebP/BMP/JPEG/GIF）を新しいレイヤーとして取り込む。1=追加, 負=エラー。 */
int32_t hd_doc_import_image(HdDoc *doc, const uint8_t *data, size_t len);

/* 比率プリセット（1:1,16:9,9:16,3:2,2:3）。name は静的文字列（解放不要）。size は 0=成功, -1=NULL, -2=未知。 */
uint32_t hd_ratio_preset_count(void);
const char *hd_ratio_preset_name(uint32_t index);
int32_t hd_ratio_preset_size(const char *name, uint32_t *out_width, uint32_t *out_height);
HdDoc *hd_doc_new_ratio(const char *name);

/* 合成結果を RGBA8 で out へ書く。cap は 幅*高さ*4 以上。0=成功, 負=エラー。 */
int32_t hd_doc_render_rgba(const HdDoc *doc, uint8_t *out, size_t cap);

/* JSON(UTF-8) の読込・書出、PNG 書出。書出は hd_buffer_free で解放する。 */
HdDoc *hd_doc_from_json(const uint8_t *data, size_t len);
HdBuffer hd_doc_to_json(const HdDoc *doc);
HdBuffer hd_doc_to_png(const HdDoc *doc);
/* dtEd チャンク付き完成絵PNG。scale は 1..1024、author は NULL 可。 */
HdBuffer hd_doc_to_png_dot_art(const HdDoc *doc, uint32_t scale, const char *author);
void hd_buffer_free(HdBuffer buf);

#ifdef __cplusplus
}
#endif

#endif
