#include <emmintrin.h>
#include <stdint.h>

static __m128i blend_pair(__m128i color, __m128i pixels, __m128i alpha)
{
    const __m128i inverse = _mm_sub_epi16(_mm_set1_epi16(255), alpha);
    const __m128i foreground = _mm_srli_epi16(_mm_mullo_epi16(color, alpha), 8);
    const __m128i background = _mm_srli_epi16(_mm_mullo_epi16(pixels, inverse), 8);
    return _mm_add_epi16(foreground, background);
}

__declspec(dllexport) void axeman_shade(uint8_t *dest, const uint8_t *mask, unsigned count)
{
    const __m128i zero = _mm_setzero_si128();
    const __m128i rgb = _mm_set1_epi32(0x00ffffff);
    const __m128i full = _mm_set1_epi32(255);
    unsigned i;

    /* The caller requires a BGRA mask and a contiguous BGRX target. */
    for (i = 0; i < count; i += 4) {
        const __m128i src = _mm_loadu_si128((const __m128i *)(mask + i * 4));
        const __m128i dst = _mm_loadu_si128((const __m128i *)(dest + i * 4));
        const __m128i alpha32 = _mm_srli_epi32(src, 24);
        if (_mm_movemask_epi8(_mm_cmpeq_epi32(alpha32, zero)) == 0xffff) {
            continue;
        }

        /* SDL's alpha blit truncates each product separately. */
        const __m128i pairs = _mm_or_si128(alpha32, _mm_slli_epi32(alpha32, 8));
        const __m128i alpha8 = _mm_or_si128(pairs, _mm_slli_epi32(pairs, 16));
        const __m128i low = blend_pair(_mm_unpacklo_epi8(src, zero), _mm_unpacklo_epi8(dst, zero), _mm_unpacklo_epi8(alpha8, zero));
        const __m128i high = blend_pair(_mm_unpackhi_epi8(src, zero), _mm_unpackhi_epi8(dst, zero), _mm_unpackhi_epi8(alpha8, zero));
        const __m128i original = _mm_cmpeq_epi32(alpha32, zero);
        const __m128i opaque = _mm_cmpeq_epi32(alpha32, full);
        const __m128i blend = _mm_packus_epi16(low, high);
        __m128i output = _mm_or_si128(_mm_and_si128(dst, original),
                                     _mm_or_si128(_mm_and_si128(src, opaque),
                                                  _mm_andnot_si128(_mm_or_si128(original, opaque), blend)));
        output = _mm_or_si128(_mm_and_si128(output, rgb), _mm_andnot_si128(rgb, dst));
        _mm_storeu_si128((__m128i *)(dest + i * 4), output);
    }
}
