#include <immintrin.h>
#include <stdint.h>

static __m256i blend_pair(__m256i color, __m256i pixels, __m256i alpha)
{
    const __m256i inverse = _mm256_sub_epi16(_mm256_set1_epi16(255), alpha);
    const __m256i foreground = _mm256_srli_epi16(_mm256_mullo_epi16(color, alpha), 8);
    const __m256i background = _mm256_srli_epi16(_mm256_mullo_epi16(pixels, inverse), 8);
    return _mm256_add_epi16(foreground, background);
}

__declspec(dllexport) void axeman_shade(uint8_t *dest, const uint8_t *mask, unsigned count)
{
    const __m256i zero = _mm256_setzero_si256();
    const __m256i rgb = _mm256_set1_epi32(0x00ffffff);
    const __m256i full = _mm256_set1_epi32(255);
    const __m256i select_alpha = _mm256_setr_epi8(
        3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15,
        3, 3, 3, 3, 7, 7, 7, 7, 11, 11, 11, 11, 15, 15, 15, 15
    );
    unsigned i;

    for (i = 0; i + 8 <= count; i += 8) {
        const __m256i src = _mm256_loadu_si256((const __m256i *)(mask + i * 4));
        const __m256i dst = _mm256_loadu_si256((const __m256i *)(dest + i * 4));
        const __m256i alpha32 = _mm256_srli_epi32(src, 24);
        const __m256i original = _mm256_cmpeq_epi32(alpha32, zero);
        if (_mm256_movemask_epi8(original) == -1) {
            continue;
        }

        const __m256i alpha8 = _mm256_shuffle_epi8(src, select_alpha);
        const __m256i low = blend_pair(
            _mm256_unpacklo_epi8(src, zero), _mm256_unpacklo_epi8(dst, zero), _mm256_unpacklo_epi8(alpha8, zero)
        );
        const __m256i high = blend_pair(
            _mm256_unpackhi_epi8(src, zero), _mm256_unpackhi_epi8(dst, zero), _mm256_unpackhi_epi8(alpha8, zero)
        );
        const __m256i opaque = _mm256_cmpeq_epi32(alpha32, full);
        const __m256i blend = _mm256_packus_epi16(low, high);
        __m256i output = _mm256_blendv_epi8(blend, src, opaque);
        output = _mm256_blendv_epi8(output, dst, original);
        output = _mm256_or_si256(_mm256_and_si256(output, rgb), _mm256_andnot_si256(rgb, dst));
        _mm256_storeu_si256((__m256i *)(dest + i * 4), output);
    }

    for (; i < count; ++i) {
        const unsigned alpha = mask[4 * i + 3];
        unsigned channel;
        for (channel = 0; channel < 3; ++channel) {
            const unsigned offset = 4 * i + channel;
            if (alpha == 255) {
                dest[offset] = mask[offset];
            } else if (alpha) {
                dest[offset] = (uint8_t)(((mask[offset] * alpha) >> 8) + ((dest[offset] * (255 - alpha)) >> 8));
            }
        }
    }
}
