/* Kiem thu ngau nhien: moi lan vc_may_cross tra ve true, khoang AGV chiem giao cat (theo thoi gian THAT)
 * phai nam tron trong cua so that [issue + S, issue + E] ma may chu da danh cho no. */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "vericross_lease.h"

static uint64_t s = 88172645463325252ull;
static double rnd(void) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (s >> 11) * (1.0 / 9007199254740992.0); }

int main(void) {
    const uint32_t rho_ppm = 50000;             /* 5% */
    long trials = 2000000, crossed = 0, bad = 0, replay_rejected = 0, naive_bad = 0;
    for (long i = 0; i < trials; i++) {
        double r = 1.0 + (2 * rnd() - 1) * rho_ppm / 1e6;     /* nhip dong ho AGV so voi thoi gian that */
        double t0 = rnd() * 100.0;                              /* luc gui (thoi gian that, giay) */
        double du = rnd() * 0.5, dd = rnd() * 0.5;              /* tre len / xuong toi 500 ms */
        double issue = t0 + du, recv = issue + dd;
        double S = rnd() * 2.0, E = S + 0.1 + rnd() * 6.0;      /* cua so may chu, giay */
        double enter = recv + rnd() * 7.0, dur = 0.1 + rnd() * 5.0; /* du dinh cua AGV (thoi gian that) */
        double off = rnd() * 1000.0;                            /* goc dong ho cuc bo tuy y */
        #define LOC(t) ((int64_t) llround((off + (t) * r) * 1e6))
        vc_lease_t m; vc_init(&m, rho_ppm);
        uint64_t q = vc_request(&m, LOC(t0));
        if (vc_on_grant(&m, q - 1, 0, 1000000, LOC(recv))) bad++;      /* ban tin cu phai bi tu choi */
        else replay_rejected++;
        if (!vc_on_grant(&m, q, (int64_t) llround(S * 1e6), (int64_t) llround(E * 1e6), LOC(recv))) { bad++; continue; }
        if (vc_on_grant(&m, q, 0, 9000000, LOC(recv))) bad++;          /* ban lap phai bi tu choi */
        /* doi chung: cung du lieu nhung KHONG bu lech dong ho -> phai co vi pham (chung to phep thu nhay) */
        { int64_t nlo = LOC(recv) + (int64_t) llround(S * 1e6), nhi = LOC(t0) + (int64_t) llround(E * 1e6);
          if (nlo <= LOC(enter) && LOC(enter + dur) <= nhi && (enter < issue + S - 1e-6 || enter + dur > issue + E + 1e-6)) naive_bad++; }
        if (vc_may_cross(&m, LOC(enter), LOC(enter + dur))) {
            crossed++;
            if (enter < issue + S - 1e-6 || enter + dur > issue + E + 1e-6) {
                bad++;
                if (bad < 5) printf("VI PHAM: enter %.6f dur %.6f window [%.6f, %.6f] r=%.5f\n", enter, dur, issue + S, issue + E, r);
            }
        }
    }
    printf("%ld lan thu, %ld lan cho di, %ld ban tin cu bi tu choi, %ld vi pham\n", trials, crossed, replay_rejected, bad);
    printf("doi chung khong bu lech dong ho: %ld vi pham (phai > 0)\n", naive_bad);
    return bad != 0 || naive_bad == 0;
}
