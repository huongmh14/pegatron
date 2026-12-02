/* Lop porting I2C cua ST VL53L4CD ULD cho Pico SDK (thay porting/platform.h goc cua STM32). */
#ifndef _PLATFORM_H_
#define _PLATFORM_H_
#pragma once

#include <stdint.h>
#include "hardware/i2c.h"

typedef struct {
    i2c_inst_t *i2c;
    uint8_t address;            /* 7-bit */
    /* Loi I2C dau tien tu lan xoa gan nhat, de in TOF_DIAG */
    const char *err_op;
    uint16_t err_reg;
    int err_rc;
} VL53L4CD_Dev_t;

typedef VL53L4CD_Dev_t *Dev_t;

uint8_t VL53L4CD_RdByte(Dev_t dev, uint16_t RegisterAdress, uint8_t *p_value);
uint8_t VL53L4CD_WrByte(Dev_t dev, uint16_t RegisterAdress, uint8_t value);
uint8_t VL53L4CD_RdWord(Dev_t dev, uint16_t RegisterAdress, uint16_t *p_value);
uint8_t VL53L4CD_WrWord(Dev_t dev, uint16_t RegisterAdress, uint16_t value);
uint8_t VL53L4CD_RdDWord(Dev_t dev, uint16_t RegisterAdress, uint32_t *p_value);
uint8_t VL53L4CD_WrDWord(Dev_t dev, uint16_t RegisterAdress, uint32_t value);
uint8_t VL53L4CD_WaitMs(Dev_t dev, uint32_t TimeMs);
/* Them ngoai ULD: doc burst nhieu byte trong 1 giao dich (khung ket qua nguyen tu). */
uint8_t VL53L4CD_RdMulti(Dev_t dev, uint16_t RegisterAdress, uint8_t *p_values, uint32_t size);

#endif /* _PLATFORM_H_ */
