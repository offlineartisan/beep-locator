/* SPDX-License-Identifier: Apache-2.0 */
#ifndef BEEP_LOCATOR_RATTLE_H
#define BEEP_LOCATOR_RATTLE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Full-spectrum Hilbert weight multiplier (`dsp.py:107-114` reference).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == n.
 */
void bl_hilbert_full_scale_base(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    double* out_r_ptr, size_t out_r_len,
    double* out_i_ptr, size_t out_i_len,
    size_t n);

/*
 * One-sided rfft Hilbert `-i` mask (`beep_locator_base` scalar reference).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m;
 * if even_n != 0 then m >= 2.
 */
void bl_hilbert_rfft_mask_base(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    double* hr_ptr, size_t hr_len,
    double* hi_ptr, size_t hi_len,
    size_t m, uint32_t even_n);

/*
 * One-sided rfft Hilbert `-i` mask (`beep_locator_opt` 4-lane AVX2 f64x4).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m;
 * if even_n != 0 then m >= 2.
 */
void bl_hilbert_rfft_mask_opt(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    double* hr_ptr, size_t hr_len,
    double* hi_ptr, size_t hi_len,
    size_t m, uint32_t even_n);

/*
 * Conjugate correlation spectrum multiply S[k] = X[k] * conj(T[k]) (`beep_locator_base`).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m.
 */
void bl_corr_conj_mul_base(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    const double* tr_ptr, size_t tr_len,
    const double* ti_ptr, size_t ti_len,
    double* sr_ptr, size_t sr_len,
    double* si_ptr, size_t si_len,
    size_t m);

/*
 * Conjugate correlation spectrum multiply S[k] = X[k] * conj(T[k]) (`beep_locator_opt` AVX2).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m.
 */
void bl_corr_conj_mul_opt(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    const double* tr_ptr, size_t tr_len,
    const double* ti_ptr, size_t ti_len,
    double* sr_ptr, size_t sr_len,
    double* si_ptr, size_t si_len,
    size_t m);

/*
 * Fused conjugate spectrum multiply + one-sided `-i` Hilbert mask (`beep_locator_opt` AVX2).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m;
 * if even_n != 0 then m >= 2.
 */
void bl_corr_fused_hilbert_opt(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    const double* tr_ptr, size_t tr_len,
    const double* ti_ptr, size_t ti_len,
    double* sr_ptr, size_t sr_len,
    double* si_ptr, size_t si_len,
    double* hr_ptr, size_t hr_len,
    double* hi_ptr, size_t hi_len,
    size_t m, uint32_t even_n);

/*
 * Real bandpass spectrum mask Y[k] = X[k] * mask[k] (`beep_locator_base` scalar reference).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m.
 */
void bl_bandpass_mask_base(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    const double* mask_ptr, size_t mask_len,
    double* yr_ptr, size_t yr_len,
    double* yi_ptr, size_t yi_len,
    size_t m);

/*
 * Fused real bandpass spectrum mask + one-sided `-i` Hilbert mask (`beep_locator_opt` AVX2).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == m;
 * if even_n != 0 then m >= 2.
 */
void bl_bandpass_hilbert_mask_opt(
    const double* xr_ptr, size_t xr_len,
    const double* xi_ptr, size_t xi_len,
    const double* mask_ptr, size_t mask_len,
    double* yr_ptr, size_t yr_len,
    double* yi_ptr, size_t yi_len,
    double* hr_ptr, size_t hr_len,
    double* hi_ptr, size_t hi_len,
    size_t m, uint32_t even_n);

/*
 * Complex magnitude sqrt(re^2 + im^2) (`beep_locator_base` scalar reference).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == n.
 */
void bl_complex_envelope_base(
    const double* re_ptr, size_t re_len,
    const double* im_ptr, size_t im_len,
    double* out_ptr, size_t out_len,
    size_t n);

/*
 * Complex magnitude sqrt(re^2 + im^2) (`beep_locator_opt` 4-lane AVX2 f64x4).
 * Preconditions: all slice pointers non-NULL, non-aliasing, lengths == n.
 */
void bl_complex_envelope_opt(
    const double* re_ptr, size_t re_len,
    const double* im_ptr, size_t im_len,
    double* out_ptr, size_t out_len,
    size_t n);

#ifdef __cplusplus
}
#endif

#endif /* BEEP_LOCATOR_RATTLE_H */
