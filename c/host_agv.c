/* Mot AGV chay dung ma dieu khien cua ESP32 (vericross_client.h) tren may tinh, noi UDP toi may chu bien.
 * Chi co dong co la mo phong. In khoang chiem giao cat theo CLOCK_MONOTONIC de trong tai cham.
 *
 *   gcc -std=gnu99 -O2 -o host_agv c/host_agv.c -lm
 *   ./host_agv A 127.0.0.1 9700 30 [khoa] [lech_dong_ho] [giay_chet_may_o_vong_2]
 */
#include <arpa/inet.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "vericross_client.h"

static int fd;
static volatile sig_atomic_t button;                 /* kill -USR1: thay cho nut "da kiem tra, xe o ngoai giao cat" */
static void press(int s) { (void)s; button = 1; }
static double mono(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
static void tx(void *ctx, const uint8_t *b, size_t n) { (void)ctx; if (send(fd, b, n, 0) < 0) { /* mat mang: coi nhu mat goi */ } }

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "dung: host_agv ID IP CONG GIAY [KHOA] [LECH] [CHET_MAY]\n"); return 2; }
    vc_cfg_t c = {.v = 1.0, .a = 1.0, .t_react = 0.05, .margin = 0.05, .s_req = 2.0, .l_cross = 1.0, .line = 2.5, .lap = 5.0,
                  .rtt_budget = 0.3, .retry = 0.6, .rho = 0.05};
    double drift = argc > 6 ? atof(argv[6]) : 0, dead = argc > 7 ? atof(argv[7]) : 0, dead_until = 0;
    struct sockaddr_in to = {.sin_family = AF_INET, .sin_port = htons((uint16_t)atoi(argv[3]))};
    struct timespec wall; vc_agv_t m; uint8_t buf[512];
    double t0 = mono(), t = t0, pos = 0, v = 0, in = 0, end = t0 + atof(argv[4]);
    inet_pton(AF_INET, argv[2], &to.sin_addr);
    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (connect(fd, (struct sockaddr *)&to, sizeof to)) { perror("connect"); return 1; }
    fcntl(fd, F_SETFL, O_NONBLOCK);
    clock_gettime(CLOCK_REALTIME, &wall);
    vc_agv_init(&m, &c, argv[1], (uint64_t)wall.tv_nsec << 16 | (uint64_t)getpid(), (uint64_t)wall.tv_sec * 1000 + wall.tv_nsec / 1000000);
    if (argc > 5 && argv[5][0]) { m.key = (const uint8_t *)argv[5]; m.klen = strlen(argv[5]); }
    m.send = tx;
    signal(SIGUSR1, press);
    setvbuf(stdout, NULL, _IOLBF, 0);
    while (t < end) {
        double now = mono(), dt = now - t, cmd; ssize_t n;
        int64_t us = (int64_t)((now - t0) * (1 + drift) * 1e6);                 /* dong ho cuc bo cua xe, co the chay sai */
        t = now;
        while ((n = recv(fd, buf, sizeof buf, 0)) > 0) vc_agv_receive(&m, buf, (size_t)n, us);
        if (button) { button = 0; vc_clear(&m); }
        cmd = vc_agv_step(&m, us, pos, v);
        { double line = c.line + m.laps * c.lap;
          if (dead > 0 && m.laps == 1 && pos > line + 0.3 && !dead_until) dead_until = now + dead;
          if (now < dead_until) v = cmd = 0; }
        v += fmax(-c.a * dt, fmin(c.a * dt, cmd - v));
        { double p2 = pos + v * dt, k = floor((pos - c.line) / c.lap) * c.lap + c.line;
          double e = pos < c.line ? c.line : k + c.lap;                          /* vach ke tiep phia truoc */
          if (pos < e && p2 >= e) in = now;
          if (pos >= c.line && pos < k + c.l_cross && p2 >= k + c.l_cross) printf("OCC %s %.4f %.4f\n", argv[1], in, now);
          pos = p2; }
        usleep(2000);
    }
    { double k = floor((pos - c.line) / c.lap) * c.lap + c.line;
      if (pos >= c.line && pos < k + c.l_cross) printf("OCC %s %.4f %.4f\n", argv[1], in, t); }
    printf("END %s laps %u stops %u overruns %u bad_sig %u hold %d state %d\n", argv[1], m.laps, m.stops, m.overruns, m.bad_sig, m.hold, m.state);
    return 0;
}
