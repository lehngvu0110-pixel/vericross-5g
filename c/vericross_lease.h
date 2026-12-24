/*
 * vericross_lease.h - Bo giam sat quyen di VeriCross cho vi dieu khien (C99, header-only).
 *
 * Cai dat dung ba quy tac da chung minh (docs/technical-note.md):
 *   1. Tinh han tu luc GUI yeu cau.
 *   2. Bu lech dong ho: bat dau x (1 + rho), ket thuc x (1 - rho); rho tinh bang ppm.
 *   3. Chi nhan ban tin dung so thu tu cua yeu cau dang mo; bo qua ban lap.
 *   Cua so an toan (dong ho cuc bo): [t_recv + (1+rho)S, t_req + (1-rho)E].
 *
 * Chi dung so nguyen (micro giay, int64_t), khong cap phat dong, khong phu thuoc thu vien.
 * Vi du tren ESP32: now_us = esp_timer_get_time().
 * Giay phep MIT.
 */
#ifndef VERICROSS_LEASE_H
#define VERICROSS_LEASE_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t rho_ppm;      /* do lech dong ho toi da, vi du 50000 = 5% */
    uint64_t seq;          /* so thu tu yeu cau dang mo; dat truoc khi dung neu thiet bi co the khoi dong lai */
    bool     open;         /* dang co yeu cau mo */
    bool     granted;      /* da nhan quyen cho yeu cau nay */
    int64_t  t_req_us;     /* luc gui yeu cau (dong ho cuc bo) */
    int64_t  t_recv_us;    /* luc nhan quyen (dong ho cuc bo) */
    int64_t  start_us;     /* S: tinh tu luc may chu cap */
    int64_t  end_us;       /* E: tinh tu luc may chu cap */
} vc_lease_t;

static inline void vc_init(vc_lease_t *m, uint32_t rho_ppm) {
    m->rho_ppm = rho_ppm < 1000000u ? rho_ppm : 999999u;
    m->seq = 0; m->open = false; m->granted = false;
    m->t_req_us = m->t_recv_us = m->start_us = m->end_us = 0;
}

/* Goi khi gui yeu cau. Tra ve so thu tu can gan vao ban tin. */
static inline uint64_t vc_request(vc_lease_t *m, int64_t now_us) {
    m->seq += 1u;
    m->open = true; m->granted = false;
    m->t_req_us = now_us;
    return m->seq;
}

/* Goi khi nhan ban tin cap quyen. Tra ve true neu chap nhan. */
static inline bool vc_on_grant(vc_lease_t *m, uint64_t seq, int64_t start_us, int64_t end_us, int64_t now_us) {
    if (!m->open || m->granted || seq != m->seq || end_us <= start_us || start_us < 0) return false;
    m->granted = true;
    m->t_recv_us = now_us;
    m->start_us = start_us; m->end_us = end_us;
    return true;
}

/* Cua so an toan theo dong ho cuc bo. Tra ve false neu khong co quyen hop le. */
static inline bool vc_window(const vc_lease_t *m, int64_t *lo_us, int64_t *hi_us) {
    if (!m->granted) return false;
    /* lam tron theo huong an toan: bat dau lam tron len, ket thuc lam tron xuong */
    int64_t lo = m->t_recv_us + m->start_us + (m->start_us * (int64_t)m->rho_ppm + 999999) / 1000000;
    int64_t hi = m->t_req_us + m->end_us - (m->end_us * (int64_t)m->rho_ppm + 999999) / 1000000;
    if (hi <= lo) return false;
    *lo_us = lo; *hi_us = hi;
    return true;
}

/* AGV du dinh o trong giao cat tu enter_us den exit_us (dong ho cuc bo). */
static inline bool vc_may_cross(const vc_lease_t *m, int64_t enter_us, int64_t exit_us) {
    int64_t lo, hi;
    return vc_window(m, &lo, &hi) && lo <= enter_us && enter_us <= exit_us && exit_us <= hi;
}

static inline void vc_revoke(vc_lease_t *m) { m->granted = false; }

#ifdef __cplusplus
}
#endif
#endif /* VERICROSS_LEASE_H */
