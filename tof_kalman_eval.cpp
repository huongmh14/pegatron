// Firmware danh gia Kalman tung frame (docs/PLAN_KALMAN_TOF.md buoc 4). Khong dung main.cpp.
// Moi frame in 1 dong CSV: t_ms,st,raw,status,sigma,signal,kf,P,K,v,gated,reset
// Lenh serial: q/Q = Q /2 *2 | r/R = R_min /2 *2 | g/G = gate -/+0.5 | n/N = n_reset -/+1 | p = in tham so
#include <stdio.h>

#include "pico/stdlib.h"
#include "tof_kalman.h"
#include "vl53l4cd.h"

static constexpr uint I2C_BAUDRATE = 100000;
// GP10, GP11 dieu khien solenoid. Giu LOW khi do.
static constexpr uint32_t SOLENOID_PINS = (1u << 10) | (1u << 11);

struct Station {
    const char *name;
    i2c_inst_t *bus;
    uint sda, scl, xshut;
    VL53L4CD tof;
    tof_kalman::Filter kf{};
    bool ok = false;

    Station(const char *name, i2c_inst_t *bus, uint sda, uint scl, uint xshut)
        : name(name), bus(bus), sda(sda), scl(scl), xshut(xshut), tof(bus) {}
};

static void start(Station &s) {
    // Reset cung XSHUT giong main.cpp tofInit(): keo 0V roi nha ve input + pull-up.
    gpio_init(s.xshut);
    gpio_put(s.xshut, 0);
    gpio_set_dir(s.xshut, GPIO_OUT);
    sleep_ms(10);
    gpio_set_dir(s.xshut, GPIO_IN);
    gpio_pull_up(s.xshut);
    sleep_ms(5);
    i2c_init(s.bus, I2C_BAUDRATE);
    gpio_set_function(s.sda, GPIO_FUNC_I2C);
    gpio_set_function(s.scl, GPIO_FUNC_I2C);
    gpio_pull_up(s.sda);
    gpio_pull_up(s.scl);
    s.ok = s.tof.init() && s.tof.startContinuous();
    printf("# %s %s stage=%s\n", s.name, s.ok ? "READY" : "INIT_FAIL", s.tof.initDiagnostic().stage);
}

static void poll(Station &s) {
    if (!s.ok || !s.tof.dataReady()) return;
    const uint16_t raw = s.tof.read();
    const auto &d = s.tof.ranging_data;
    const bool valid = d.range_status == 0 && raw > 0 && raw <= VL53L4CD::MAX_DISTANCE_MM;
    const double x = s.kf.step(raw, d.sigma_mm, valid);
    printf("%lu,%s,%u,%u,%u,%u,%.2f,%.3f,%.3f,%.2f,%u,%u\n",
           (unsigned long)to_ms_since_boot(get_absolute_time()), s.name, raw, d.range_status,
           d.sigma_mm, d.signal_kcps, x, s.kf.p, s.kf.k, s.kf.v, s.kf.gated, s.kf.reset);
}

static void printConfig(const tof_kalman::Config &c) {
    printf("# CFG Q=%.4f R_min=%.3f gate=%.1f n_reset=%u\n", c.q_mm2, c.r_min_mm2, c.gate, c.n_reset);
}

static void handleCommand(Station *const *stations, int n) {
    const int ch = getchar_timeout_us(0);
    if (ch == PICO_ERROR_TIMEOUT) return;
    tof_kalman::Config c = stations[0]->kf.cfg;
    switch (ch) {
    case 'q': c.q_mm2 /= 2; break;
    case 'Q': c.q_mm2 *= 2; break;
    case 'r': c.r_min_mm2 /= 2; break;
    case 'R': c.r_min_mm2 *= 2; break;
    case 'g': if (c.gate > 1.0) c.gate -= 0.5; break;
    case 'G': c.gate += 0.5; break;
    case 'n': if (c.n_reset > 1) --c.n_reset; break;
    case 'N': ++c.n_reset; break;
    case 'p': break;
    default: return;
    }
    for (int i = 0; i < n; ++i) stations[i]->kf.cfg = c;
    printConfig(c);
    for (int i = 0; i < n; ++i) {
        const auto &d = stations[i]->tof.initDiagnostic();
        printf("# %s %s stage=%s model=0x%04X boot=0x%02X i2c=%s rc=%d\n", stations[i]->name,
               stations[i]->ok ? "READY" : "INIT_FAIL", d.stage, (unsigned)d.model_id,
               (unsigned)d.boot_status, d.i2c_operation ? d.i2c_operation : "-", d.i2c_result);
    }
}

int main() {
    gpio_init_mask(SOLENOID_PINS);
    gpio_put_masked(SOLENOID_PINS, 0);
    gpio_set_dir_out_masked(SOLENOID_PINS);
    stdio_init_all();
    sleep_ms(2000);   // cho USB CDC len de khong mat dong header

    // Pin map theo main.cpp (test.cpp con dung GP2/3 cu cho T2 -> sai).
    static Station t1("T1", i2c0, 0, 1, 2);
    static Station t2("T2", i2c1, 6, 7, 8);
    Station *const stations[] = {&t1, &t2};
    for (Station *s : stations) start(*s);
    printConfig(t1.kf.cfg);
    printf("t_ms,st,raw,status,sigma,signal,kf,P,K,v,gated,reset\n");

    while (true) {
        for (Station *s : stations) poll(*s);
        handleCommand(stations, 2);
        sleep_ms(2);
    }
}
