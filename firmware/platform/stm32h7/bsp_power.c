/**
 * @file bsp_power.c
 * @brief Mesures de l'alimentation secourue : INA226 (batterie) + ADC (rails).
 */
#include "bsp.h"
#include "board.h"

extern ADC_HandleTypeDef hadc1;
extern ADC_HandleTypeDef hadc3;
extern I2C_HandleTypeDef hi2c4;

uint16_t adc_read(ADC_HandleTypeDef *h, uint32_t channel);   /* bsp_zones.c */
extern volatile uint16_t g_vzone_mv;                          /* app_main.c  */

#define INA_REG_CONFIG  0x00u
#define INA_REG_SHUNT   0x01u
#define INA_REG_BUS     0x02u
#define INA_REG_CURRENT 0x04u
#define INA_REG_CAL     0x05u
/* Shunt 10 mΩ, LSB courant 1 mA → CAL = 0,00512 / (1e-3 × 0,01) = 512 */
#define INA_CAL_VALUE   512u
/* Moyenne 64, 1,1 ms bus et shunt, mode continu */
#define INA_CONFIG      0x4727u

static bool ina_write(uint8_t reg, uint16_t v)
{
    uint8_t b[2] = { (uint8_t)(v >> 8), (uint8_t)v };
    return HAL_I2C_Mem_Write(&hi2c4, I2C_ADDR_INA226 << 1, reg, 1, b, 2, 10) == HAL_OK;
}

static bool ina_read(uint8_t reg, uint16_t *v)
{
    uint8_t b[2];
    if (HAL_I2C_Mem_Read(&hi2c4, I2C_ADDR_INA226 << 1, reg, 1, b, 2, 10) != HAL_OK) return false;
    *v = (uint16_t)((b[0] << 8) | b[1]);
    return true;
}

static uint16_t rail_mv(ADC_HandleTypeDef *h, uint32_t ch, float div)
{
    uint32_t raw = adc_read(h, ch);
    return (uint16_t)((float)raw * 3300.0f / 65535.0f * div);
}

void bsp_power_init(void)
{
    GPIO_InitTypeDef g = { 0 };
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOG_CLK_ENABLE();
    /* Contacts secs du bloc PSC et autoprotection : pull-up externes 10k */
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = GPIO_NOPULL;
    g.Pin = AC_OK_PIN;      HAL_GPIO_Init(AC_OK_PORT, &g);
    g.Pin = BAT_LOW_PIN;    HAL_GPIO_Init(BAT_LOW_PORT, &g);
    g.Pin = BOX_TAMPER_PIN; HAL_GPIO_Init(BOX_TAMPER_PORT, &g);

    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pin = AUX12_EN_PIN;
    HAL_GPIO_Init(GPIOG, &g);
    bsp_aux12_enable(true);

    ina_write(INA_REG_CAL, INA_CAL_VALUE);
    ina_write(INA_REG_CONFIG, INA_CONFIG);
}

void bsp_power_read(power_meas_t *m)
{
    uint16_t v;
    /* Contact AC OK fermé (relais PSC au travail) = entrée à 0 */
    m->ac_ok = HAL_GPIO_ReadPin(AC_OK_PORT, AC_OK_PIN) == GPIO_PIN_RESET;

    m->vbat_mv = ina_read(INA_REG_BUS, &v) ? (uint16_t)(((uint32_t)v * 125u) / 100u) : 0;
    m->ibat_ma = ina_read(INA_REG_CURRENT, &v) ? (int16_t)v : 0;

    m->vin_mv    = rail_mv(&hadc1, ADC_CHANNEL_18, DIV_12V_EXACT);  /* PA4  */
    m->v5_mv     = rail_mv(&hadc1, ADC_CHANNEL_16, (float)DIV_5V); /* PA0  */
    m->vaux_mv   = rail_mv(&hadc1, ADC_CHANNEL_10, DIV_12V_EXACT);  /* PC0  */
    m->vout12_mv = rail_mv(&hadc3, ADC_CHANNEL_6, DIV_12V_EXACT);   /* PF10 */
    m->vzone_mv  = g_vzone_mv;
}

void bsp_aux12_enable(bool on)
{
    HAL_GPIO_WritePin(AUX12_EN_PORT, AUX12_EN_PIN, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

bool bsp_box_tamper_open(void)
{
    /* Microrupteur NF vers GND : couvercle fermé = 0, ouvert = 1 (pull-up) */
    return HAL_GPIO_ReadPin(BOX_TAMPER_PORT, BOX_TAMPER_PIN) == GPIO_PIN_SET;
}

/* ---- Chien de garde matériel TPL5010 ---------------------------------- */
static wdg_wake_cb_t wake_cb;

void bsp_watchdog_init(wdg_wake_cb_t on_wake)
{
    GPIO_InitTypeDef g = { 0 };
    __HAL_RCC_GPIOG_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    HAL_GPIO_WritePin(WDG_DONE_PORT, WDG_DONE_PIN, GPIO_PIN_RESET);
    g.Pin = WDG_DONE_PIN;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(WDG_DONE_PORT, &g);

    wake_cb = on_wake;
    g.Pin = WDG_WAKE_PIN;
    g.Mode = GPIO_MODE_IT_RISING;
    g.Pull = GPIO_PULLDOWN;
    HAL_GPIO_Init(WDG_WAKE_PORT, &g);
    /* Priorité compatible avec les appels FreeRTOS « FromISR » */
    HAL_NVIC_SetPriority(WDG_WAKE_IRQn, 6, 0);
    HAL_NVIC_EnableIRQ(WDG_WAKE_IRQn);
}

void bsp_watchdog_done(void)
{
    /* Le TPL5010 reconnaît un front montant sur DONE (impulsion ≥ 100 ns) */
    HAL_GPIO_WritePin(WDG_DONE_PORT, WDG_DONE_PIN, GPIO_PIN_SET);
    for (volatile int i = 0; i < 100; i++) { }
    HAL_GPIO_WritePin(WDG_DONE_PORT, WDG_DONE_PIN, GPIO_PIN_RESET);
}

void EXTI15_10_IRQHandler(void)
{
    HAL_GPIO_EXTI_IRQHandler(WDG_WAKE_PIN);
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
    if (pin == WDG_WAKE_PIN && wake_cb) wake_cb();
}

/* ---- Cause du redémarrage ------------------------------------------------ */
reset_cause_t bsp_reset_cause(void)
{
    reset_cause_t c;
    if (__HAL_RCC_GET_FLAG(RCC_FLAG_PORRST))        c = RESET_POWER_ON;
    else if (__HAL_RCC_GET_FLAG(RCC_FLAG_BORRST))   c = RESET_BROWNOUT;
    else if (__HAL_RCC_GET_FLAG(RCC_FLAG_IWDG1RST)) c = RESET_IWDG;
    else if (__HAL_RCC_GET_FLAG(RCC_FLAG_SFTRST))   c = RESET_SOFTWARE;
    else                                            c = RESET_PIN;     /* TPL5010 ou bouton RESET */
    __HAL_RCC_CLEAR_RESET_FLAGS();
    return c;
}
