/*
 * vericross_client.h - Phan AGV cua giao thuc VeriCross: ban tin, chu ky HMAC, giam sat dong ho, bo dieu khien xe.
 *
 * C99, header-only, khong cap phat dong, khong goi he dieu hanh: cung mot ma chay tren ESP32 (firmware/esp32_agv)
 * va tren may tinh (c/host_agv.c, dung de thu lien thong voi may chu bien viet bang Python).
 * Ung dung chi can cung cap: ham gui goi, dong ho don dieu (micro giay), quang duong da di (m), toc do hien tai.
 * Giay phep MIT.
 */
#ifndef VERICROSS_CLIENT_H
#define VERICROSS_CLIENT_H

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vericross_lease.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ------------------------------------------------------------------ SHA-256 va HMAC (FIPS 180-4, RFC 2104) */
typedef struct { uint32_t h[8]; uint8_t b[64]; uint64_t n; } vc_sha_t;

static inline uint32_t vc_ror(uint32_t x, int k) { return (x >> k) | (x << (32 - k)); }

static inline void vc_sha_block(vc_sha_t *s, const uint8_t *p) {
    static const uint32_t K[64] = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
        0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
        0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
        0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    uint32_t w[64], v[8];
    int i;
    for (i = 0; i < 16; i++) w[i] = (uint32_t)p[4*i] << 24 | (uint32_t)p[4*i+1] << 16 | (uint32_t)p[4*i+2] << 8 | p[4*i+3];
    for (; i < 64; i++) w[i] = w[i-16] + w[i-7] + (vc_ror(w[i-15], 7) ^ vc_ror(w[i-15], 18) ^ (w[i-15] >> 3))
                                               + (vc_ror(w[i-2], 17) ^ vc_ror(w[i-2], 19) ^ (w[i-2] >> 10));
    memcpy(v, s->h, sizeof v);
    for (i = 0; i < 64; i++) {
        uint32_t a = v[7] + (vc_ror(v[4], 6) ^ vc_ror(v[4], 11) ^ vc_ror(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
        uint32_t b = (vc_ror(v[0], 2) ^ vc_ror(v[0], 13) ^ vc_ror(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof v[0]);
        v[4] += a; v[0] = a + b;
    }
    for (i = 0; i < 8; i++) s->h[i] += v[i];
}

static inline void vc_sha_init(vc_sha_t *s) {
    static const uint32_t H[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    memcpy(s->h, H, sizeof H); s->n = 0;
}

static inline void vc_sha_add(vc_sha_t *s, const uint8_t *p, size_t n) {
    while (n--) { s->b[s->n++ % 64] = *p++; if (s->n % 64 == 0) vc_sha_block(s, s->b); }
}

static inline void vc_sha_end(vc_sha_t *s, uint8_t out[32]) {
    uint64_t bits = s->n * 8; uint8_t c = 0x80; int i;
    vc_sha_add(s, &c, 1); c = 0;
    while (s->n % 64 != 56) vc_sha_add(s, &c, 1);
    for (i = 7; i >= 0; i--) { c = (uint8_t)(bits >> (8 * i)); vc_sha_add(s, &c, 1); }
    for (i = 0; i < 32; i++) out[i] = (uint8_t)(s->h[i / 4] >> (24 - 8 * (i % 4)));
}

static inline void vc_hmac(const uint8_t *key, size_t klen, const uint8_t *msg, size_t n, uint8_t out[32]) {
    uint8_t k[64] = {0}, pad[64]; vc_sha_t s; int i;
    if (klen > 64) { vc_sha_init(&s); vc_sha_add(&s, key, klen); vc_sha_end(&s, k); } else memcpy(k, key, klen);
    for (i = 0; i < 64; i++) pad[i] = k[i] ^ 0x36;
    vc_sha_init(&s); vc_sha_add(&s, pad, 64); vc_sha_add(&s, msg, n); vc_sha_end(&s, out);
    for (i = 0; i < 64; i++) pad[i] = k[i] ^ 0x5c;
    vc_sha_init(&s); vc_sha_add(&s, pad, 64); vc_sha_add(&s, out, 32); vc_sha_end(&s, out);
}

/* --------------------------------------------------------------------------------- xe */
#define VC_TAG 16

typedef enum { VC_RUN, VC_BRAKE, VC_STOP, VC_CROSS } vc_state_t;

typedef struct {
    double v, a;            /* toc do chay (m/s), gia toc va phanh (m/s2) */
    double t_react;         /* tre phan ung cua mach dieu khien (s) */
    double margin;          /* sai so dung va do vi tri (m) */
    double s_req;           /* gui yeu cau khi con cach vach chung nay (m) */
    double l_cross;         /* do dai giao cat CONG chieu dai xe (m) */
    double line;            /* vi tri vach dung dau tien tren quang duong (m) */
    double lap;             /* chieu dai mot vong (m) */
    double rtt_budget, retry;
    double rho;             /* can lech dong ho, vi du 0.05 */
} vc_cfg_t;

typedef struct {
    vc_cfg_t c;
    char id[16];
    uint64_t sid;                                   /* moi lan khoi dong mot so ngau nhien */
    const uint8_t *key; size_t klen;                /* NULL: khong ky */
    void (*send)(void *ctx, const uint8_t *buf, size_t n);
    void *ctx;
    vc_lease_t lease;
    vc_state_t state;
    bool requested, hold;                           /* hold: dong ho da bi chung minh la lech qua muc cho phep */
    int64_t t_last_req, t_last_out, t_last_sync, t_sync, now;
    uint64_t out_seq, k;                            /* out_seq != 0: con phai bao da ra */
    double q0, r0, T0, lo, hi; uint32_t boot; bool have0;
    uint32_t laps, stops, overruns, bad_sig;
} vc_agv_t;

static inline void vc_tx(const uint8_t *key, size_t klen, void (*send)(void *, const uint8_t *, size_t), void *ctx, const char *json, int n) {
    uint8_t buf[256], mac[32];
    if (n <= 0 || n > (int)sizeof buf - VC_TAG) return;
    if (!key) { send(ctx, (const uint8_t *)json, (size_t)n); return; }
    vc_hmac(key, klen, (const uint8_t *)json, (size_t)n, mac);
    memcpy(buf, mac, VC_TAG); memcpy(buf + VC_TAG, json, (size_t)n);
    send(ctx, buf, (size_t)n + VC_TAG);
}

static inline void vc_send(vc_agv_t *m, const char *json, int n) { vc_tx(m->key, m->klen, m->send, m->ctx, json, n); }

/* Kiem chu ky (neu co khoa) roi chep noi dung thanh chuoi. Tra ve false: goi gia, goi hong hoac qua dai. */
static inline bool vc_open(const uint8_t *key, size_t klen, const uint8_t *buf, size_t n, char *s, size_t cap, uint32_t *bad_sig) {
    uint8_t mac[32], d = 0; size_t i;
    if (key) {
        if (n <= VC_TAG) { (*bad_sig)++; return false; }
        vc_hmac(key, klen, buf + VC_TAG, n - VC_TAG, mac);
        for (i = 0; i < VC_TAG; i++) d |= mac[i] ^ buf[i];                /* so sanh thoi gian hang */
        if (d) { (*bad_sig)++; return false; }
        buf += VC_TAG; n -= VC_TAG;
    }
    if (n >= cap) return false;
    memcpy(s, buf, n); s[n] = 0;
    return true;
}

/* seq_base phai lon hon moi so da dung truoc khi khoi dong lai: gio may (ms), hoac (so lan khoi dong luu trong flash) << 20 */
static inline void vc_agv_init(vc_agv_t *m, const vc_cfg_t *c, const char *id, uint64_t sid, uint64_t seq_base) {
    memset(m, 0, sizeof *m);
    m->c = *c; m->sid = sid; m->hi = 1e9;
    snprintf(m->id, sizeof m->id, "%s", id);
    vc_init(&m->lease, (uint32_t)(c->rho * 1e6));
    m->lease.seq = m->k = seq_base;
    m->t_last_req = m->t_last_out = m->t_last_sync = INT64_MIN / 2;
}

static inline double vc_start_time(const vc_cfg_t *c) {    /* tu dung yen tai vach den khi duoi xe ra khoi giao cat */
    double d = c->l_cross + c->margin, ramp = c->v * c->v / (2 * c->a);
    return c->t_react + (d <= ramp ? sqrt(2 * d / c->a) : c->v / c->a + (d - ramp) / c->v);
}

static inline void vc_req(vc_agv_t *m, int64_t now, double eta, double need) {
    char s[200];
    uint64_t q = vc_request(&m->lease, now);
    m->t_last_req = now; m->out_seq = 0;            /* yeu cau moi cung co nghia la xe dang o ngoai */
    vc_send(m, s, snprintf(s, sizeof s, "{\"t\":\"req\",\"agv\":\"%s\",\"seq\":%llu,\"sid\":%llu,\"eta\":%.3f,\"need\":%.3f}",
                           m->id, (unsigned long long)q, (unsigned long long)m->sid, eta, need));
}

/* Nguoi dung tai cho da kiem tra xe nam ngoai giao cat (vi du nhan nut tren xe sau khi khoi dong lai). */
static inline void vc_clear(vc_agv_t *m) {
    char s[64];
    vc_send(m, s, snprintf(s, sizeof s, "{\"t\":\"clear\",\"agv\":\"%s\"}", m->id));
}

static inline const char *vc_field(const char *s, const char *key) {
    const char *p = strstr(s, key);
    if (!p) return NULL;
    p += strlen(key);
    while (*p == ' ' || *p == ':') p++;
    return *p ? p : NULL;
}

static inline void vc_guard(vc_agv_t *m, double q, double r, double T, uint32_t boot) {
    if (!m->have0 || boot != m->boot || T < m->T0) { m->q0 = q; m->r0 = r; m->T0 = T; m->boot = boot; m->have0 = true; return; }
    if (T - m->T0 < 5.0) return;
    { double lo = (q - m->r0) / (T - m->T0), hi = (r - m->q0) / (T - m->T0);
      if (lo > m->lo) m->lo = lo;
      if (hi < m->hi) m->hi = hi; }
    if (m->lo > 1 + m->c.rho || m->hi < 1 - m->c.rho) m->hold = true;     /* gia dinh dong ho sai, co bang chung: khong di nua */
}

/* Goi khi nhan mot goi UDP. */
static inline void vc_agv_receive(vc_agv_t *m, const uint8_t *buf, size_t n, int64_t now) {
    char s[256], me[24]; const char *t, *a, *p;
    if (!vc_open(m->key, m->klen, buf, n, s, sizeof s, &m->bad_sig)) return;
    t = vc_field(s, "\"t\""); a = vc_field(s, "\"agv\"");
    snprintf(me, sizeof me, "\"%s\"", m->id);
    if (!t || !a || strncmp(a, me, strlen(me))) return;
    if (!strncmp(t, "\"grant\"", 7)) {
        const char *S = vc_field(s, "\"S\""), *E = vc_field(s, "\"E\""), *T = vc_field(s, "\"T\""), *B = vc_field(s, "\"B\"");
        if (!(p = vc_field(s, "\"seq\"")) || !S || !E) return;
        { double ds = strtod(S, NULL), de = strtod(E, NULL);
          if (!(ds >= 0 && de > ds && de < 3600)) return;                  /* loai ca NaN */
          if (vc_on_grant(&m->lease, strtoull(p, NULL, 10), (int64_t)ceil(ds * 1e6), (int64_t)floor(de * 1e6), now) && T)
              vc_guard(m, m->lease.t_req_us * 1e-6, now * 1e-6, strtod(T, NULL), B ? (uint32_t)strtoul(B, NULL, 10) : 0); }
    } else if (!strncmp(t, "\"synr\"", 6)) {
        const char *T = vc_field(s, "\"T\""), *B = vc_field(s, "\"B\"");
        if ((p = vc_field(s, "\"k\"")) && T && strtoull(p, NULL, 10) == m->k)
            vc_guard(m, m->t_sync * 1e-6, now * 1e-6, strtod(T, NULL), B ? (uint32_t)strtoul(B, NULL, 10) : 0);
    } else if (!strncmp(t, "\"outk\"", 6)) {
        if ((p = vc_field(s, "\"seq\"")) && strtoull(p, NULL, 10) >= m->out_seq) m->out_seq = 0;
    }
}

/* Goi deu dan (khuyen nghi moi 5 den 10 ms). pos: quang duong da di (m), v_now: toc do do duoc (m/s).
 * Tra ve toc do dat cho dong co. Xe chi co the vao giao cat khi dang o trang thai VC_CROSS. */
static inline double vc_agv_step(vc_agv_t *m, int64_t now, double pos, double v_now) {
    const vc_cfg_t *c = &m->c;
    double d = c->line + m->laps * c->lap - pos;                           /* con cach vach dung */
    double s_dec = c->v * c->v / (2 * c->a) + c->v * c->t_react + c->margin;
    char s[160];
    m->now = now;
    if (now - m->t_last_sync > 1000000) {                                  /* moi giay mot ban tin dong bo de canh dong ho */
        m->t_last_sync = m->t_sync = now; m->k++;
        vc_send(m, s, snprintf(s, sizeof s, "{\"t\":\"sync\",\"agv\":\"%s\",\"k\":%llu}", m->id, (unsigned long long)m->k));
    }
    if (m->out_seq && now - m->t_last_out > (int64_t)(c->retry * 1e6)) {   /* bao da ra, lap lai toi khi co xac nhan */
        m->t_last_out = now;
        vc_send(m, s, snprintf(s, sizeof s, "{\"t\":\"out\",\"agv\":\"%s\",\"sid\":%llu,\"seq\":%llu}", m->id,
                               (unsigned long long)m->sid, (unsigned long long)m->out_seq));
    }
    switch (m->state) {
    case VC_RUN:
        if (!m->requested && d <= c->s_req) { m->requested = true; vc_req(m, now, d / c->v, c->l_cross / c->v); }
        if (d > s_dec) return c->v;
        if (!m->hold && vc_may_cross(&m->lease, now + (int64_t)(d / c->v * 1e6), now + (int64_t)((d + c->l_cross) / c->v * 1e6))) {
            m->state = VC_CROSS; return c->v;
        }
        m->state = VC_BRAKE; m->stops++;
        return 0;
    case VC_BRAKE:
        if (v_now < 0.01) m->state = VC_STOP;
        return 0;
    case VC_STOP: {
        double need = vc_start_time(c);
        int64_t lo, hi, out = now + (int64_t)(need * 1e6);
        bool w = vc_window(&m->lease, &lo, &hi);
        if (m->hold) return 0;
        if (w && lo <= now && out <= hi) { m->state = VC_CROSS; return c->v; }
        if (w && now < lo && lo + (int64_t)(need * 1e6) <= hi) return 0;   /* cua so chua mo: cho */
        if (now - m->t_last_req > (int64_t)(c->retry * 1e6) || (w && out > hi)) vc_req(m, now, c->rtt_budget, need);
        return 0; }
    case VC_CROSS: {
        int64_t lo, hi;
        if (vc_window(&m->lease, &lo, &hi) && now > hi) { m->overruns++; vc_revoke(&m->lease); }   /* cham hon du tinh: ghi nhan */
        if (d > -c->l_cross) return c->v;
        vc_revoke(&m->lease);
        m->out_seq = m->lease.seq; m->t_last_out = INT64_MIN / 2;
        m->requested = false; m->laps++; m->state = VC_RUN;
        return c->v; }
    }
    return 0;
}

/* --------------------------------------------------------------------------------- den giao cat cho xe nang
 * Den cung la mot khach cua giao thuc (src/vericross/lamp.py, Menh de 11): mac dinh do; chi xanh khi dang giu loi hua con han
 * "trong D giay toi khong AGV nao duoc vao", dem tu luc GUI cau hoi, bu lech dong ho, tru thoi gian mot xe vua qua vach kip ra. */
typedef enum { VC_LAMP_STOP, VC_LAMP_GO, VC_LAMP_LOST } vc_lamp_state_t;

typedef struct {
    char id[16];
    const uint8_t *key; size_t klen;
    void (*send)(void *ctx, const uint8_t *buf, size_t n);
    void *ctx;
    double clear, rho;                               /* giay de xe ra khoi giao cat tu vach; can lech dong ho */
    int64_t poll_us, lost_us, t_ask, until, heard, sent[16];
    uint64_t n, last;
    uint32_t bad_sig;
} vc_lamp_t;

/* seq_base: phai lon hon moi so da dung truoc khi khoi dong lai (nhu vc_agv_init) */
static inline void vc_lamp_init(vc_lamp_t *l, const char *id, double clear, double rho, uint64_t seq_base) {
    memset(l, 0, sizeof *l);
    snprintf(l->id, sizeof l->id, "%s", id);
    l->clear = clear; l->rho = rho; l->poll_us = 250000; l->lost_us = 2000000; l->n = l->last = seq_base;
    l->t_ask = l->until = l->heard = INT64_MIN / 2;
}

static inline void vc_lamp_receive(vc_lamp_t *l, const uint8_t *buf, size_t n, int64_t now) {
    char s[256], me[24]; const char *t, *a, *p, *d; uint64_t k; double D;
    if (!vc_open(l->key, l->klen, buf, n, s, sizeof s, &l->bad_sig)) return;
    t = vc_field(s, "\"t\""); a = vc_field(s, "\"id\""); p = vc_field(s, "\"n\""); d = vc_field(s, "\"D\"");
    snprintf(me, sizeof me, "\"%s\"", l->id);
    if (!t || !a || !p || !d || strncmp(t, "\"lampk\"", 7) || strncmp(a, me, strlen(me))) return;
    k = strtoull(p, NULL, 10); D = strtod(d, NULL);
    if (k <= l->last || k > l->n || l->n - k >= 16 || !(D >= 0 && D < 3600)) return;      /* cu, la, hoac NaN */
    l->last = k; l->heard = now;
    l->until = l->sent[k % 16] + (int64_t)floor((1 - l->rho) * (D - l->clear) * 1e6);
}

/* Goi deu dan (moi 5 den 50 ms). call: co nguoi bam nut xin qua. */
static inline vc_lamp_state_t vc_lamp_step(vc_lamp_t *l, int64_t now, bool call) {
    char s[96];
    if (now - l->t_ask >= l->poll_us) {
        l->t_ask = now; l->n++; l->sent[l->n % 16] = now;
        vc_tx(l->key, l->klen, l->send, l->ctx, s,
              snprintf(s, sizeof s, "{\"t\":\"lamp\",\"id\":\"%s\",\"n\":%llu,\"call\":%d}", l->id, (unsigned long long)l->n, call));
    }
    return now < l->until ? VC_LAMP_GO : now - l->heard > l->lost_us ? VC_LAMP_LOST : VC_LAMP_STOP;
}

#ifdef __cplusplus
}
#endif
#endif /* VERICROSS_CLIENT_H */
