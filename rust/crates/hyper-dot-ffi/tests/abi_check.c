/* ヘッダの宣言を型付き関数ポインタで検査し、型サイズと定数を出力する（CHECK_DECLS付きは-cのみ=リンクしない。無しは型サイズを出力）。 */
#include <stdio.h>
#include <stdalign.h>
#include "hyper_dot.h"

#ifdef CHECK_DECLS
HdDoc *(*chk_new)(uint32_t, uint32_t) = hd_doc_new;
int32_t (*chk_paint)(HdDoc *, uint32_t, uint32_t, uint8_t, uint8_t, uint8_t, uint8_t) = hd_doc_paint;
int32_t (*chk_fill)(HdDoc *, uint32_t, uint32_t, uint8_t, uint8_t, uint8_t, uint8_t) = hd_doc_fill;
int32_t (*chk_res)(HdDoc *, uint32_t, uint32_t) = hd_doc_set_resolution;
int32_t (*chk_add)(HdDoc *, const char *) = hd_doc_add_layer;
int32_t (*chk_rm)(HdDoc *, const char *) = hd_doc_remove_layer;
int32_t (*chk_sel)(HdDoc *, const char *) = hd_doc_select_layer;
int32_t (*chk_vis)(HdDoc *, const char *, int32_t) = hd_doc_set_layer_visible;
uint32_t (*chk_cnt)(const HdDoc *) = hd_doc_layer_count;
HdBuffer (*chk_png)(const HdDoc *) = hd_doc_to_png;
#endif

int main(void) {
    printf("%zu %zu\n", sizeof(HdBuffer), alignof(HdBuffer));
    printf("%d %d %d %d\n", HD_OK, HD_ERR_NULL, HD_ERR_ARG, HD_ERR_OP);
    return 0;
}
