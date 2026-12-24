/* Den giao cat dung ma cua ESP32 (vericross_client.h) chay tren may tinh, noi UDP toi may chu bien.
 * Nguoi bam nut xin qua `bat` giay, nghi `tat` giay, lap lai. In khoang den xanh theo CLOCK_MONOTONIC de trong tai cham.
 *
 *   gcc -std=gnu99 -O2 -o host_lamp c/host_lamp.c -lm
 *   ./host_lamp L 127.0.0.1 9700 30 [khoa] [lech_dong_ho] [bat] [tat] [giay_can_de_ra]
 */
#include <arpa/inet.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "vericross_client.h"

static int fd;
static double mono(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
static void tx(void *ctx, const uint8_t *b, size_t n) { (void)ctx; if (send(fd, b, n, 0) < 0) { /* mat mang: coi nhu mat goi */ } }

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "dung: host_lamp ID IP CONG GIAY [KHOA] [LECH] [BAT] [TAT] [RA]\n"); return 2; }
    double drift = argc > 6 ? atof(argv[6]) : 0, on = argc > 7 ? atof(argv[7]) : 1e9, off = argc > 8 ? atof(argv[8]) : 0;
    double t0 = mono(), t = t0, end = t0 + atof(argv[4]), since = 0;
    struct sockaddr_in to = {.sin_family = AF_INET, .sin_port = htons((uint16_t)atoi(argv[3]))};
    struct timespec wall; vc_lamp_t l; uint8_t buf[512]; vc_lamp_state_t s = VC_LAMP_LOST;
    inet_pton(AF_INET, argv[2], &to.sin_addr);
    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (connect(fd, (struct sockaddr *)&to, sizeof to)) { perror("connect"); return 1; }
    fcntl(fd, F_SETFL, O_NONBLOCK);
    clock_gettime(CLOCK_REALTIME, &wall);
    vc_lamp_init(&l, argv[1], argc > 9 ? atof(argv[9]) : 3.5, 0.05, (uint64_t)wall.tv_sec * 1000);
    if (argc > 5 && argv[5][0]) { l.key = (const uint8_t *)argv[5]; l.klen = strlen(argv[5]); }
    l.send = tx;
    setvbuf(stdout, NULL, _IOLBF, 0);
    while (t < end) {
        ssize_t n; int64_t us; vc_lamp_state_t s2;
        t = mono(); us = (int64_t)((t - t0) * (1 + drift) * 1e6);
        while ((n = recv(fd, buf, sizeof buf, 0)) > 0) vc_lamp_receive(&l, buf, (size_t)n, us);
        s2 = vc_lamp_step(&l, us, fmod(t - t0, on + off) < on);
        if (s2 == VC_LAMP_GO && s != VC_LAMP_GO) since = t;
        if (s2 != VC_LAMP_GO && s == VC_LAMP_GO) printf("GO %s %.4f %.4f\n", argv[1], since, t);
        s = s2;
        usleep(2000);
    }
    if (s == VC_LAMP_GO) printf("GO %s %.4f %.4f\n", argv[1], since, t);
    printf("END %s asks %llu bad_sig %u state %d\n", argv[1], (unsigned long long)l.n, l.bad_sig, s);
    return 0;
}
