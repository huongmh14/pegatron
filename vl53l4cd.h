#pragma once
// Wrapper C++ cho thu vien chinh hang ST VL53L4CD ULD (lib/vl53l4cd, STSW-IMG026, BSD-3).

#include <stdint.h>
#include "hardware/i2c.h"
extern "C" {
#include "vl53l4cd_api.h"
}

class VL53L4CD {
public:
    static constexpr uint8_t DEFAULT_ADDR = 0x29;
    static constexpr uint16_t MODEL_ID = 0xEBAA;
    static constexpr uint16_t MAX_DISTANCE_MM = 1300;

    // --- Tham so giam sai so (tinh chinh tren may) ---
    // Sigma do ~ 1/sqrt(budget): 25 ms -> 50 ms giam nhieu ~30% nhung giam mot nua so mau/vat.
    // Chi tang khi log "DO XONG n=" con >= 2x min_valid_samples.
    static constexpr uint32_t TIMING_BUDGET_MS = 25;      // 10..200 ms, continuous (IMP = 0)
    static constexpr uint16_t SIGMA_THRESHOLD_MM = 6;     // mau sigma > 6 mm -> range_status 1 (bi loai)
    static constexpr uint16_t SIGNAL_THRESHOLD_KCPS = 1024; // tin hieu yeu hon -> range_status 2 (bi loai)

    struct RangingData {
        uint16_t range_mm;
        uint16_t sigma_mm;
        uint16_t signal_kcps;
        bool frame_received;
        uint8_t range_status; // 0 = valid, 255 = loi I2C
    };

    struct InitDiagnostic {
        const char *stage = "MODEL_ID";
        uint16_t model_id = 0;
        uint8_t boot_status = 0;
        const char *i2c_operation = nullptr;
        uint16_t i2c_register = 0;
        int i2c_result = 0;
    };

    RangingData ranging_data{0, 0, 0, false, 255};

    explicit VL53L4CD(i2c_inst_t *i2c, uint8_t addr = DEFAULT_ADDR);

    bool init();
    const InitDiagnostic &initDiagnostic() const { return diag; }
    bool startContinuous();
    void stopContinuous();
    bool dataReady();
    uint16_t read();

private:
    VL53L4CD_Dev_t dev;
    InitDiagnostic diag;
    bool fail();
};
