/* 最小の利用例。ビルド手順は crates/hyper-dot-ffi/README.md。 */
#include <stdio.h>
#include "hyper_dot.h"

int main(void) {
    HdDoc *doc = hd_doc_new(8, 8);
    if (!doc) { fprintf(stderr, "%s\n", hd_last_error()); return 1; }
    hd_doc_paint(doc, 1, 1, 255, 0, 0, 255);
    hd_doc_paint(doc, 2, 2, 0, 0, 255, 255);
    hd_doc_undo(doc);
    HdBuffer json = hd_doc_to_json(doc);
    HdBuffer png = hd_doc_to_png(doc);
    if (!json.ptr || !png.ptr) { fprintf(stderr, "%s\n", hd_last_error()); return 1; }
    printf("json=%zu bytes png=%zu bytes\n", json.len, png.len);
    FILE *f = fopen("out.png", "wb");
    if (f) { fwrite(png.ptr, 1, png.len, f); fclose(f); }
    hd_buffer_free(json);
    hd_buffer_free(png);
    hd_doc_free(doc);
    return 0;
}
