/* Lop porting I2C cua ST VL53L4CD ULD cho Pico SDK. Thanh ghi 16-bit, du lieu big-endian. */
#include "platform.h"
#include "pico/stdlib.h"

#define I2C_TIMEOUT_US 15000u

static uint8_t fail(Dev_t dev, const char *op, uint16_t reg, int rc) {
    if (!dev->err_op) {
        dev->err_op = op;
        dev->err_reg = reg;
        dev->err_rc = rc;
    }
    return 255; /* VL53L4CD_ERROR_TIMEOUT */
}

static uint8_t rd(Dev_t dev, uint16_t reg, uint8_t *data, unsigned n) {
    const uint8_t a[2] = {(uint8_t)(reg >> 8), (uint8_t)reg};
    int rc = i2c_write_timeout_us(dev->i2c, dev->address, a, 2, true, I2C_TIMEOUT_US);
    if (rc != 2) return fail(dev, "SELECT_REG", reg, rc);
    rc = i2c_read_timeout_us(dev->i2c, dev->address, data, n, false, I2C_TIMEOUT_US);
    return rc == (int)n ? 0 : fail(dev, "READ", reg, rc);
}

static uint8_t wr(Dev_t dev, uint16_t reg, uint32_t value, unsigned n) {
    uint8_t b[6] = {(uint8_t)(reg >> 8), (uint8_t)reg};
    for (unsigned i = 0; i < n; ++i) b[2 + i] = (uint8_t)(value >> (8 * (n - 1 - i)));
    const int rc = i2c_write_timeout_us(dev->i2c, dev->address, b, 2 + n, false, I2C_TIMEOUT_US);
    return rc == (int)(2 + n) ? 0 : fail(dev, "WRITE", reg, rc);
}

uint8_t VL53L4CD_RdByte(Dev_t dev, uint16_t reg, uint8_t *v) { return rd(dev, reg, v, 1); }
uint8_t VL53L4CD_RdMulti(Dev_t dev, uint16_t reg, uint8_t *v, uint32_t n) { return rd(dev, reg, v, n); }

uint8_t VL53L4CD_RdWord(Dev_t dev, uint16_t reg, uint16_t *v) {
    uint8_t b[2] = {0};
    const uint8_t st = rd(dev, reg, b, 2);
    *v = (uint16_t)((b[0] << 8) | b[1]);
    return st;
}

uint8_t VL53L4CD_RdDWord(Dev_t dev, uint16_t reg, uint32_t *v) {
    uint8_t b[4] = {0};
    const uint8_t st = rd(dev, reg, b, 4);
    *v = ((uint32_t)b[0] << 24) | ((uint32_t)b[1] << 16) | ((uint32_t)b[2] << 8) | b[3];
    return st;
}

uint8_t VL53L4CD_WrByte(Dev_t dev, uint16_t reg, uint8_t v) { return wr(dev, reg, v, 1); }
uint8_t VL53L4CD_WrWord(Dev_t dev, uint16_t reg, uint16_t v) { return wr(dev, reg, v, 2); }
uint8_t VL53L4CD_WrDWord(Dev_t dev, uint16_t reg, uint32_t v) { return wr(dev, reg, v, 4); }

uint8_t VL53L4CD_WaitMs(Dev_t dev, uint32_t ms) {
    (void)dev;
    sleep_ms(ms);
    return 0;
}
