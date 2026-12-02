#include "vl53l4cd.h"
#include "pico/stdlib.h"

VL53L4CD::VL53L4CD(i2c_inst_t *i2c, uint8_t addr) : dev{i2c, addr, nullptr, 0, 0} {}

bool VL53L4CD::fail() {
    diag.i2c_operation = dev.err_op;
    diag.i2c_register = dev.err_reg;
    diag.i2c_result = dev.err_rc;
    return false;
}

bool VL53L4CD::init() {
    diag = {};
    diag.stage = "BOOT";
    // Cho firmware chip boot xong truoc khi doc ID: chua boot thi 0x010F doc ra 0xEAAA/0xEB00
    // (log 2026-12-01), ULD GetSensorId khong tu cho. Loi NACK luc dang boot duoc bo qua.
    // Chip co the ket o boot_status=0x02 -> reset mem 0x0000 (0 roi 1) nhu driver cu, cho lai.
    for (int i = 0; i < 110 && diag.boot_status != 0x03; ++i) {
        if (i == 10) {
            VL53L4CD_WrByte(&dev, 0x0000, 0x00);
            sleep_ms(2);
            VL53L4CD_WrByte(&dev, 0x0000, 0x01);
        }
        if (VL53L4CD_RdByte(&dev, VL53L4CD_FIRMWARE__SYSTEM_STATUS, &diag.boot_status)) diag.boot_status = 0;
        if (diag.boot_status != 0x03) sleep_ms(1);
    }
    dev.err_op = nullptr;
    if (diag.boot_status != 0x03) {
        dev.err_op = "BOOT_TIMEOUT";
        return fail();
    }

    diag.stage = "MODEL_ID";
    if (VL53L4CD_GetSensorId(&dev, &diag.model_id) || diag.model_id != MODEL_ID) return fail();

    // SensorInit cua ST: nap cau hinh mac dinh, chay VHV calibration.
    diag.stage = "INIT";
    if (VL53L4CD_SensorInit(&dev)) {
        dev.err_op = dev.err_op ? dev.err_op : "BOOT_TIMEOUT";
        VL53L4CD_RdByte(&dev, 0x00E5, &diag.boot_status); // FIRMWARE__SYSTEM_STATUS, 3 = booted
        return fail();
    }

    diag.stage = "CONFIG";
    if (VL53L4CD_SetRangeTiming(&dev, TIMING_BUDGET_MS, 0) ||
        VL53L4CD_SetSigmaThreshold(&dev, SIGMA_THRESHOLD_MM) ||
        VL53L4CD_SetSignalThreshold(&dev, SIGNAL_THRESHOLD_KCPS))
        return fail();
    return true;
}

bool VL53L4CD::startContinuous() {
    diag.stage = "START";
    return (VL53L4CD_StartRanging(&dev) || VL53L4CD_ClearInterrupt(&dev)) ? fail() : true;
}

void VL53L4CD::stopContinuous() { VL53L4CD_StopRanging(&dev); }

bool VL53L4CD::dataReady() {
    uint8_t ready = 0;
    return VL53L4CD_CheckForDataReady(&dev, &ready) == VL53L4CD_ERROR_NONE && ready;
}

// Giai ma giong VL53L4CD_GetResult (ULD) nhung doc 1 burst 0x0089..0x0097: status/sigma/distance
// cung mot khung do (GetResult doc 6 lan rieng, ~7 ms o 50 kHz, co the tron 2 khung) va it lo EMI hon.
uint16_t VL53L4CD::read() {
    static constexpr uint8_t STATUS_RTN[24] = {255, 255, 255, 5, 2, 4, 1, 7, 3, 0, 255, 255,
                                               9, 13, 255, 255, 255, 255, 10, 6, 255, 255, 11, 12};
    uint8_t f[15]{};
    const bool ok = VL53L4CD_RdMulti(&dev, VL53L4CD_RESULT__RANGE_STATUS, f, sizeof f) == VL53L4CD_ERROR_NONE;
    VL53L4CD_ClearInterrupt(&dev); // cho phep do mau tiep theo
    const auto u16 = [&](unsigned i) { return uint16_t((f[i] << 8) | f[i + 1]); };
    const uint8_t raw = f[0] & 0x1F;
    const uint16_t spads = u16(3) >> 8;            // RESULT__SPAD_NB (0x008C)
    // 0 SPAD = khung rong (ULD con chia cho 0) -> coi la khong hop le.
    const uint8_t status = !ok ? 255 : (spads == 0 || raw >= 24) ? 255 : STATUS_RTN[raw];
    ranging_data = ok ? RangingData{u16(13), uint16_t(u16(9) / 4), uint16_t(u16(5) * 8), true, status}
                      : RangingData{0, 0, 0, false, 255};
    return ranging_data.range_mm;
}
