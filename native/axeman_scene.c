#include <stdint.h>

#define CELL 64
#define GRID 32

typedef struct {
    int x;
    int y;
    int w;
    int h;
} Rect;

typedef struct {
    int start;
    int end;
    unsigned index;
} Span;

static int min(int x, int y) { return x < y ? x : y; }
static int max(int x, int y) { return x > y ? x : y; }

static int touches(Rect a, Rect b)
{
    return a.w > 0 && a.h > 0 && a.x < b.x + b.w && a.x + a.w > b.x
        && a.y < b.y + b.h && a.y + a.h > b.y;
}

/* Returns -1 for an unsupported viewport, -2 when a full redraw is cheaper. */
__declspec(dllexport) int axeman_scene_plan(
    const Rect *dirty, unsigned dirty_count, int width, int height,
    const Rect *items, unsigned item_count, Rect *patches, unsigned max_patches,
    uint16_t *indices, unsigned *counts
)
{
    uint32_t rows[GRID] = {0};
    Span previous[GRID];
    unsigned previous_count = 0;
    unsigned patch_count = 0;
    unsigned i;
    int row;
    int pixel_area = 0;
    const int cols = (width + CELL - 1) / CELL;
    const int height_cells = (height + CELL - 1) / CELL;

    if (cols <= 0 || cols > GRID || height_cells <= 0 || height_cells > GRID || item_count > UINT16_MAX) {
        return -1;
    }

    for (i = 0; i < dirty_count; ++i) {
        const Rect input = dirty[i];
        const int left = max(0, input.x);
        const int right = min(width, input.x + input.w);
        const int top = max(0, input.y);
        const int bottom = min(height, input.y + input.h);
        uint32_t bits;
        if (right <= left || bottom <= top) {
            continue;
        }
        bits = (uint32_t) ((UINT64_C(1) << ((right - 1) / CELL + 1)) - (UINT64_C(1) << (left / CELL)));
        for (row = top / CELL; row <= (bottom - 1) / CELL; ++row) {
            rows[row] |= bits;
        }
    }

    for (row = 0; row < height_cells; ++row) {
        Span next[GRID];
        unsigned next_count = 0;
        int col = 0;
        while (col < cols) {
            int left;
            unsigned index;
            unsigned j;
            if (!(rows[row] & (UINT32_C(1) << col))) {
                ++col;
                continue;
            }
            left = col++;
            while (col < cols && (rows[row] & (UINT32_C(1) << col))) {
                ++col;
            }

            index = patch_count;
            for (j = 0; j < previous_count; ++j) {
                if (previous[j].start == left && previous[j].end == col) {
                    index = previous[j].index;
                    break;
                }
            }
            if (index == patch_count) {
                if (patch_count >= max_patches) {
                    return -1;
                }
                patches[index] = (Rect){left * CELL, row * CELL, min(width, col * CELL) - left * CELL, 0};
                ++patch_count;
            }
            patches[index].h = min(height, (row + 1) * CELL) - patches[index].y;
            next[next_count++] = (Span){left, col, index};
        }
        for (i = 0; i < next_count; ++i) {
            previous[i] = next[i];
        }
        previous_count = next_count;
    }

    for (i = 0; i < patch_count; ++i) {
        pixel_area += patches[i].w * patches[i].h;
    }
    if (pixel_area * 100 > width * height * 44) {
        return -2;
    }

    for (i = 0; i < patch_count; ++i) {
        unsigned j;
        unsigned count = 0;
        uint16_t *bucket = indices + i * item_count;
        for (j = 0; j < item_count; ++j) {
            if (touches(items[j], patches[i])) {
                bucket[count++] = (uint16_t) j;
            }
        }
        counts[i] = count;
    }
    return (int) patch_count;
}
